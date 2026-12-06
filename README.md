# orbis

> Modüler siber güvenlik keşif ve orkestrasyon platformu — **yalnızca yetkili hedefler için.**
> PyPI dağıtım adı `orbis-recon`; komut ve Python paketi `orbis`.

orbis, güvenlik araçlarını (ilk sürümde Nmap) **kapsam kontrollü**, **önizlemeli** ve
**kanıt bağlantılı** biçimde çalıştıran bir CLI'dır. Her araç çıktısı değişmez
gözlemlere dönüştürülür; host ve servis envanteri bu gözlemlerden türetilir.

> ⚠ **Sorumlu kullanım.** orbis yalnızca kendi sistemlerinizde, yazılı izinli testlerde,
> laboratuvar ve CTF ortamlarında kullanılmalıdır. Kapsam yöneticisi bir korkuluktur;
> yasal izin belgesi değildir. Yetkisiz tarama Türkiye'de TCK md. 243–245 kapsamında suçtur.

## Durum

`v0.2.0` — Faz 2: çoklu araç (Nmap, FFUF, WhatWeb, httpx, Gobuster), öneri motoru,
Markdown rapor, içe aktarma (bkz. [docs/roadmap.md](docs/roadmap.md)).

## Kurulum (geliştirme)

```bash
uv sync --extra dev            # veya: python -m venv .venv && pip install -e '.[dev]'
orbis doctor          # nmap kurulu ve destekleniyor mu?
```

Dış araçlar ve wordlist'ler paketlenmez; sistem paket yöneticinizle kurun (`orbis doctor`
eksikleri ve yanlış programları — ör. Python `httpx` CLI'ı — gösterir). SecLists varsa
wordlist'ler otomatik bulunur; yoksa: `orbis config set wordlists.web.standard <yol>`.

## İlk kullanım

```bash
orbis init htb-lab-01                         # workspace + tek seferlik kullanım beyanı
orbis scope add 10.10.10.5 --tests active-discovery,active-web
orbis scope exclude 10.10.10.1
orbis scope check 10.10.10.5                  # karar ve nedeni (hiçbir şey çalıştırmaz)
orbis scan services 10.10.10.5 --profile fast --dry-run   # yalnızca önizle
orbis scan services 10.10.10.5 --profile fast              # önizle → onayla → çalıştır
orbis history
orbis assets list
orbis assets show 10.10.10.5                  # her servis için kanıt zinciri
orbis kb param nmap -- -sV
```

### Web keşfi ve öneriler (Faz 2)

```bash
orbis scan services 10.10.10.5 --profile fast   # bittiğinde sonraki adımlar önerilir
orbis suggest                                   # ör. [1] whatweb → http://10.10.10.5/
orbis suggest run 1                             # önizle → onayla → çalıştır
orbis scan web http://10.10.10.5/ --tool httpx  # teknoloji tespiti
orbis scan run ffuf http://10.10.10.5/ -w /usr/share/seclists/Discovery/Web-Content/common.txt
orbis assets list --type endpoint
orbis import nmap ./eski-tarama.xml             # platform dışı tarama (origin=import)
orbis report generate --name htb-lab-01         # reports/htb-lab-01.md, kanıt bağlantılı
orbis --json history                            # betikler için JSON çıktı
```

### Değişiklikleri karşılaştırma (Faz 3)

```bash
orbis diff 0001 0004                             # Yeni / Değişti / Kaldırıldı / Doğrulanamadı
orbis diff --last 2 --tool nmap --changes-only
```

### DNS ve aday akışı (Faz 3)

```bash
orbis config set dns.resolver 127.0.0.1:15353      # isteğe bağlı: belirli bir çözücü (sistem çözücüsü değil)
orbis scan run dnsx web.lab.example ext.lab.example
orbis scope candidates                             # keşfedilen, kapsam kararı bekleyen ad/IP'ler
orbis scope candidates accept 198.51.100.7         # veya: reject … (sonra karar vermek için hiçbir şey yapmayın)
```

Kapsam içi bir ad kapsam dışı bir IP'ye çözümlenirse ağ taraması reddedilir; adaylar hiçbir
öneri veya taramanın girdisi olmaz.

Bir varlık yalnızca yeni tarama onu aynı kapsamla (port aralığı, wordlist) tamamladıysa
"Kaldırıldı" sayılır; aksi hâlde "Doğrulanamadı" gösterilir.
```

Root gerektiren parametreler (`-sS`, `-O` …) için platform root olarak çalışmaz; yalnızca araç
süreci tek seferlik yükseltilir:

```bash
sudo -v                                        # kimliği önbelleğe al (parolayı orbis görmez)
orbis scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
```

## Güvenlik tasarımı (özet)

| Önlem | Nerede |
|---|---|
| Varsayılan ret, exclude her zaman kazanır, test türü ve zaman penceresi | `scope/evaluator.py` |
| Alan adı → çözümlenen IP de kapsamda olmalı (ağ düzeyi işlemler) | `scope/evaluator.py` |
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

## Geliştirme

```bash
ruff check . && ruff format --check .
mypy
pytest --cov --cov-report=json && python scripts/coverage_gate.py   # birim + özellik + güvenlik + kapsam eşikleri
pytest -m integration       # gerçek nmap ile (localhost)
```

## Lisans

Apache-2.0 (bkz. [docs/adr/0007-license.md](docs/adr/0007-license.md)).
