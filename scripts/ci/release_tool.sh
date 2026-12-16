#!/usr/bin/env bash
# GitHub release ikilisini indirir, SHA-256'sını doğrular ve çıkarır (yeniden denemeyle).
#   scripts/ci/release_tool.sh <çıktı-dizini> <url> <sha256> <arşivdeki-ikili-adı>
# Özet, release'in yayımladığı checksum dosyasından alınıp iş akışına yazılmıştır; uyuşmazsa
# adım başarısız olur.
set -euo pipefail
out=$1
url=$2
sha=$3
name=$4
mkdir -p "$out"
tmp=$(mktemp -d)
archive="$tmp/$(basename "$url")"
"$(dirname "$0")/retry.sh" curl --fail --silent --show-error --location --output "$archive" "$url"
echo "$sha  $archive" | sha256sum --check --strict -
case "$archive" in
  *.tar.gz) tar -xzf "$archive" -C "$tmp" "$name" ;;
  *.zip) unzip -q -o "$archive" "$name" -d "$tmp" ;;
  *) echo "::error::bilinmeyen arşiv: $archive" >&2; exit 1 ;;
esac
install -m 0755 "$tmp/$name" "$out/$name"
rm -rf "$tmp"
