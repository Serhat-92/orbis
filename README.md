# aracim

> Modüler siber güvenlik keşif ve orkestrasyon platformu — **yalnızca yetkili hedefler için.**
> Çalışma adı; nihai isim Faz 0'da belirlenecek.

aracim, güvenlik araçlarını (ilk sürümde Nmap) **kapsam kontrollü**, **önizlemeli** ve
**kanıt bağlantılı** biçimde çalıştıran bir CLI'dır. Her araç çıktısı değişmez
gözlemlere dönüştürülür; host ve servis envanteri bu gözlemlerden türetilir.

> ⚠ **Sorumlu kullanım.** aracim yalnızca kendi sistemlerinizde, yazılı izinli testlerde,
> laboratuvar ve CTF ortamlarında kullanılmalıdır. Kapsam yöneticisi bir korkuluktur;
> yasal izin belgesi değildir. Yetkisiz tarama Türkiye'de TCK md. 243–245 kapsamında suçtur.

## Durum

`v0.2.0.dev0` — Faz 2: çoklu araç (Nmap, FFUF, WhatWeb, httpx, Gobuster), öneri motoru,
Markdown rapor, içe aktarma (bkz. [docs/roadmap.md](docs/roadmap.md)).

## Kurulum (geliştirme)

```bash
uv sync --extra dev            # veya: python -m venv .venv && pip install -e '.[dev]'
aracim doctor          # nmap kurulu ve destekleniyor mu?
```

Dış araçlar ve wordlist'ler paketlenmez; sistem paket yöneticinizle kurun (`aracim doctor`
eksikleri ve yanlış programları — ör. Python `httpx` CLI'ı — gösterir). SecLists varsa
wordlist'ler otomatik bulunur; yoksa: `aracim config set wordlists.web.standard <yol>`.

## İlk kullanım

```bash
aracim init htb-lab-01                         # workspace + tek seferlik kullanım beyanı
aracim scope add 10.10.10.5 --tests active-discovery,active-web
aracim scope exclude 10.10.10.1
aracim scope check 10.10.10.5                  # karar ve nedeni (hiçbir şey çalıştırmaz)
aracim scan services 10.10.10.5 --profile fast --dry-run   # yalnızca önizle
aracim scan services 10.10.10.5 --profile fast              # önizle → onayla → çalıştır
aracim history
aracim assets list
aracim assets show 10.10.10.5                  # her servis için kanıt zinciri
aracim kb param nmap -- -sV
```

### Web keşfi ve öneriler (Faz 2)

```bash
aracim scan services 10.10.10.5 --profile fast   # bittiğinde sonraki adımlar önerilir
aracim suggest                                   # ör. [1] whatweb → http://10.10.10.5/
aracim suggest run 1                             # önizle → onayla → çalıştır
aracim scan web http://10.10.10.5/ --tool httpx  # teknoloji tespiti
aracim scan run ffuf http://10.10.10.5/ -w /usr/share/seclists/Discovery/Web-Content/common.txt
aracim assets list --type endpoint
aracim import nmap ./eski-tarama.xml             # platform dışı tarama (origin=import)
aracim report generate --name htb-lab-01         # reports/htb-lab-01.md, kanıt bağlantılı
aracim --json history                            # betikler için JSON çıktı
```

Root gerektiren parametreler (`-sS`, `-O` …) için platform root olarak çalışmaz; yalnızca araç
süreci tek seferlik yükseltilir:

```bash
sudo -v                                        # kimliği önbelleğe al (parolayı aracim görmez)
aracim scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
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
