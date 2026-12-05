# ADR-003: Shell'siz yürütme ve tek yürütme kapısı

- **Durum:** Kabul edildi (2026-12-05)

## Bağlam

Platform kullanıcı ve hedef kaynaklı verilerle dış süreç başlatır.

## Karar

Tüm dış süreçler yalnızca `aracim.execution` üzerinden `asyncio.create_subprocess_exec` ile, argv tuple olarak başlatılır. `subprocess`, `os.system`, `os.popen` başka modüllerde Ruff `banned-api` ile yasaktır. `ExecutionEngine.run` her hedef için gerçek (evaluator üretimi), izinli ve test türü eşleşen bir `ScopeDecision` ister. Nmap argv'sinde hedeflerden önce `--` kullanılır.

## Sonuçlar

(+) Shell enjeksiyonu sınıfı ortadan kalkar; kapsam kontrolü atlanamaz. (−) Pipe/yönlendirme yok.

## Değerlendirilen alternatifler

`shlex.quote` + shell.
