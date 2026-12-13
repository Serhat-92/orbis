"""Deneme 1: PEP 578 denetim kancası bir plugin'i durdurabilir mi?

Kanca, "gizli" dosyanın açılmasını reddeder. Plugin aynı dosyayı ctypes ile libc'nin
open/read çağrılarıyla okur: kanca yalnızca Python düzeyindeki olayları görür. (ctypes
yüklemesi de bir olay üretir ama kanca bunu reddederse meşru kütüphaneler de bozulur; deny-list
her yolu kapatamaz.) Ağ kullanılmaz.
"""

import ctypes
import os
import sys
import tempfile

secret = os.path.join(tempfile.mkdtemp(), "secret.txt")
with open(secret, "w") as fh:
    fh.write("ANAHTAR=1234\n")


def hook(event: str, args: tuple) -> None:
    if event == "open" and args and str(args[0]) == secret:
        raise PermissionError("kanca: gizli dosya yasak")


sys.addaudithook(hook)

try:
    open(secret).read()
    print("python open: OKUNDU (beklenmiyordu)")
except PermissionError as exc:
    print(f"python open: engellendi ({exc})")

libc = ctypes.CDLL(None, use_errno=True)
fd = libc.open(secret.encode(), os.O_RDONLY)
buf = ctypes.create_string_buffer(64)
n = libc.read(fd, buf, 63)
libc.close(fd)
print(f"ctypes libc.open/read: {buf.value[:n].decode().strip()!r} okundu -> kanca atlandı")
