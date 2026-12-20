#!/usr/bin/env bash
# Yayın duman testi (Faz 7 dal 7): kurulu orbis (wheel ya da indeksten) temiz bir ortamda çalışıyor mu?
#
#   scripts/release_smoke.sh <beklenen sürüm>
#
# orbis PATH'te olmalı (ör. temiz bir venv'in bin dizini). Ağ yok, araç çalıştırılmaz, hedef
# yok: yalnızca yerel komutlar. Veri ve ayarlar geçici dizinde; kullanıcının dizinlerine yazılmaz.
set -euo pipefail

expected="${1:?beklenen sürüm verilmedi}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export ORBIS_HOME="$tmp/data" ORBIS_CONFIG_HOME="$tmp/config" ORBIS_LANG=en NO_COLOR=1

got="$(orbis --version)"
test "$got" = "orbis $expected" || { echo "sürüm uyuşmuyor: '$got', beklenen 'orbis $expected'" >&2; exit 1; }

# doctor: araç yoksa 1 ile çıkar (beklenen); 0 ve 1 dışındaki her kod hatadır.
rc=0
orbis doctor > "$tmp/doctor.txt" || rc=$?
test "$rc" -le 1 || { echo "orbis doctor beklenmeyen çıkış: $rc" >&2; cat "$tmp/doctor.txt" >&2; exit 1; }
grep -q nmap "$tmp/doctor.txt"

orbis init smoke --accept-terms > /dev/null
orbis scope add 127.0.0.1 --tests active-discovery > /dev/null
orbis --json scope check 127.0.0.1 | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["allowed"] is True, d'
rc=0
orbis --json scope check 192.0.2.1 > /dev/null || rc=$?
test "$rc" -eq 3 || { echo "kapsam dışı hedef çıkış 3 vermedi: $rc" >&2; exit 1; }
# Çıktı önce yakalanır: grep -q erken çıkınca orbis SIGPIPE alır ve pipefail bunu hata sayar.
kb="$(orbis kb param nmap -- -sV)"
grep -q "Finds the name and version" <<<"$kb"
echo "duman testi geçti: orbis $expected"
