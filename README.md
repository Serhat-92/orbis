# orbis

> Modüler siber güvenlik keşif ve orkestrasyon platformu — **yalnızca yetkili hedefler için.**
> PyPI dağıtım adı `orbis-recon`; komut ve Python paketi `orbis`.

orbis, güvenlik araçlarını (Nmap, FFUF, WhatWeb, httpx, Gobuster, DNSx) **kapsam kontrollü**,
**önizlemeli** ve **kanıt bağlantılı** biçimde çalıştıran bir CLI'dır. Her araç çıktısı
değişmez gözlemlere dönüştürülür; host, servis, endpoint ve bulgu envanteri bu gözlemlerden
türetilir ve zaman içinde güvenilir biçimde karşılaştırılır.

> ⚠ **Sorumlu kullanım.** orbis yalnızca kendi sistemlerinizde, yazılı izinli testlerde,
> laboratuvar ve CTF ortamlarında kullanılmalıdır. Kapsam yöneticisi bir korkuluktur;
> yasal izin belgesi değildir. Yetkisiz tarama Türkiye'de TCK md. 243–245 kapsamında suçtur.
> orbis istismar modülü içermez ve kendi zafiyet imza veritabanını geliştirmez.

## In English (summary)

**orbis** is a modular reconnaissance and orchestration CLI for security tools (Nmap, FFUF,
WhatWeb, httpx, Gobuster, DNSx, plus plugins such as Nuclei and Subfinder). Every run is
**scope-checked**, **previewed** (exact command, meaning of each parameter, scope decision) and
**evidence-linked** (each finding traces back to the scan, raw output file and location).

- **Who it is for:** penetration testers, security engineers and CTF players working on systems
  they own or are explicitly authorised to test.
- **Ethical boundary:** use orbis only on your own systems, in written-authorised tests, labs
  and CTFs. The scope manager is a guard rail, not a legal permit. orbis ships no exploit
  modules and accepts none (see CONTRIBUTING.md).
- **Install:** from source — `git clone https://github.com/Serhat-92/orbis && cd orbis &&
  uv sync --extra dev` (or `pip install -e '.[dev]'`), then `orbis doctor`. External tools are
  not bundled. **Not published on PyPI yet.**
- **Status:** `v0.6.0`, **pre-alpha — APIs, CLI output and data formats may still change.**
  What will be frozen from v1.0 (SDK, workspace schema, exit/error codes, `--json` of 7
  commands, JSON report) is listed in [docs/stability.md](docs/stability.md).
  The user interface supports Turkish and English (`ORBIS_LANG=en`); most documentation is
  currently in Turkish.
- **Plugins run code:** approving a plugin runs its code with orbis's privileges; `verified`
  means "reviewed", not "sandboxed".
- **Security reports:** privately via [GitHub security advisories](https://github.com/Serhat-92/orbis/security/advisories/new) (SECURITY.md).
- **License:** Apache-2.0.

## Neden orbis?

Recon araçlarını zincirleyen başka projeler de var; orbis'i ayıran üç şey var. **Önizleme:**
çalıştırılacak komut, her parametrenin anlamı, kapsam kararı ve kaydedilecek coverage çalışmadan
önce gösterilir; çalıştırılan komut önizlenenle birebir aynıdır. **Kanıt:** rapordaki her servis,
endpoint ve bulgu, onu üreten taramaya, ham çıktı dosyasına, dosya içindeki konuma ve maskelenmiş
komuta kadar izlenebilir. **Kapsam farkında diff:** bir şey yalnızca yeni çalışma onu gerçekten
kapsadıysa ve bulamadıysa "kaldırıldı" sayılır; dar bir ikinci tarama "doğrulanamadı" der,
yanlış alarm vermez.

## Durum

`v0.6.0` — Faz 6 (Plugin ekosistemi): yeni araç adaptörleri çekirdeğe dokunmadan, ayrı paketler
olarak yazılır ([plugin rehberi](docs/plugin-guide/README.md), şablon `templates/plugin/`,
`orbis.sdk`, `orbis plugin test` ile 15 sözleşme kuralı). Örnek topluluk adaptörleri:
[Subfinder](plugins/orbis-subfinder/README.md) ve [Nuclei](plugins/orbis-nuclei/README.md).
Faz 5'ten `orbis tui` ([docs/tui.md](docs/tui.md)), HTML/JSON rapor
([docs/reports.md](docs/reports.md)), Türkçe/İngilizce arayüz; Faz 4'ten workflow'lar
([docs/workflows.md](docs/workflows.md)); Faz 3'ten kapsam farkında diff, adaylar, korelasyon,
bulgular. Ayrıntı: [docs/roadmap.md](docs/roadmap.md); gerçek araçlarla uçtan uca kayıtlar:
[docs/demo.md](docs/demo.md). v1.0'dan itibaren neyin kırılmayacağı (SDK, workspace şeması,
çıkış ve hata kodları, 8 komutun `--json` çıktısı, JSON rapor):
[docs/stability.md](docs/stability.md).

> **v0.6.0'da kırıcı değişiklik:** harici plugin'ler (`orbis.plugins` entry point'leri) artık
> **onay verilmeden içe aktarılmaz** (`orbis plugin install <dağıtım>`); manifestteki `trust:`
> beyanı yok sayılır; uyumsuz `plugin_api` `E2005` ile reddedilir; `orbis plugin list` çıktısı
> değişti — [CHANGELOG](CHANGELOG.md).

## Kurulum

> **Pre-alpha:** API'ler, CLI çıktısı ve veri biçimleri değişebilir (kırıcı değişiklikler
> CHANGELOG'da işaretlenir). orbis **PyPI'de yayımlanmadı**; kurulum kaynaktan yapılır.

```bash
git clone https://github.com/Serhat-92/orbis && cd orbis
uv sync --extra dev            # veya: python -m venv .venv && pip install -e '.[dev]'
orbis doctor                   # hangi araçlar kurulu, hangi sürüm, yanlış program var mı?
```

Dış araçlar ve wordlist'ler paketlenmez; sistem paket yöneticinizle kurun (`orbis doctor`
eksikleri ve yanlış programları — ör. Python `httpx` CLI'ı — gösterir). SecLists varsa
wordlist'ler otomatik bulunur; yoksa: `orbis config set wordlists.web.standard <yol>`.

## 5 dakikada ilk kullanım (yerel laboratuvar)

Depodaki laboratuvar yalnızca `127.0.0.1` üzerinde iki port açar (nginx `18080`, OpenSSH `12222`):

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait

orbis init lab                                         # workspace + tek seferlik kullanım beyanı
orbis scope add 127.0.0.1 --tests active-discovery,active-web
orbis scope add 12222,18080 --kind port                # yalnızca lab portları
orbis scan services 127.0.0.1 --ports 12222,18080      # önizle → onayla → çalıştır
orbis suggest                                          # ör. [1] whatweb → http://127.0.0.1:18080/
orbis suggest run 1
orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt
orbis assets show 127.0.0.1                            # tek ağaç, her bilginin kaynağı
orbis findings list
orbis report generate --format html                    # reports/…html: tek dosya, CSP, JS yok (md, json da var)
```

Aynı akış terminal arayüzünden, yalnızca klavyeyle (`n` yeni, `Enter` seçili satırda eylem,
`?` tüm kısayollar):

```bash
orbis tui                      # Scans: n → önizleme → y · Dashboard: öneride Enter · Reports: n
ORBIS_LANG=en orbis tui        # İngilizce arayüz
```

Aynı keşif tek komutla, workflow olarak (FFUF adımı onay ister):

```bash
orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080
```

Port kuralı varken portları açıkça vermeyen bir tarama (`--profile fast` → en yaygın 100 port)
çalıştırılmadan reddedilir: aynı makinedeki lab dışı servislere dokunmaz.

## Değişiklikleri karşılaştırma

Lab'da `/admin` silinip `/secret` eklendikten ve SSH durdurulduktan sonra, Nmap yalnızca 18080'e
**daha dar** bir profille tekrar çalıştırıldığında ([tam kayıt](docs/demo.md)):

```text
$ orbis diff --last 2 --changes-only
Karşılaştırma: tarama 0001+0002+0003 → 0004+0005+0006
  NEW           http://127.0.0.1:18080/secret        301
  CHANGED       http://127.0.0.1:18080/robots.txt    content_length: 51 → 851
  REMOVED       http://127.0.0.1:18080/admin         (aynı wordlist ile kontrol edildi, bulunamadı)
  UNVERIFIED    127.0.0.1  tcp/12222                 (yeni çalışma bu portu tamamlanmış olarak kapsamadı)
Özet: 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan, 8 değişmeyen
```

SSH gerçekten durduruldu ama ikinci tarama 12222'yi kapsamadı; orbis bunu "kaldırıldı" değil
"doğrulanamadı" olarak gösterir. Aynı karşılaştırma raporun "Değişiklikler" bölümündedir.

## Komutlar (özet)

Tüm komutlar ve seçenekler: [CLI başvurusu](docs/cli-reference.md) ([English](docs/en/cli-reference.md)).

```bash
orbis scope check <hedef>                      # karar ve nedeni (hiçbir şey çalıştırmaz)
orbis scan services <ip> --ports 22,80 --dry-run
orbis scan web <url> --tool whatweb|httpx
orbis scan run ffuf|gobuster|dnsx …
orbis import nmap ./eski-tarama.xml            # platform dışı tarama (origin=import)
orbis history · orbis assets list [--type service|endpoint|technology] [--limit N --offset M]
orbis diff 0001 0004 [--type service] [--changes-only] · orbis diff --last 2 [--tool nmap]
orbis scope candidates [accept|reject <değer>] # keşfedilen, kapsam kararı bekleyen ad/IP'ler
orbis assets resolve <ip:tcp/port> --attr product --value nginx   # çelişkide öncelikli değer
orbis assets merge <kanonik> <takma-ad> · orbis assets unmerge <takma-ad>
orbis findings list|show F-0001 · orbis findings status F-0001 false_positive --note "…"
orbis workflow list                                    # şablonlar: web-recon-basic, quick-inventory, dns-recon
orbis workflow validate|show web-recon-basic -i target=10.10.10.5   # doğrulama ve risk özeti
orbis workflow run web-recon-basic -i target=10.10.10.5 [--dry-run]   # özet + onay, sonra görevler (docs/workflows.md)
orbis workflow approve R-0001 dirs --all · resume · status · history · cancel
orbis --json <komut>                           # betikler için JSON çıktı (şemalar: docs/stability.md)
orbis --quiet <komut> · orbis --no-color <komut>  # yalnızca hata/sonuç · renksiz
orbis report generate -f html|json [-o kopya] [--diff 0001 0004]
orbis replay 0004 [--parser nmap_xml@2] · orbis replay diff|apply 0004 P-0001   # ham çıktıyı yeniden ayrıştır (docs/replay.md)
orbis assets suggestions · accept|reject S-0001   # "aynı varlık olabilir" önerileri; kendiliğinden birleştirmez (docs/correlation-l3.md)
orbis workspace rebuild                        # türetilmiş her şeyi tüm gözlemlerden yeniden hesapla (docs/performance.md)
orbis tui                                      # terminal arayüzü (docs/tui.md)
```

Root gerektiren parametreler (`-sS`, `-O` …) için platform root olarak çalışmaz; yalnızca araç
süreci tek seferlik yükseltilir:

```bash
sudo -v                                        # kimliği önbelleğe al (parolayı orbis görmez)
orbis scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
```

## Plugin'ler

```bash
pip install ./plugins/orbis-nuclei          # paketi siz kurarsınız; orbis indirmez
orbis plugin list                           # kaynak, güven seviyesi, plugin_api, durum
orbis plugin install orbis-nuclei           # uyarıyı gösterir, onay ister, sonra yükler
orbis plugin test ./my-plugin --verified    # kendi plugin'iniz için sözleşme testleri
```

> **Plugin'ler kod çalıştırır.** Bir orbis plugin'ini onayladığınızda (`orbis plugin
> install`), o paketin kodu orbis ile aynı yetkide çalışır: dosyalarınızı okuyabilir, ağa
> erişebilir, workspace'inizdeki müşteri verisini görebilir ve tarama sonuçlarını
> değiştirebilir. `verified` işareti, bakımcıların o sürümü incelediğini gösterir; bir
> güvenlik sınırı değildir. Yalnızca kaynağını incelediğiniz ya da yayımlayanına
> güvendiğiniz plugin'leri onaylayın; sürüm değiştiğinde onay yeniden istenir. Hassas
> müşteri verisi içeren workspace'lerde community plugin kullanmayın.

İzolasyon ve imzalama araştırması: [docs/research/plugin-isolation.md](docs/research/plugin-isolation.md).

## Güvenlik tasarımı (özet)

| Önlem | Nerede |
|---|---|
| Varsayılan ret, exclude her zaman kazanır, test türü ve zaman penceresi | `scope/evaluator.py` |
| Alan adı → çözümlenen IP de kapsamda olmalı (ağ düzeyi işlemler); Nmap'te IP sabitleme | `scope/evaluator.py`, `scope/resolver.py` |
| `ScopeDecision` olmadan süreç başlatılamaz; karar nesnesi taklit edilemez | `execution/runner.py` |
| Shell yok, argv tuple, `--` seçenek sonu, `-` ile başlayan hedef reddi (T1/T2) | `execution/`, `adapters/nmap` |
| `subprocess` yalnızca `execution/` içinde (Ruff banned-api) | `pyproject.toml` |
| Süreç grubu, SIGTERM→SIGKILL, timeout, çıktı boyutu sınırı | `execution/runner.py` |
| defusedxml ile XML (T3), workspace adı ve yol doğrulama (T4) | `parsers/`, `workspace/` |
| Maskeleme (T6), ANSI/OSC temizleme (T9), root olarak çalışmama (T11) | `security/`, `cli/main.py` |
| Yalnızca eklemeli `audit.jsonl` (önizlemeler dahil) | `security/audit.py` |
| Web araçlarında yönlendirme takibi kapalı; dosya okuyan/yazan veya komut çalıştıran bayraklar yasak (ffuf `-input-cmd`, WhatWeb `--custom-plugin` …) | `adapters/*/manifest.yaml` |
| Raporda her değişken kaçışlanır (T8) ve maskelenir (T6); rapor yalnızca `reports/` altına yazılır | `reporting/` |
| Öneri ve workflow filtrelerinde `eval` yok (ADR-006); adaylar hiçbir zaman öneri girdisi değildir | `workflow/` |
| Rapordaki komutlarda workspace ve ev dizini yolları kısaltılır (`<workspace>`, `~/`) | `reporting/markdown.py` |

Risk durumu: [docs/risks.md](docs/risks.md).

## Geliştirme

```bash
ruff check . && ruff format --check .
mypy
pytest --cov --cov-report=json && python scripts/coverage_gate.py   # birim + özellik + güvenlik + kapsam eşikleri
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait   # yalnızca lab adres:port'ları
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
```

Entegrasyon testleri yalnızca laboratuvara karşı çalışır (CI'da her PR'da).

## Lisans

Apache-2.0 (bkz. [docs/adr/0007-license.md](docs/adr/0007-license.md)).
