#!/usr/bin/env bash
# Bir orbis sürümünün kaynak ağacıyla küçük bir uyumluluk workspace'i üretir.
#
#   tests/compat/workspaces/generate.sh <orbis-kaynak-dizini> <python> <çıktı-dizini>
#
# Örnek (v0.6.0, ayrı bir git worktree'de):
#   git worktree add /tmp/orbis-v060 <v0.6.0 commit'i>
#   tests/compat/workspaces/generate.sh /tmp/orbis-v060 .venv/bin/python \
#       tests/compat/workspaces/v0.6.0
#
# Dondurulmuş workspace'ler:
#   v0.6.0          v0.6.0 commit'i (şema 7)
#   schema8-replay  main c71e77e (şema 8: replays tablosu, replay kimlikli gözlemler; replay'li)
#
# Ağ yok: araçlar o kaynak ağacının sahte araçlarıdır (tests/fake_tools), hedefler belgeleme
# ağı 192.0.2.0/24'tür. Workspace'e yazılan yollar kişisel olmayan sabit bir köke
# (/tmp/orbis-compat) göredir; üretim sonunda kişisel veri ve yerel yol taranır.
set -euo pipefail
SRC=$(cd "$1" && pwd)
PY=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
OUT=$(mkdir -p "$(dirname "$3")" && cd "$(dirname "$3")" && pwd)/$(basename "$3")
REAL_USER=${USER:-$(id -un)}
REAL_HOST=$(hostname)
BASE=/tmp/orbis-compat
NAME=compat

rm -rf "$BASE"
mkdir -p "$BASE/bin" "$BASE/in"
ln -s "$SRC/tests/fake_tools/fake_nmap" "$BASE/bin/nmap"
for t in ffuf whatweb httpx gobuster; do
  ln -s "$SRC/tests/fake_tools/fake_web_tool" "$BASE/bin/$t"
done
echo "nmap/7.993/lab_services.xml" > "$BASE/bin/nmap-fixture"
cp "$SRC/tests/fixtures/synthetic/nmap/7.95/basic_services.xml" "$BASE/in/import.xml"
printf 'admin\nbackup\nindex.php\n' > "$BASE/in/words.txt"
cp "$SRC/tests/fixtures/workflows/web-recon-basic.yaml" "$BASE/in/web-recon-basic.yaml"

export ORBIS_HOME="$BASE/data" ORBIS_CONFIG_HOME="$BASE/config" ORBIS_LANG=tr
# Denetim ve durum değişikliklerindeki "actor" işletim sistemi kullanıcısıdır: nötr bir ad.
export USER=compat LOGNAME=compat
export PATH="$BASE/bin:$PATH" PYTHONPATH="$SRC/src"
cd "$BASE"
orbis() { "$PY" -m orbis "$@"; }

orbis init "$NAME" --accept-terms
orbis scope add 192.0.2.0/24 --tests active-discovery,active-web --note compat
orbis scope exclude 192.0.2.99 --note compat
orbis config set wordlists.web.standard "$BASE/in/words.txt"
orbis scan services 192.0.2.10 --yes
orbis scan run ffuf http://192.0.2.10:18080/ --yes
orbis scan web http://192.0.2.10:18080/ --tool whatweb --yes
orbis import nmap "$BASE/in/import.xml"
orbis findings status F-0002 false_positive --note compat
orbis workflow run "$BASE/in/web-recon-basic.yaml" \
  -i target=192.0.2.10 --yes --non-interactive || test $? -eq 6   # onay bekliyor
# Replay (Faz 7 dal 3 ve sonrası; daha eski sürümlerde komut yoktur): bir taramanın ham çıktısı
# hedefe dokunmadan yeniden ayrıştırılır, replays tablosu ve replay kimlikli gözlemler oluşur.
if orbis replay --help > /dev/null 2>&1; then
  orbis replay 0001
fi
orbis --json history > /dev/null

# WAL içeriği veritabanı dosyasına aktarılır; -wal/-shm dondurulmaz (WAL kipi korunur)
"$PY" - "$BASE/data/workspaces/$NAME/project.db" <<'PYEOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
c.close()
PYEOF
rm -f "$BASE/data/workspaces/$NAME"/project.db-wal "$BASE/data/workspaces/$NAME"/project.db-shm
rm -rf "$OUT"
cp -a "$BASE/data/workspaces/$NAME" "$OUT"
# Çıktının kişisel veri ve yerel yol içermediğini denetle (kaynak dizini, ev dizini, kullanıcı).
for needle in "$SRC" "$HOME" "$REAL_USER" "$REAL_HOST"; do
  if grep -rIl --binary-files=text -F "$needle" "$OUT" >/dev/null 2>&1; then
    echo "HATA: çıktıda '$needle' geçiyor" >&2
    grep -rl --binary-files=text -F "$needle" "$OUT" >&2
    exit 1
  fi
done
du -sh "$OUT"
