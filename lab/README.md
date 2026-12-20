# Laboratuvar ortamı

English: [The lab](../docs/en/lab.md)

Entegrasyon testleri için bilinen durumlu hedefler. Bkz. spec 17.6.

| Hedef | Adres | Bilinen durum |
|---|---|---|
| web-static (nginx) | http://127.0.0.1:18080/ | `/admin/` (200), `/backup/` (403), `/uploads/`, `/assets/`, `robots.txt` |
| uygulama A (aynı nginx, TLS) | https://127.0.0.1:18443/ ve https://127.0.0.2:18443/ | Aynı içerik, aynı sertifika (`a`), aynı `favicon.ico`: korelasyon Seviye 3 "aynı uygulama" |
| uygulama B (aynı nginx, TLS) | https://127.0.0.2:18444/ | Farklı içerik, farklı sertifika (`b`), farklı favicon: negatif örnek. 404 sayfası A ile aynı (favicon yanlış pozitif testi) |
| ssh | 127.0.0.1:12222 | OpenSSH, parola girişi kapalı |
| dns (CoreDNS) | 127.0.0.1:15353 (UDP+TCP) | `lab.example`, `partner.example` zonları; forward yok (lab dışı adlar REFUSED) |

```bash
lab/gen-certs.sh                      # TLS sertifikaları (lab/certs/, depoya commit EDİLMEZ)
docker compose -f lab/docker-compose.yml up -d
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
docker compose -f lab/docker-compose.yml down
```

`ORBIS_LAB_URL` / `ORBIS_LAB_DNS` verilmezse entegrasyon testleri atlanır; CI'da (`ORBIS_LAB_REQUIRED=1`)
başarısız olur. Araçlar yalnızca lab'a karşı çalışır.

**Lab hedefleri açıkça ve yalnızca şu adres:port'lardır:** `127.0.0.1:{18080,18443,12222,15353}`,
`127.0.0.2:{18443,18444}`. `127.0.0.2` yalnızca "iki host, aynı uygulama" senaryosu içindir (Linux'ta
loopback); `127.0.0.0/8`'in geri kalanı lab değildir. Ağ bekçisi (`tests/netguard.py` `LAB_ENDPOINTS`) ve
entegrasyon testlerinin kapsamı (`tests/integration/conftest.py`) bu listeyi kullanır.

**TLS sertifikaları** `lab/gen-certs.sh` ile `openssl` kullanılarak lab her açılırken üretilir (yerelde ve
CI'da aynı betik); `lab/certs/` `.gitignore`'dadır, özel anahtar depoya hiçbir zaman girmez. CN/SAN
yalnızca `localhost`, `127.0.0.1`, `127.0.0.2`; 2 günlük, kendinden imzalı.

`wordlist-small.txt` bilinçli olarak küçük tutulmuştur: hem var olan hem olmayan yollar içerir.

## DNS zonları (`lab/coredns/`)

| Ad | Yanıt | Senaryo |
|---|---|---|
| `web`, `ssh`, `ns` | 127.0.0.1 | Kapsam içi |
| `ext` | 198.51.100.7 | Ad kapsamda, IP kapsam dışı: ağ taraması reddedilmeli (bu adrese paket gönderilmez) |
| `alias` | CNAME → `web` | Kapsam içi zincir |
| `saas` | CNAME → `svc.partner.example` (198.51.100.8) | Zincir sonu kapsam dışı: uyarı |
| `v6` | AAAA 2001:db8::10 | IPv4 kapsamı IPv6'yı kapsamaz |
| `*.wild` | 127.0.0.1 | Wildcard DNS: işaretlenir, aday listesine toplu düşmez |
| `missing` | NXDOMAIN | |

Fixture'ları yeniden yakalamak: `ORBIS_LAB_URL=… ORBIS_LAB_DNS=127.0.0.1:15353 python scripts/capture_fixtures.py dnsx`
veya GitHub Actions'ta **Capture fixtures** iş akışı.
