# Keşif Raporu — lab

**Oluşturulma:** <ts>
**Platform sürümü:** orbis <version>
**Kapsam:** 192.0.2.0/24 (r1)

## 1. Özet

| Ölçüt | Değer |
|---|---|
| Host | 1 |
| Açık servis | 2 |
| Endpoint | 7 |
| Teknoloji | 1 |
| Tarama | 5 |
| Bulgu | 3 (3 info) |
| Önceki çalışmaya göre değişiklik | 1 doğrulanamayan |

**Workflow çalışması:** R-0001 (web-recon-basic v1)

| Görev | Durum | Deneme | Tarama | Ayrıntı |
|---|---|---|---|---|
| services | COMPLETED | 1 | 0001 |  |
| dirs\[192.0.2.10:tcp/18080\] | DECLINED | 0 | — | &lt;b&gt;kullanıcı&lt;/b&gt; reddetti |

## 2. Varlıklar

### 192.0.2.10 (lab.example.com)

| Servis | Ürün / Sürüm | Kaynaklar | İlk görülme |
|---|---|---|---|
| tcp/12222 ssh ⚠ son çalışmada UNVERIFIED | OpenSSH 10.3 | nmap (\#0001) | <ts> |
| tcp/18080 http | nginx 1.27.5 | nmap (\#0001, \#0005), whatweb (\#0002), httpx (\#0003), ffuf (\#0004) | <ts> |

**tcp/18080 endpoint'leri**

| URL | Durum | Boyut | Başlık | Teknolojiler |
|---|---|---|---|---|
| http://192.0.2.10:18080/ | 200 | 183 | orbis lab &lt;script&gt;alert(1)&lt;/script&gt; | nginx 1.27.5 |
| http://192.0.2.10:18080/admin | 301 | 169 | — | — |
| http://192.0.2.10:18080/assets | 301 | 169 | — | — |
| http://192.0.2.10:18080/backup | 301 | 169 | — | — |
| http://192.0.2.10:18080/index.html | 200 | 183 | — | — |
| http://192.0.2.10:18080/robots.txt | 200 | 51 | — | — |
| http://192.0.2.10:18080/uploads | 301 | 169 | — | — |

## 3. Bulgular

### F-0001 · info · Sunucu yazılımı sürümünü açıklıyor


- **Konum:** http://192.0.2.10:18080/\#nginx
- **Güven:** firm
- **Durum:** open
- **Kanıt:** `scans/0002/raw.json` (/0/plugins/nginx) — whatweb, tarama 0002; komut: `whatweb -a 1 '--log-json=<workspace>/scans/0002/raw.json' --color=never --no-errors --follow-redirect=never -- http://192.0.2.10:18080/`
- **Kanıt:** `scans/0003/raw.jsonl` (line:1/tech/0) — httpx, tarama 0003; komut: `httpx -u http://192.0.2.10:18080/ -title -status-code -content-length -web-server -ip -tech-detect -hash sha256 -tls-grab -rl 50 -json -o '<workspace>/scans/0003/raw.jsonl' -silent -no-color -duc`
- **Açıklama:** HTTP yanıtı web sunucusu yazılımının tam sürümünü içeriyor. Tek başına bir zafiyet değildir; bilinen açıklarla eşleştirmeyi kolaylaştırır.

### F-0002 · info · Yönetim paneli erişilebilir


- **Konum:** http://192.0.2.10:18080/admin
- **Güven:** tentative
- **Durum:** false\_positive — özel 404 &lt;i&gt;sayfası&lt;/i&gt;
- **Kanıt:** `scans/0004/raw.json` (/results/0) — ffuf, tarama 0004; komut: `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`
- **Açıklama:** Yönetim arayüzüne benzeyen bir yol yanıt veriyor. Erişimin kimlik doğrulamayla korunup korunmadığı elle doğrulanmalı.

### F-0003 · info · Yedek dizini veya dosyası erişilebilir


- **Konum:** http://192.0.2.10:18080/backup
- **Güven:** tentative
- **Durum:** open
- **Kanıt:** `scans/0004/raw.json` (/results/1) — ffuf, tarama 0004; komut: `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`
- **Açıklama:** Yedek olduğu izlenimini veren bir yol yanıt veriyor; içeriği elle incelenmeli.

## 4. Değişiklikler (tarama 0001 → 0005)

*Kapsam farkında karşılaştırma: yeni çalışmanın kapsamadığı hiçbir şey REMOVED sayılmaz; kapsanmayanlar UNVERIFIED'dır.*

| Statü | Varlık | Ayrıntı |
|---|---|---|
| UNVERIFIED | 192.0.2.10  tcp/12222 | (yeni çalışma bu portu tamamlanmış olarak kapsamadı) |

## 5. Keşifler ve kanıtlar

### D-0001 · http://192.0.2.10:18080/


- **Durum kodu:** 200
- **Kaynak:** httpx (tarama 0003, parser httpx\_jsonl@1)
- **Kanıt:** `scans/0003/raw.jsonl` (line:1)
- **Komut:** `httpx -u http://192.0.2.10:18080/ -title -status-code -content-length -web-server -ip -tech-detect -hash sha256 -tls-grab -rl 50 -json -o '<workspace>/scans/0003/raw.jsonl' -silent -no-color -duc`

### D-0002 · http://192.0.2.10:18080/admin


- **Durum kodu:** 301 → http://192.0.2.10:18080/admin/
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/0)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

### D-0003 · http://192.0.2.10:18080/assets


- **Durum kodu:** 301 → http://192.0.2.10:18080/assets/
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/3)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

### D-0004 · http://192.0.2.10:18080/backup


- **Durum kodu:** 301 → http://192.0.2.10:18080/backup/
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/1)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

### D-0005 · http://192.0.2.10:18080/index.html


- **Durum kodu:** 200
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/5)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

### D-0006 · http://192.0.2.10:18080/robots.txt


- **Durum kodu:** 200
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/4)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

### D-0007 · http://192.0.2.10:18080/uploads


- **Durum kodu:** 301 → http://192.0.2.10:18080/uploads/
- **Kaynak:** ffuf (tarama 0004, parser ffuf\_json@1)
- **Kanıt:** `scans/0004/raw.json` (/results/2)
- **Komut:** `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***`

## 6. Ek: Çalıştırılan komutlar

| # | Zaman | Araç | Komut | Durum |
|---|---|---|---|---|
| 0001 | <ts> | nmap 7.95 | `nmap -sV --top-ports 1000 --max-rate 300 -oX '<workspace>/scans/0001/raw.xml' --stats-every 10s -- 192.0.2.10` | COMPLETED / parse OK |
| 0002 | <ts> | whatweb 0.5.5 | `whatweb -a 1 '--log-json=<workspace>/scans/0002/raw.json' --color=never --no-errors --follow-redirect=never -- http://192.0.2.10:18080/` | COMPLETED / parse OK |
| 0003 | <ts> | httpx 1.6.9 | `httpx -u http://192.0.2.10:18080/ -title -status-code -content-length -web-server -ip -tech-detect -hash sha256 -tls-grab -rl 50 -json -o '<workspace>/scans/0003/raw.jsonl' -silent -no-color -duc` | COMPLETED / parse OK |
| 0004 | <ts> | ffuf 2.1.0 | `ffuf -u http://192.0.2.10:18080/FUZZ -w <tmp>/words.txt -t 40 -rate 50 -mc 200,204,301,302,307,401,403,429 -H 'Authorization: ***REDACTED***` | COMPLETED / parse OK |
| 0005 | <ts> | nmap 7.95 | `nmap -sV --top-ports 1000 --max-rate 300 -oX '<workspace>/scans/0005/raw.xml' --stats-every 10s -- 192.0.2.10` | COMPLETED / parse OK |

*Bu rapordaki her bilgi, workspace içindeki ham çıktı dosyalarına geri izlenebilir.
Hassas başlıklar ve kimlik bilgileri maskelenmiştir.*
