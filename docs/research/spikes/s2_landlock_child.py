"""Deneme 2: Landlock ile yetkisiz dosya + TCP kısıtlaması (Linux >= 6.7, ABI >= 4).

Bir alt süreç Landlock kural kümesini kendine uygular: yalnızca sistem dizinleri (okuma) ve bir
çalışma dizini (okuma/yazma) izinli; TCP bind/connect hiçbir porta izinli değil. Sonra bir
"ev dizini" dosyasını okumayı ve yerel bir dinleyiciye (127.0.0.1) bağlanmayı dener.
Yalnızca loopback; ağsız ad alanında çalıştırın.
"""

import ctypes
import os
import socket
import sys
import tempfile

SYS_create_ruleset, SYS_add_rule, SYS_restrict_self = 444, 445, 446
PR_SET_NO_NEW_PRIVS = 38
LANDLOCK_RULE_PATH_BENEATH = 1
# Dosya hakları (ABI 1..3) — basitlik için ABI 1'in 13 hakkı + REFER(ABI2) + TRUNCATE(ABI3)
FS_ALL = (1 << 15) - 1
FS_READ = (1 << 0) | (1 << 2) | (1 << 3)  # EXECUTE | READ_FILE | READ_DIR
FS_RW = FS_ALL
NET_BIND_TCP, NET_CONNECT_TCP = 1 << 0, 1 << 1

libc = ctypes.CDLL(None, use_errno=True)


class RulesetAttr(ctypes.Structure):
    _fields_ = [
        ("handled_access_fs", ctypes.c_uint64),
        ("handled_access_net", ctypes.c_uint64),
        ("scoped", ctypes.c_uint64),
    ]


class PathBeneath(ctypes.Structure):  # çekirdekte __attribute__((packed)): 12 bayt
    _layout_ = "ms"
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def sandbox(readonly: list[str], readwrite: list[str]) -> None:
    abi = libc.syscall(SYS_create_ruleset, None, 0, 1)
    if abi < 4:
        sys.exit(f"Landlock ABI {abi}: TCP kuralları için >= 4 gerekir")
    attr = RulesetAttr(FS_ALL, NET_BIND_TCP | NET_CONNECT_TCP, 0)
    rs = libc.syscall(SYS_create_ruleset, ctypes.byref(attr), ctypes.sizeof(RulesetAttr), 0)
    for paths, access in ((readonly, FS_READ), (readwrite, FS_RW)):
        for p in paths:
            fd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            rule = PathBeneath(access, fd)
            assert (
                libc.syscall(SYS_add_rule, rs, LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule), 0)
                == 0
            )
            os.close(fd)
    assert libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) == 0
    assert libc.syscall(SYS_restrict_self, rs, 0) == 0
    print(f"Landlock uygulandı (ABI {abi})", flush=True)


home = tempfile.mkdtemp(prefix="fake-home-")
secret = os.path.join(home, "id_rsa")
with open(secret, "w") as fh:
    fh.write("ÖZEL ANAHTAR\n")
work = tempfile.mkdtemp(prefix="work-")
listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
port = listener.getsockname()[1]

pid = os.fork()
if pid == 0:
    sandbox(["/usr", "/lib", "/lib64", "/etc", "/proc"], [work])
    for label, fn in (
        ("çalışma dizinine yazma", lambda: open(os.path.join(work, "raw.json"), "w").write("{}")),
        ("ev dizinindeki anahtarı okuma", lambda: open(secret).read()),
        ("127.0.0.1 TCP connect", lambda: socket.create_connection(("127.0.0.1", port), 1)),
    ):
        try:
            fn()
            print(f"  {label}: İZİN VERİLDİ")
        except OSError as exc:
            print(f"  {label}: reddedildi ({exc.__class__.__name__}: {exc.strerror})")
    sys.stdout.flush()
    os._exit(0)
os.waitpid(pid, 0)
