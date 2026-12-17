# Performans: büyük workspace'ler

Faz 7 dal 6. Hedefler 1 milyon gözlemli bir workspace için yazılmış ve ölçülmüştür. Ölçüm
**kapı değildir**: CI'daki **Performance trend** iş akışı (haftalık ve elle) eğilimi artefakt
olarak saklar, hiçbir PR'ı engellemez.

## Nasıl ölçülür

```bash
python scripts/bench/generate.py --size L --seed 7 --out /tmp/orbis-bench/L   # ~1,1 milyon gözlem
python scripts/bench/run.py --data /tmp/orbis-bench/L --work /tmp/orbis-bench/L-ws --out L.json
```

- **Veri:** tohumlu ve belirlenimci (aynı tohum ve boyut aynı baytlar). Adresler RFC 2544
  kıyaslama ağı (198.18.0.0/15), adlar `bench.example` altında. **Ağ yok**; dosyalar yalnızca içe
  aktarılır. Büyük veri depoda tutulmaz.
- **Boyutlar:**

  | Boyut | Host | Uç nokta | Tur | Gözlem |
  |---|---|---|---|---|
  | S | 1 000 | 10 000 | 2 | 53 bin |
  | M | 5 000 | 51 000 | 2 | 267 bin |
  | L | 10 000 | 106 000 | 4 | 1,06 milyon |

  Turlar arası bilinçli farklar var: sürüm değişikliği, kaybolan ve yeni uç nokta.
- **Yöntem:** her işlem ayrı bir süreçte, gerçek CLI komutuyla çalıştırılır. Süre duvar
  saatidir; bellek o sürecin zirve RSS'idir (`wait4`).
  - TUI ilk açılış: süreç başından pano içeriğinin görünmesine kadar.
  - TUI ekranları: sekmeye basıştan içerik yüklenene kadar.
- **Referans makine:** Intel Core i7-13650HX (20 iş parçacığı), 16 GB RAM, Python 3.14, yerel
  SSD. CI koşucusu paylaşımlıdır; mutlak değerleri buradakilerle değil, aynı işin zaman içindeki
  değişimiyle karşılaştırın.

## Hedefler (L, 1,06 milyon gözlem, 1,4 GB veritabanı)

| İşlem | Hedef | Ölçüm | |
|---|---|---|---|
| `orbis --json findings list` (40 bin bulgu) | < 2 s | 1,1 s, 270 MB | ✔ |
| `orbis --json assets list` (host / uç nokta) | < 2 s | 1,3 s / 1,2 s | ✔ |
| Büyük workspace'e küçük tarama (200 host) | < 10 s | 1,9 s, 290 MB | ✔ |
| JSON rapor | < 60 s, < 1 GB | 24 s, 756 MB | ✔ |
| HTML rapor | < 60 s, < 1 GB | 31 s, 586 MB | ✔ |
| TUI ilk açılış (pano) | < 3 s | 1,2 s | ✔ |
| TUI ekranları: bulgular / taramalar | < 5 s | 0,5 s / 0,5 s | ✔ |
| TUI ekranı: varlıklar | < 5 s | 2,5 s (fark önbellekte) · 5,0 s (soğuk) | ✔ / sınırda |
| `orbis diff` (iki tarama) | < 10 s | 2,5 s | ✔ |
| `orbis assets suggestions` | < 10 s | 1,0 s | ✔ |
| `orbis workspace rebuild` (tam yeniden hesap) | < 10 dk | 3,5 dk, 1,5 GB | ✔ |

## Önce / sonra

**S (53 bin gözlem).** Aynı yöntem ve makine: dal öncesi kod (`main`, #65) ile bu dal.

| İşlem | Önce | Sonra |
|---|---|---|
| httpx içe aktarma (10 bin kayıt) | 46,7 s | 9,5 s |
| Büyük workspace'e küçük tarama | 21,9 s | 1,2 s |
| JSON rapor | 7,0 s, 452 MB | 2,4 s, 215 MB |
| TUI ilk açılış | 9,2 s | 0,9 s |
| `assets suggestions` | 1,2 s | 0,6 s |
| `workspace rebuild` | yok | 9,6 s |

**Dal öncesi kod, 170 bin gözlem** (keşif ölçümü, aynı makine, süreç içi):

| İşlem | Süre ve bellek |
|---|---|
| 200 host'luk küçük tarama | 93 s |
| Rapor | 32 s, 1,26 GB |
| TUI panosu | 31 s, 1,1 GB |

1 milyon gözlemde bu, küçük bir tarama için ~9 dk ve ~7 GB'lık bir rapor demekti.

**M (267 bin gözlem)**, dalın ara ve son hâli: rapor 14,7 s / 1234 MB → 10,4 s / 504 MB;
`rebuild` 127 s / 1,4 GB → 51 s / 682 MB; TUI bulgu ekranı 8,2 → 0,5 s.

## Ne değişti

- **Artımlı türetme.**
  - Taramadan sonra bulgular yalnızca yeni gözlemlerden, çelişkiler yalnızca o gözlemlerin
    dokunduğu servis ve teknolojiler için yeniden değerlendirilir; kapsam durumları her seferinde
    tümüyle.
  - Eşdeğerlik Hypothesis ile sınanır (`tests/property/test_incremental.py`): parça parça içe
    aktarma tek seferdeki ile aynıdır; artımlı türetme tam yeniden hesap ile aynıdır. Bilerek
    bozulmuş iki artımlı yol bu testle yakalandı.
  - Tam yeniden hesap: `orbis workspace rebuild`. Kullanıcı kararlarını (bulgu durumu,
    birleştirme, çözüm, öneri kararı) korur.
- **Akışlı rapor.**
  - Büyük bölümler öğe öğe kurulup yazılır; kaynaklar SQL'de özetlenir.
  - Çıktı bayt bayt aynıdır: golden testler ve `report-v1` şeması değişmedi; yeni test akışlı
    çıktıyı `build_model()` + `render()` ile üç biçimde karşılaştırır.
- **TUI.**
  - Ekranlar yalnızca kendi rapor bölümünü kurar.
  - Pano değişiklik satırını beklemez; son iki çalışmanın farkı bir kez hesaplanır ve küçük bir
    özet olarak önbelleklenir.
  - Varlık ağacı 200 host'luk, bulgu tablosu 500 bulguluk sayfalarla yüklenir.
- **CLI:** `findings list`, `assets list`, `history` için `--limit` / `--offset` (yalnızca
  ekleme; sayfa, tam listenin aynı dilimidir).
- **Dizinler (göç 0010, yalnızca yeni dizinler):** `observations(scan_id, replay_id)`,
  `entity_observations(observation_id)`, `coverage(scan_id)`, `evidence(scan_id)`. Seçim
  `EXPLAIN QUERY PLAN` ile; bu sorgular tam tablo taraması yapıyordu.

## Bilinen sınırlar

- **Tek tarama başına 100 bin gözlem** (ADR-013 `MAX_OBSERVATIONS`). Aşan gözlemler kesilir ve
  tarama `PARTIAL` olur. httpx kaydı başına 2 gözlem ürettiği için tek dosyada en çok ~50 bin
  httpx kaydı tam alınır. Büyük taramaları bölün (üreteç dosyaları bu sınırın altında böler).
- **Büyük bir dosyanın içe aktarımı belleği:** 45 bin kayıtlık bir httpx dosyası ~45 s ve
  ~0,9 GB. Süre workspace büyüdükçe artmaz (artımlı türetme); bellek dosya boyutuyla orantılıdır.
  Hedef konmadı.
- **Varlık ekranı (soğuk):** fark henüz hesaplanmamışsa ilk açılış L'de ~5 s. Pano bu farkı
  açılışta arka planda hesapladığı için normal kullanımda önbellektedir.
- **`assets suggestions` ön süzmesi:** yalnızca güçlü işaret niteliği görülmüş host'ları okur.
  `httpx_jsonl@2` her uç noktaya gövde özeti eklediğinden, `-hash` ile taranmış büyük
  workspace'lerde süzme daha az host eler; hesap yine de tüm uç noktaları değil yalnızca o
  host'ları okur.
- **SQLite (R8):** yazma tek yazıcıdır; iyileştirmeler okuma ve türetme tarafındadır.
