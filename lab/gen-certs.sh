#!/usr/bin/env bash
# Lab TLS sertifikaları (Faz 7 dal 5, korelasyon Seviye 3). DEPOYA COMMIT EDİLMEZ (lab/certs/,
# .gitignore): lab her açılışta (docker compose up öncesi; CI'da da) üretir.
#
#   lab/gen-certs.sh            # lab/certs/{a,b}.{crt,key} yoksa ya da süresi yakında doluyorsa üretir
#
# a: "aynı uygulama" örnekleri (127.0.0.1:18443 ve 127.0.0.2:18443 aynı sertifikayı sunar)
# b: "farklı uygulama" örneği (127.0.0.2:18444), farklı sertifika
# CN/SAN yalnızca localhost ve lab adresleri; 2 günlük, kendinden imzalı, EC P-256.
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)/certs"
mkdir -p "$dir"
for name in a b; do
  crt="$dir/$name.crt"
  key="$dir/$name.key"
  if [ -s "$crt" ] && [ -s "$key" ] && openssl x509 -checkend 3600 -noout -in "$crt" >/dev/null 2>&1; then
    continue
  fi
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 2 \
    -subj "/CN=localhost/O=orbis lab $name" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:127.0.0.2" \
    -keyout "$key" -out "$crt" 2>/dev/null
  chmod 0644 "$key" "$crt"   # nginx konteyneri (salt okunur bağlama) okuyabilsin; yalnızca lab
done
for name in a b; do
  printf '%s: ' "$name"
  openssl x509 -in "$dir/$name.crt" -noout -fingerprint -sha256 | cut -d= -f2
done
