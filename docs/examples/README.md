# Rapor örnekleri

Gerçek laboratuvar workspace'inden (`lab/docker-compose.yml`: nginx `127.0.0.1:18080`, OpenSSH
`127.0.0.1:12222`) üretildi; hiçbir araç lab dışına çalışmadı. Taramalar:

1. `nmap` servis taraması (`--ports 12222,18080`)
2. `whatweb`, 3. `httpx` (ProjectDiscovery), 4. `ffuf` (`lab/wordlist-small.txt`,
   `-H 'Authorization: Bearer …'` — raporda maskeli)
5. dar ikinci `nmap` (`--ports 18080`) → SSH servisi `UNVERIFIED` (kaldırıldı sayılmaz)

| Dosya | İçerik |
|---|---|
| [lab-report.html](lab-report.html) | Tek dosya HTML; tarayıcıda doğrudan açılır |
| [lab-report.json](lab-report.json) | Aynı rapor, [şemalı JSON](../schemas/report-v1.json) |

Kanıt bağlantıları (`../scans/…`) yalnızca rapor workspace'in `reports/` dizinindeyken çalışır;
bu kopyalarda hedef dosyalar yoktur.
