"""Execution Engine — tüm dış süreçlerin tek kapısı (ADR-003).

- Shell yok: ``asyncio.create_subprocess_exec(*argv)``.
- Her araç kendi süreç grubunda (``start_new_session=True``); iptal/timeout'ta
  SIGTERM → bekleme → SIGKILL tüm gruba uygulanır.
- stdout/stderr ayrı okunur, bayt olarak dosyaya yazılır, satır satır temizlenmiş
  (T9) olay olarak yayınlanır; akış başına boyut sınırı uygulanır.
- Geçerli ``ScopeDecision`` olmadan hiçbir süreç başlatılmaz.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from orbis.adapters.base import CommandSpec
from orbis.core.exceptions import ScopeViolationError, ToolNotFoundError
from orbis.core.models.enums import ScanState
from orbis.core.models.ids import utcnow
from orbis.execution.process import leader_exit, minimal_env, terminate_group
from orbis.i18n import _
from orbis.scope.evaluator import ScopeDecision
from orbis.security.sanitize import sanitize_bytes

DEFAULT_OUTPUT_LIMIT = 200 * 1024 * 1024
LineCallback = Callable[[str, str], None]  # (stream, temizlenmiş satır)


@dataclass
class ExecResult:
    state: ScanState
    exit_code: int | None = None
    signal: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    failure_reason: str | None = None
    stdout_path: Path | None = None
    stderr_path: Path | None = None
    checksums: dict[str, str] = field(default_factory=dict)

    @property
    def duration_s(self) -> float | None:
        if self.started_at and self.finished_at:
            return (self.finished_at - self.started_at).total_seconds()
        return None


def check_decisions(spec: CommandSpec, decisions: Sequence[ScopeDecision]) -> None:
    """Spec'teki her hedef için gerçek, izinli ve test türü eşleşen bir karar olmalı."""
    if not spec.targets:
        raise ScopeViolationError(_("Hedefsiz komut çalıştırılamaz."))
    by_target: dict[str, ScopeDecision] = {}
    for d in decisions:
        if not isinstance(d, ScopeDecision) or not d.is_authentic:
            raise ScopeViolationError(_("Geçersiz kapsam kararı nesnesi."))
        by_target[d.target] = d
    for target in spec.targets:
        decision = by_target.get(target)
        if decision is None:
            raise ScopeViolationError(
                _("Hedef için kapsam kararı yok: {target}").format(target=target)
            )
        if not decision.allowed:
            raise ScopeViolationError(
                _("Hedef kapsam dışı: {target} ({reason})").format(
                    target=target, reason=decision.reason
                )
            )
        if decision.test_type != spec.test_type:
            raise ScopeViolationError(
                _(
                    "Kapsam kararı farklı test türü için verilmiş: {test_type} ≠ {test_type2}"
                ).format(test_type=decision.test_type, test_type2=spec.test_type)
            )


class ExecutionEngine:
    def __init__(
        self,
        *,
        output_limit: int = DEFAULT_OUTPUT_LIMIT,
        grace_s: float = 10.0,
    ) -> None:
        self.output_limit = output_limit
        self.grace_s = grace_s

    async def run(
        self,
        spec: CommandSpec,
        decisions: Sequence[ScopeDecision],
        workdir: Path,
        on_line: LineCallback | None = None,
        on_spawn: Callable[[int], None] | None = None,
    ) -> ExecResult:
        """``on_spawn``: süreç başlar başlamaz süreç grubu kimliğiyle çağrılır (araç kendi
        oturumunda başlar, pgid = pid). Devam ettirmede yetim süreçleri bulmak içindir."""
        check_decisions(spec, decisions)
        executable = shutil.which(spec.argv[0], path=minimal_env().get("PATH"))
        if executable is None:
            raise ToolNotFoundError(
                _("Araç bulunamadı: {v0}").format(v0=spec.argv[0]),
                fix=_("`orbis doctor` ile kontrol edin ve {v0} kurun.").format(v0=spec.argv[0]),
            )
        return await self._exec(
            spec.argv, workdir, spec.timeout_s, spec.env_overrides, on_line, on_spawn
        )

    async def probe(self, argv: Sequence[str], timeout_s: float = 10.0) -> tuple[int, str]:
        """Yerel, hedefsiz komutlar (ör. ``nmap --version``) için.

        Hedef argümanı kabul etmez; yalnızca manifestteki sürüm komutları içindir.
        """
        exe = shutil.which(argv[0], path=minimal_env().get("PATH"))
        if exe is None:
            raise ToolNotFoundError(_("Araç bulunamadı: {v0}").format(v0=argv[0]))
        proc = await asyncio.create_subprocess_exec(
            exe,
            *argv[1:],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL,
            env=minimal_env(),
            start_new_session=True,
        )
        try:
            out, _err = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except TimeoutError:
            await terminate_group(proc, grace_s=1.0)
            return -1, ""
        finally:
            _close_transport(proc)
        return proc.returncode or 0, sanitize_bytes(out[:65536])

    # ------------------------------------------------------------------ iç
    async def _exec(
        self,
        argv: Sequence[str],
        workdir: Path,
        timeout_s: float,
        env_overrides: object,
        on_line: LineCallback | None,
        on_spawn: Callable[[int], None] | None = None,
    ) -> ExecResult:
        workdir.mkdir(parents=True, exist_ok=True)
        stdout_path = workdir / "stdout.log"
        stderr_path = workdir / "stderr.log"
        result = ExecResult(
            state=ScanState.RUNNING,
            started_at=utcnow(),
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
        overrides = dict(env_overrides) if isinstance(env_overrides, dict) else None
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.DEVNULL,
            cwd=workdir,
            env=minimal_env(overrides),
            start_new_session=True,
        )
        if on_spawn is not None:
            on_spawn(proc.pid)
        limit_hit = asyncio.Event()

        async def pump(stream: asyncio.StreamReader, path: Path, name: str) -> None:
            written = 0
            with path.open("wb") as fh:
                while True:
                    try:
                        line = await stream.readuntil(b"\n")
                    except asyncio.IncompleteReadError as exc:
                        line = exc.partial
                    except asyncio.LimitOverrunError as exc:
                        line = await stream.read(exc.consumed)
                    if not line:
                        break
                    if written + len(line) > self.output_limit:
                        fh.write(line[: self.output_limit - written])
                        limit_hit.set()
                        break
                    fh.write(line)
                    written += len(line)
                    if on_line is not None:
                        on_line(name, sanitize_bytes(line.rstrip(b"\r\n"), keep_newlines=False))

        assert proc.stdout is not None and proc.stderr is not None  # noqa: S101
        pumps = asyncio.gather(
            pump(proc.stdout, stdout_path, "stdout"),
            pump(proc.stderr, stderr_path, "stderr"),
        )
        limit_wait = asyncio.ensure_future(limit_hit.wait())
        proc_wait = asyncio.ensure_future(leader_exit(proc))
        try:
            done, _pending = await asyncio.wait(
                {proc_wait, limit_wait}, timeout=timeout_s, return_when=asyncio.FIRST_COMPLETED
            )
            if limit_wait in done:
                await terminate_group(proc, self.grace_s)
                result.state = ScanState.FAILED
                result.failure_reason = "output_limit"
            elif proc_wait in done:
                rc = proc.returncode
                assert rc is not None  # noqa: S101
                # Lider bitti; grupta kalan çocukları temizle (pipe'ları açık tutmasınlar).
                await terminate_group(proc, self.grace_s)
                if rc < 0:
                    result.signal = -rc
                    result.state = ScanState.FAILED
                    result.failure_reason = f"signal:{-rc}"
                else:
                    result.exit_code = rc
                    result.state = ScanState.COMPLETED
            else:
                await terminate_group(proc, self.grace_s)
                result.state = ScanState.TIMEOUT
                result.failure_reason = "timeout"
        except asyncio.CancelledError:
            await asyncio.shield(terminate_group(proc, self.grace_s))
            result.state = ScanState.CANCELLED
            result.failure_reason = "cancelled"
            raise
        finally:
            limit_wait.cancel()
            if not proc_wait.done():
                proc_wait.cancel()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(pumps, timeout=5)
            _close_transport(proc)
            result.finished_at = utcnow()
            if result.exit_code is None and proc.returncode is not None and proc.returncode >= 0:
                result.exit_code = proc.returncode
        return result


def _close_transport(proc: asyncio.subprocess.Process) -> None:
    """Pipe'ları GC'ye bırakmadan kapatır (ResourceWarning ve fd sızıntısı önlenir)."""
    transport = getattr(proc, "_transport", None)
    if transport is not None:
        with contextlib.suppress(Exception):
            transport.close()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
