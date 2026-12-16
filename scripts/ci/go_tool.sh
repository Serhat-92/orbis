#!/usr/bin/env bash
# Bir Go aracını belirli sürümüyle derler (go install), yeniden denemeyle.
#   scripts/ci/go_tool.sh <çıktı-dizini> <modül/paket>@<sürüm>
# Modül doğrulaması açık kalır (GOSUMDB, go.sum); GOFLAGS/GOSUMDB değiştirilmez.
set -euo pipefail
out=$1
spec=$2
mkdir -p "$out"
GOBIN="$(cd "$out" && pwd)" "$(dirname "$0")/retry.sh" go install "$spec"
