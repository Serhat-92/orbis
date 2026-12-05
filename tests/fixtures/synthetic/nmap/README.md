# Sentetik Nmap fixture'ları

> Bu dosyalar elle hazırlanmıştır. Gerçek lab çıktıları `tests/fixtures/nmap/` altındadır.

| Dosya | Kaynak | Komut |
|---|---|---|
| `7.94/basic_services.xml` | Elle hazırlandı (7.94SVN biçimi, `hosthint` yok) | `nmap -sV --top-ports 100 -oX raw.xml 192.0.2.10` |
| `7.95/basic_services.xml` | Elle hazırlandı; script çıktısında bilinçli ANSI/OSC ve `<script>` | `nmap -sV -sC --top-ports 1000 ...` |
| `7.95/host_down.xml` | Elle hazırlandı (boş sonuç) | |
| `7.95/truncated.xml` | `basic_services.xml`'in ikinci host ortasında kesilmiş hali | |

Tüm IP'ler `192.0.2.0/24` (RFC 5737), adlar `example.com` altındadır.
Gerçek çıktılar lab ortamından `scripts/capture_fixtures.py` ile üretilir.
