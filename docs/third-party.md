# Üçüncü taraf araçlar ve lisanslar

English: [Third-party tools and licenses](en/third-party.md)

orbis dış araçları **paketlemez ve dağıtmaz**; yalnızca kullanıcının kendi sistemine kurduğu
ikili dosyaları ayrı süreçler olarak çağırır ve çıktılarını okur (spec 18.2). Aşağıdaki lisanslar
ilgili araçların kendilerine aittir; orbis'in lisansı (Apache-2.0) bu araçları kapsamaz.

## Çağrılan araçlar

| Araç | Lisans | Nasıl kullanılır | Not |
|---|---|---|---|
| Nmap | NPSL (Nmap Public Source License) | Kurulu `nmap` ikilisi çağrılır | NPSL, Nmap'i yeniden dağıtan ürünlere koşullar getirir; orbis Nmap'i dağıtmaz. |
| FFUF | MIT | Kurulu `ffuf` ikilisi | |
| Gobuster | Apache-2.0 | Kurulu `gobuster` ikilisi | |
| WhatWeb | GPL-2.0 | Kurulu `whatweb` programı | GPL kodu orbis'e dahil edilmez; ayrı süreç olarak çalışır. |
| httpx (ProjectDiscovery) | MIT | Kurulu `httpx` ikilisi | Python `httpx` CLI'ı farklı bir projedir. `-duc` ile güncelleme kontrolü kapalı. |
| dnsx (ProjectDiscovery) | MIT | Kurulu `dnsx` ikilisi | `-duc` ile güncelleme kontrolü kapalı; sorgular yalnızca verilen çözücüye (`-r`) gider. |

## Topluluk adaptörlerinin çağırdığı araçlar (`plugins/`, ayrı paketler)

| Araç | Lisans | Nasıl kullanılır | Not |
|---|---|---|---|
| Nuclei (ProjectDiscovery) | MIT | Kurulu `nuclei` ikilisi (`orbis-nuclei` plugin'i) | `-duc -ni -ept dns,whois` zorunlu; şablonlar kullanıcının `nuclei-templates` dizininden veya `-t` ile yerel yoldan gelir, orbis şablon indirmez ve paketlemez. Depodaki `plugins/orbis-nuclei/lab-templates` orbis'e aittir (Apache-2.0). |
| Subfinder (ProjectDiscovery) | MIT | Kurulu `subfinder` ikilisi (`orbis-subfinder` plugin'i) | `-duc` zorunlu; pasif kaynak API anahtarları aracın kendi yapılandırmasındadır, orbis okumaz. |

## Laboratuvar imajları (yalnızca test ortamı, `lab/docker-compose.yml`)

| İmaj | Lisans | Sabit özet (çoklu mimari dizin) | Not |
|---|---|---|---|
| `nginx:1.27-alpine` | BSD-2-Clause (nginx) | `sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10` | Bilinen durumlu web hedefi |
| `coredns/coredns:1.12.1` | Apache-2.0 | `sha256:e8c262566636e6bc340ece6473b0eed193cad045384401529721ddbe6463d31c` | Lab DNS; forward eklentisi yok, dışarı sorgu iletilmez |
| `linuxserver/openssh-server:latest` | GPL-3.0 (imaj), OpenSSH: BSD tarzı | `sha256:8cdd15198d23b44b2d5f2c229927f02f02a4cdce2e11cb430d0ef406160fb210` | Lab SSH hedefi |

İmajlar `lab/docker-compose.yml`'de **etiket + özetle** sabitlenir (`ad:etiket@sha256:…`). Docker
etiketi değil özeti kullanır: etiket başka bir içeriğe taşınırsa lab değişmez.
`tests/unit/test_workflow_pins.py` her imajın özetle sabit olduğunu denetler.

Güncellemek için (bakımcı; yalnızca kayıt meta verisi, imaj çekilmez):

```bash
repo=coredns/coredns; tag=1.12.1
tok=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$repo:pull" | jq -r .token)
curl -sI -H "Authorization: Bearer $tok" \
  -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' \
  "https://registry-1.docker.io/v2/$repo/manifests/$tag" | grep -i docker-content-digest
```

(`nginx` için depo adı `library/nginx`.) Yeni özet compose'a yazılır ve CHANGELOG'a işlenir.

## Python bağımlılıkları (doğrudan)

| Paket | Lisans |
|---|---|
| typer | MIT |
| rich | MIT |
| pydantic | MIT |
| PyYAML | MIT |
| SQLAlchemy | MIT |
| Alembic | MIT |
| defusedxml | PSF-2.0 |
| platformdirs | MIT |
| Jinja2 | BSD-3-Clause |
| dnspython | ISC |
| Textual | MIT |

Kilitli sürümler `uv.lock` içindedir; CI'da `pip-audit` ile bilinen güvenlik açıkları taranır.
