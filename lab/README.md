# Laboratuvar ortamı

Entegrasyon testleri için bilinen durumlu hedefler. Bkz. spec 17.6.

| Hedef | Adres | Bilinen durum |
|---|---|---|
| web-static (nginx) | http://127.0.0.1:18080/ | `/admin/` (200), `/backup/` (403), `/uploads/`, `/assets/`, `robots.txt` |
| ssh | 127.0.0.1:12222 | OpenSSH, parola girişi kapalı |

```bash
docker compose -f lab/docker-compose.yml up -d
ARACIM_LAB_URL=http://127.0.0.1:18080/ pytest -m integration
docker compose -f lab/docker-compose.yml down
```

`ARACIM_LAB_URL` verilmezse entegrasyon testleri `lab/web-static` dizinini Python'un
yerleşik HTTP sunucusuyla 127.0.0.1 üzerinde rastgele bir portta sunar (Docker gerekmez).

`wordlist-small.txt` bilinçli olarak küçük tutulmuştur: hem var olan hem olmayan yollar içerir.
