# Üçüncü taraf araçlar ve lisanslar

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

| İmaj | Lisans | Not |
|---|---|---|
| `nginx:1.27-alpine` | BSD-2-Clause (nginx) | Bilinen durumlu web hedefi |
| `coredns/coredns:1.12.1` | Apache-2.0 | Lab DNS; forward eklentisi yok, dışarı sorgu iletilmez |
| `linuxserver/openssh-server` | GPL-3.0 (imaj), OpenSSH: BSD tarzı | Lab SSH hedefi |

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
