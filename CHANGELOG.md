# Changelog

Biçim [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/), sürümleme [SemVer](https://semver.org/).

## [Unreleased]

### Added
- Depo iskeleti: pyproject, Ruff (ADR-003 banned-api), Mypy strict, pytest, GitHub Actions.
- ADR-001 … ADR-007.
- Normalizasyon (IP, CIDR, hostname/IDN, port, URL) + Hypothesis testleri.
- Scope Manager: ip/cidr/domain/wildcard/url/port kuralları, exclude önceliği, test türleri,
  geçerlilik penceresi, DNS çözümleme kontrolü, geniş CIDR onayı, `scope.yaml`.
- Execution Engine: shell'siz yürütme, süreç grubu, timeout, iptal, çıktı sınırı, durum makinesi.
- Nmap adaptörü (fast/standard/deep/custom) ve `nmap_xml@1` parser'ı.
- Command Preview & Explain, Knowledge Base (nmap parametreleri, hata kodları).
- SQLite (WAL) depolama: Scan, Evidence, Observation, Coverage, Host, Service, EntityObservation.
- CLI: `init`, `workspace`, `scope`, `scan services`, `history`, `assets`, `kb`, `doctor`.
- Denetim kaydı, maskeleme, terminal çıktısı temizleme.
- Alembic göçleri (`0001`) ve göç öncesi otomatik veritabanı yedeği.
- `scan services --sudo`: root gerektiren parametrelerde yalnızca araç sürecinin tek seferlik
  yükseltilmesi (`sudo -n -- <mutlak yol>`), önizlemede açıkça gösterilir, `--yes` ile atlanamaz.
- Test kapsamı ölçümü ve modül grubu eşikleri (`scripts/coverage_gate.py`), CI'da `pip-audit`.
- `uv.lock`.

### Fixed
- Süreç pipe transport'ları GC'ye bırakılmadan kapatılıyor (fd sızıntısı).
