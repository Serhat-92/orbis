"""``nmap_xml@2`` test parser'ı kayıtlıyken orbis CLI'ı (ağsız replay testi için sürücü)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import nmap_v2  # noqa: F401  (kayıt yan etkisi)

from orbis.cli.main import run

run()
