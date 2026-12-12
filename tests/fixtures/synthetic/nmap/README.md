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

## 7.993 türevleri (diff testleri)

Gerçek `tests/fixtures/nmap/7.993/lab_services.xml` çıktısından türetilmiştir:

| Dosya | Değişiklik | Diff testinde beklenen |
|---|---|---|
| `7.993/lab_narrow_18080.xml` | Yalnızca 18080 tarandı (`scaninfo services="18080"`), 12222 portu yok | 12222 → `UNVERIFIED` (asla `REMOVED` değil) |
| `7.993/lab_12222_gone.xml` | Aynı portlar tarandı, 12222 artık açık değil | 12222 → `REMOVED` |

## TUI T9 (Faz 5)

| Dosya | Değişiklik |
|---|---|
| `7.993/hostile_banner.xml` | `lab_services.xml`; SSH `product` alanı Rich/Textual markup'ı (`[bold red]`, `[link=…]`, `[blink]`) içerir. XML kontrol karakteri taşıyamaz; ANSI/OSC 52 için httpx fixture'ına bakın. |
