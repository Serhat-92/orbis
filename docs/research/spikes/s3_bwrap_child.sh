#!/bin/sh
# Deneme 3: bubblewrap ile ağsız, ev dizini görünmeyen alt süreç (yetkisiz kullanıcı ad alanı).
# Dışarıdan yalnızca /usr (salt okunur) ve geçici bir çalışma dizini görünür; ağ ad alanı boş.
set -e
work=$(mktemp -d)
echo "ÖZEL" > "$HOME/.orbis-spike-secret" 2>/dev/null || true
bwrap --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --symlink usr/bin /bin --proc /proc --dev /dev --tmpfs /tmp \
  --bind "$work" /work --chdir /work --unshare-all --die-with-parent \
  --setenv HOME /work \
  python3 - <<'PY'
import os, socket
print("  /work yazma:", open("/work/raw.json", "w").write("{}") and "tamam")
print("  ev dizini görünür mü:", os.path.exists(os.path.expanduser("~/.orbis-spike-secret")),
      "| /home var mı:", os.path.exists("/home"))
try:
    socket.create_connection(("192.0.2.1", 443), 1)
    print("  dış bağlantı: AÇIK (beklenmiyordu)")
except OSError as exc:
    print("  dış bağlantı: reddedildi", exc.strerror)
print("  ağ arayüzleri:", sorted(os.listdir("/sys/class/net")) if os.path.exists("/sys/class/net") else "?")
PY
rm -f "$HOME/.orbis-spike-secret"
