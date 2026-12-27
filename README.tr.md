<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-light.svg">
  <img alt="orbis — kapsam kontrollü, önizlemeli ve kanıt bağlantılı keşif orkestrasyonu" src="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/banner-dark.svg" width="860">
</picture>

**Keşif araçlarınızı öyle çalıştırın ki kapsam dışında hiçbir şey başlamasın, komutu birebir
görmeden hiçbir şey koşmasın ve her sonuç onu üreten çıktıya kadar izlenebilsin.**

[![PyPI](https://img.shields.io/pypi/v/orbis-recon?color=38BDF8&label=pypi%20orbis-recon)](https://pypi.org/project/orbis-recon/)
[![Python](https://img.shields.io/pypi/pyversions/orbis-recon?color=38BDF8)](https://pypi.org/project/orbis-recon/)
[![Lisans](https://img.shields.io/badge/license-Apache--2.0-34D399)](LICENSE)
[![CI](https://github.com/Serhat-92/orbis/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Serhat-92/orbis/actions/workflows/ci.yml)

[Çalışırken gör](#çalışırken-gör) · [2 dakikada dene](#2-dakikada-dene) ·
[Farkı ne](#farkı-ne) · [Nasıl çalışır](#nasıl-çalışır) ·
[Arayüz](#arayüz) · [Belgeler](#belgeler)

[English](README.md) · **Türkçe**

</div>

> ⚠ **Yalnızca yetkili hedefler için.** orbis'i kendi sistemlerinizde, yazılı izinli testlerde,
> laboratuvar ve CTF ortamlarında kullanın. Kapsam yöneticisi bir korkuluktur; yasal izin belgesi
> değildir. Yetkisiz tarama Türkiye'de TCK md. 243–245 kapsamında suçtur. orbis istismar modülü
> içermez ve kendi zafiyet imza veritabanını geliştirmez.

orbis; Nmap, FFUF, WhatWeb, httpx, Gobuster ve DNSx'i çalıştıran bir komut satırı aracıdır
(terminal arayüzü de vardır). Her araç çıktısı değişmez gözlemlere dönüşür; host, servis,
endpoint ve bulgu envanteri bu gözlemlerden türetilir, böylece zaman içinde güvenilir biçimde
karşılaştırılabilir. PyPI dağıtım adı `orbis-recon`; komut ve Python paketi `orbis`.

## Çalışırken gör

`127.0.0.1:8000` üzerindeki yerel bir dinleyiciye karşı gerçek bir oturum: kapsam kuralları,
komut önizlemesi, kanıt bağlantılı varlık ağacı ve kapsam dışı bir hedefin daha hiçbir şey
çalışmadan reddedilmesi.

![orbis demo: kapsam, önizleme, kanıt, red](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/orbis-demo.gif)

## 2 dakikada dene

Docker yok, klonlama yok. orbis dış araçları paketlemez; Nmap'i kendi paket yöneticinizden kurun.

```bash
pipx install orbis-recon          # ya da: pip install orbis-recon
sudo pacman -S nmap               # apt/dnf/brew install nmap — sisteminize göre
orbis doctor                      # hangi araçlar kurulu, hangi sürüm, yanlış program var mı?
```

İkinci bir terminalde, kendinize ait bir hedef başlatın — boş bir klasör yeter:

```bash
mkdir -p /tmp/orbis-target && cd /tmp/orbis-target
python3 -m http.server 8000 --bind 127.0.0.1
```

Birinci terminale dönün:

```bash
orbis init demo --accept-terms                   # --accept-terms sorumlu kullanım beyanını kabul eder
orbis scope add 127.0.0.1 --tests active-discovery
orbis scope add 8000 --kind port                 # yalnızca bu port; makinedeki başka hiçbir şey
orbis scan services 127.0.0.1 --ports 8000       # önizleme → onayınız → çalıştırma
orbis assets show 127.0.0.1                      # tek ağaç; her bilgi kaynağını gösterir
```

Son komut envanteri kanıtıyla birlikte yazar:

```text
127.0.0.1  localhost
├── İlk: 2026-12-27 12:03  Son: 2026-12-27 12:03
└── 8000/tcp http  SimpleHTTPServer 0.6
    └── kaynak: tarama 0001 · nmap · nmap_xml@1 · scans/0001/raw.xml (/nmaprun/host[1]/ports/port[1])
```

Kapsama koymadığınız bir hedefi deneyin — hiçbir şey çalışmaz:

```text
$ orbis scan services 10.10.10.5 --ports 8000
  10.10.10.5    Hedef (kapsam dışı: default-deny; çalıştırılmaz)
✖ Reddedildi: 10.10.10.5: default-deny
```

Sonraki adım: [hızlı başlangıç](docs/quickstart.md) aynı akışı depodaki laboratuvara karşı
çalıştırır (loopback üzerinde web, SSH, DNS ve TLS hedefleri), WhatWeb ile FFUF'u ekler ve rapor
yazar.

## Farkı ne

Keşif araçlarını zincirleyen başka projeler de var. orbis'i üç şey ayırır:

| 🔍 Önizleme | 🧾 Kanıt | 🪢 Kapsam farkında diff |
|---|---|---|
| Hiçbir şey çalışmadan önce orbis; çalıştırılacak komutu, her parametrenin anlamını, kapsam kararını ve kaydedilecek coverage'ı gösterir. Çalışan komut, gördüğünüz komutun aynısıdır. | Rapordaki her servis, endpoint ve bulgu; onu üreten taramaya, ham çıktı dosyasına, dosya içindeki konuma ve maskelenmiş komuta kadar izlenir. | Bir şey yalnızca yeni çalışma onu gerçekten kapsadıysa ve bulamadıysa "kaldırıldı" sayılır. Dar bir ikinci tarama yanlış alarm vermez; "doğrulanamadı" der. |

Sonuncusu pratikte şöyle görünür. Laboratuvarda `/admin` silindi, `/secret` eklendi ve SSH
konteyneri durduruldu; ikinci çalışma **yalnızca** 18080 portunu, aynı wordlist ile kapsadı:

```text
$ orbis diff --last 2 --changes-only
Karşılaştırma: tarama 0001+0003 → 0004+0005
  STATÜ         VARLIK                               AYRINTI
  NEW           http://127.0.0.1:18080/secret        301
  CHANGED       http://127.0.0.1:18080/robots.txt    content_length: 51 → 128
  REMOVED       http://127.0.0.1:18080/admin         (aynı wordlist ile kontrol edildi, bulunamadı)
  UNVERIFIED    127.0.0.1  tcp/12222                 (yeni çalışma bu portu tamamlanmış olarak kapsamadı)
Özet: 1 yeni, 1 değişen, 1 kaldırılan, 1 doğrulanamayan, 6 değişmeyen
```

`/admin` REMOVED, çünkü aynı wordlist onu kontrol etti ve bulamadı. SSH gerçekten durduruldu ama
ikinci çalışma 12222'yi kapsamadı; orbis bunu "kaldırıldı" değil UNVERIFIED sayar.

## Nasıl çalışır

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-light.svg">
  <img alt="orbis akışı: kapsam, önizleme, çalıştırma, gözlem, envanter, rapor ve diff" src="https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/brand/architecture-dark.svg" width="680">
</picture>
</div>

Diyagramdaki kutular İngilizcedir; ayrıntı:
[mimari genel bakış](docs/en/architecture.md).

## Arayüz

Aynı işi yalnızca klavyeyle: `orbis tui` ([belge](docs/tui.md)). Aşağıdaki görüntüler İngilizce
arayüzle (`ORBIS_LANG=en`) alınmıştır; Türkçesi için [docs/tui.md](docs/tui.md).

| Assets: envanter ve kaynakları | Scans: komut, çıkış kodu, kanıt dosyaları |
|---|---|
| [![orbis TUI assets](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/tui-en-assets.png)](docs/images/tui-en-assets.png) | [![orbis TUI scans](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/tui-en-scans.png)](docs/images/tui-en-scans.png) |

`orbis report generate --format html` tek parça, kendi kendine yeten bir HTML dosyası yazar (CSP,
JavaScript yok; Markdown ve JSON da var). Her bulgu kanıtını taşır: ham çıktı dosyası, dosyadaki
konum, SHA-256 ve maskelenmiş komut.

![HTML raporda bir bulgu: kanıt dosyası, SHA-256 ve komut](https://raw.githubusercontent.com/Serhat-92/orbis/main/docs/images/report-evidence.png)

[Rapor belgesi](docs/reports.md) · [örnek rapor](docs/examples/lab-report.html).

## Durum

`v1.0.0` ilk kararlı sürüm. v1.x boyunca neyin kırılmayacağı — SDK, workspace şeması, çıkış ve
hata kodları, 8 komutun `--json` çıktısı ve JSON rapor — [docs/stability.md](docs/stability.md)
içinde. Değişiklikler: [CHANGELOG](CHANGELOG.md). Sırada ne var: [yol haritası](docs/roadmap.md).

Yeni araç adaptörleri çekirdeğe dokunmadan, ayrı paketler olarak yazılır
([plugin rehberi](docs/plugin-guide/README.md), şablon `templates/plugin/`, `orbis.sdk`,
`orbis plugin test` ile 15 sözleşme kuralı). Örnek adaptörler:
[Subfinder](plugins/orbis-subfinder/README.md) ve [Nuclei](plugins/orbis-nuclei/README.md).

Arayüz Türkçe ve İngilizcedir (`ORBIS_LANG=en`). HTML/Markdown rapor ve `diff` çıktısındaki bazı
etiketler v1.0.0'da yalnızca Türkçedir; çeviri sürüyor.

## Belgeler

- [Kurulum](docs/en/install.md) (İngilizce) · [Hızlı başlangıç](docs/quickstart.md) ·
  [Laboratuvar](docs/en/lab.md) (İngilizce)
- [CLI başvurusu](docs/cli-reference.md) · [CLI temelleri](docs/cli.md) ·
  [Terminal arayüzü](docs/tui.md)
- [Kararlılık sözü](docs/stability.md) · [Yayınlama](docs/releasing.md) ·
  [Riskler](docs/risks.md)
- [Plugin rehberi](docs/plugin-guide/README.md) · [Workflow'lar](docs/workflows.md) ·
  [Raporlar](docs/reports.md) · [Uçtan uca kayıtlar](docs/demo.md)

<details>
<summary><b>Tüm komutlar</b></summary>

Her komut ve seçenek: [CLI başvurusu](docs/cli-reference.md).

```bash
orbis scope check <hedef>                      # karar ve gerekçe (hiçbir şey çalıştırmaz)
orbis scan services <ip> --ports 22,80 --dry-run
orbis scan web <url> --tool whatweb|httpx
orbis scan run ffuf|gobuster|dnsx …
orbis import nmap ./eski-tarama.xml            # orbis dışında yapılmış tarama (origin=import)
orbis history · orbis assets list [--type service|endpoint|technology] [--limit N --offset M]
orbis diff 0001 0004 [--type service] [--changes-only] · orbis diff --last 2 [--tool nmap]
orbis scope candidates [accept|reject <değer>] # bulunan ama henüz kapsamda olmayan ad/IP'ler
orbis assets resolve <ip:tcp/port> --attr product --value nginx   # kaynaklar çelişince tercih edilen değer
orbis assets merge <kanonik> <alias> · orbis assets unmerge <alias>
orbis findings list|show F-0001 · orbis findings status F-0001 false_positive --note "…"
orbis workflow list                                    # şablonlar: web-recon-basic, quick-inventory, dns-recon
orbis workflow validate|show web-recon-basic -i target=10.10.10.5   # doğrulama ve risk özeti
orbis workflow run web-recon-basic -i target=10.10.10.5 [--dry-run] # özet + onay, sonra görevler
orbis workflow approve R-0001 dirs --all · resume · status · history · cancel
orbis --json <komut>                           # script'ler için JSON çıktı (şemalar: docs/stability.md)
orbis --quiet <komut> · orbis --no-color <komut>      # yalnızca hata/sonuç · renksiz
orbis report generate -f html|json [-o kopya] [--diff 0001 0004]
orbis replay 0004 [--parser nmap_xml@2] · orbis replay diff|apply 0004 P-0001   # ham çıktıyı yeniden ayrıştır
orbis assets suggestions · accept|reject S-0001   # "aynı varlık olabilir" önerileri; kendiliğinden birleştirmez
orbis workspace rebuild                        # tüm gözlemlerden türetilen her şeyi yeniden hesapla
orbis tui                                      # terminal arayüzü
```

Root isteyen parametrelerde (`-sS`, `-O` …) orbis root olarak çalışmaz; yalnızca araç süreci bir
kez yükseltilir:

```bash
sudo -v                                        # sudo girişinizi önbelleğe alın (orbis parolayı görmez)
orbis scan services 10.10.10.5 --advanced --raw-args "-sS" --sudo
```

</details>

<details>
<summary><b>Güvenlik tasarımı</b></summary>

| Önlem | Nerede |
|---|---|
| Varsayılan ret, exclude her zaman kazanır, test tipi ve zaman penceresi | `scope/evaluator.py` |
| Alan adı → çözülen IP de kapsamda olmalı (ağ seviyesi eylemler); Nmap'te IP sabitleme | `scope/evaluator.py`, `scope/resolver.py` |
| `ScopeDecision` olmadan hiçbir süreç başlamaz; karar nesnesi taklit edilemez | `execution/runner.py` |
| Shell yok, argv tuple, `--` seçenek sonu, `-` ile başlayan hedefler reddedilir (T1/T2) | `execution/`, `adapters/nmap` |
| `subprocess` yalnızca `execution/` içinde (Ruff banned-api) | `pyproject.toml` |
| Süreç grubu, SIGTERM→SIGKILL, timeout, çıktı boyutu sınırı | `execution/runner.py` |
| XML defusedxml ile (T3), workspace adı ve yol doğrulaması (T4) | `parsers/`, `workspace/` |
| Maskeleme (T6), ANSI/OSC temizliği (T9), root olarak çalışmayı reddetme (T11) | `security/`, `cli/main.py` |
| Yalnızca ekleme yapılan `audit.jsonl` (önizlemeler dahil) | `security/audit.py` |
| Web araçları yönlendirme izlemez; dosya okuyan/yazan ya da komut çalıştıran bayraklar yasak (ffuf `-input-cmd`, WhatWeb `--custom-plugin` …) | `adapters/*/manifest.yaml` |
| Rapordaki her değer kaçışlanır (T8) ve maskelenir (T6); raporlar `reports/` altına yazılır (başka yere kopya yalnızca `-o` ile) | `reporting/` |
| Öneri ve workflow filtrelerinde `eval` yok (ADR-006); adaylar önerilere girdi olmaz | `workflow/` |
| Rapor komutlarında workspace ve ev dizini yolları kısaltılır (`<workspace>`, `~/`) | `reporting/markdown.py` |

**Plugin'ler kod çalıştırır.** Bir orbis plugin'ini onayladığınızda (`orbis plugin install`) kodu
orbis ile aynı haklarla çalışır: dosyalarınızı okuyabilir, ağı kullanabilir, workspace'inizdeki
müşteri verisini görebilir ve tarama sonuçlarını değiştirebilir. `verified` işareti o sürümün
bakımcılar tarafından incelendiği anlamına gelir; güvenlik sınırı değildir. Yalnızca kaynağını
okuduğunuz ya da yayıncısına güvendiğiniz plugin'leri onaylayın; yeni sürüm yeniden onay ister.

Risk durumu: [docs/risks.md](docs/risks.md). Üçüncü taraf araçlar ve lisanslar:
[docs/third-party.md](docs/third-party.md). İzolasyon ve imzalama araştırması:
[docs/research/plugin-isolation.md](docs/research/plugin-isolation.md).

</details>

<details>
<summary><b>Geliştirme ve kaynaktan kurulum</b></summary>

```bash
git clone https://github.com/Serhat-92/orbis && cd orbis
uv sync --extra dev            # ya da: python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]'
orbis doctor

ruff check . && ruff format --check .
mypy
pytest --cov --cov-report=json && python scripts/coverage_gate.py   # birim + property + güvenlik + kapsam eşikleri
```

Depodaki laboratuvar birkaç Docker konteyneridir ve yalnızca loopback dinler:
`127.0.0.1:18080` (nginx), `127.0.0.1:12222` (OpenSSH), `127.0.0.1:18443` ve `127.0.0.2:18443`
(aynı uygulama, TLS), `127.0.0.2:18444` (farklı uygulama, TLS), `127.0.0.1:15353` (DNS, UDP+TCP).

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
docker compose -f lab/docker-compose.yml down
```

Entegrasyon testleri yalnızca bu laboratuvara karşı çalışır (CI'da her PR'da). Katkı:
[CONTRIBUTING.md](CONTRIBUTING.md). Güvenlik bildirimleri özel olarak
[GitHub security advisories](https://github.com/Serhat-92/orbis/security/advisories/new)
üzerinden ([SECURITY.md](SECURITY.md)).

</details>

## Geri bildirim arıyoruz

orbis yeni: v1.0.0 ilk kararlı sürüm ve henüz harici kullanıcısı yok. En faydalı şey, yukarıdaki
iki dakikalık başlangıcı çalıştırıp nerede ters geldiğini yazmanız: kafa karıştıran bir mesaj,
eksik bir seçenek, size gerekeni söylemeyen bir önizleme.
[Issue açın](https://github.com/Serhat-92/orbis/issues/new/choose) — nerede takıldığınızı
anlatan tek satır bile yeter.

**Adaptör mü yazacaksınız?** Yeni bir araç ayrı bir pakettir; çekirdek değişmez.
[Plugin rehberi](docs/plugin-guide/README.md) ve `templates/plugin/` şablonuyla başlayın,
`orbis plugin test ./benim-pluginim` ile doğrulayın. Bunu bakımcılardan yardım almadan, sıfırdan
yapmaya razıysanız [harici katkıcı denemesi](docs/contributor-trial.md) tam olarak bunun için
yazıldı: nerede takıldığınıza dair notlarınız asıl çıktıdır.

## Lisans

Apache-2.0 — [LICENSE](LICENSE) ve [ADR-0007](docs/adr/0007-license.md).
