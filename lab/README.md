# Laboratuvar ortamı

Entegrasyon testleri için bilinen durumlu hedefler. Bkz. spec 17.6.

| Hedef | Adres | Bilinen durum |
|---|---|---|
| web-static (nginx) | http://127.0.0.1:18080/ | `/admin/` (200), `/backup/` (403), `/uploads/`, `/assets/`, `robots.txt` |
| ssh | 127.0.0.1:12222 | OpenSSH, parola girişi kapalı |
| dns (CoreDNS) | 127.0.0.1:15353 (UDP+TCP) | `lab.example`, `partner.example` zonları; forward yok (lab dışı adlar REFUSED) |

```bash
docker compose -f lab/docker-compose.yml up -d
ORBIS_LAB_URL=http://127.0.0.1:18080/ ORBIS_LAB_DNS=127.0.0.1:15353 pytest -m integration
docker compose -f lab/docker-compose.yml down
```

`ORBIS_LAB_URL` / `ORBIS_LAB_DNS` verilmezse entegrasyon testleri atlanır; CI'da (`ORBIS_LAB_REQUIRED=1`)
başarısız olur. Araçlar yalnızca lab'a karşı çalışır.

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
