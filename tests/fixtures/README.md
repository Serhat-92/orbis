# Fixture'lar

| Araç | Dosya | Kaynak |
|---|---|---|
| Nmap | `nmap/**` | bkz. `nmap/README.md` |
| FFUF | `ffuf/2.1/basic.json`, `empty.json`, `truncated.json` | Elle hazırlandı (ffuf 2.1 `-of json` biçimi); `basic` bilinçli bir `javascript:` URL'si içerir |
| WhatWeb | `whatweb/0.5/basic.json`, `truncated.json` | Elle hazırlandı (0.5.5 `--log-json`); başlıkta bilinçli `<script>` |
| httpx | `httpx/1.6/basic.jsonl` | Elle hazırlandı (ProjectDiscovery 1.6); `failed`, eski alan adları ve bozuk satır içerir |
| Gobuster | `gobuster/3.8/basic.txt` | **Gerçek** gobuster 3.8.2 çıktısı (`lab/web-static`, 127.0.0.1) |
| Gobuster | `gobuster/3.6/basic.txt` | Elle hazırlandı (3.6 biçimi: baştaki `/`, mutlak yönlendirme) + tanınmayan satır |

Tüm IP'ler `192.0.2.0/24` (RFC 5737), adlar `example.com` altındadır. Golden dosyalar:
`python -m tests.golden.update_golden` (farklar kod incelemesinde gözle kontrol edilir).
