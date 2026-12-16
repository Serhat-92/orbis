#!/usr/bin/env bash
# Komutu en çok 3 kez dener; denemeler arasında artan bekleme (10 s, 30 s).
#   scripts/ci/retry.sh <komut> [argümanlar…]
# Geçici ağ hataları içindir (ör. proxy.golang.org "stream error: INTERNAL_ERROR"). Doğrulamayı
# kapatmaz: GOSUMDB, GOFLAGS, GONOSUMCHECK vb. ayarlara dokunmaz.
set -uo pipefail
delays=(10 30)
for attempt in 1 2 3; do
  "$@" && exit 0
  status=$?
  if [ "$attempt" -lt 3 ]; then
    wait=${delays[$((attempt - 1))]}
    echo "::warning::deneme $attempt/3 başarısız (çıkış $status); ${wait} s sonra yeniden: $*" >&2
    sleep "$wait"
  fi
done
echo "::error::3 deneme de başarısız: $*" >&2
exit "$status"
