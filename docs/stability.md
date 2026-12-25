# Kararlılık taahhüdü

English: [Stability promise](en/stability.md)

Bu belge, orbis'in **v1.0.0'dan itibaren** v1.x boyunca neyi kırmayacağını ve bunun nasıl
denetlendiğini söyler. v1.0.0'dan önceki sürümlerde (0.x ve sürüm adayları) bu yüzeyler değişebiliyordu.
Değişiklikler CHANGELOG'da (PR'da `changelog.d/` parçasında) **KIRICI** olarak işaretlenir ve bu belgedeki bekçiler tarafından
yakalanır.

Kaynak: [Faz 7 planı](plans/faz-7.md) (dal 1, `faz-7/stability-contract`), kararlar 2026-12-16.

## Taahhüt verilenler (v1.x boyunca)

| Yüzey | Taahhüt | Koruyan test |
|---|---|---|
| **`plugin_api` "1" ve `orbis.sdk`** | `orbis.sdk.__all__` içindeki adlar, imzaları, enum üyeleri ve sabitleri v1.x boyunca kaldırılmaz, anlamı değişmez; yalnızca **ekleme**. Kaldırma `plugin_api` "2" demektir; öncesinde en az bir küçük sürüm boyunca kullanımdan kalkma uyarısı verilir. | `tests/compat/test_sdk_surface.py` (altın kopya: `tests/compat/snapshots/sdk-surface.json`); SDK001–SDK015 sözleşme testleri |
| **Plugin manifest şeması** | `plugin-manifest-v1.json`'a yalnızca isteğe bağlı alan eklenir. | `tests/compat/test_schema_snapshots.py` |
| **Workspace şeması** | v0.6+ ile oluşturulmuş bir workspace v1.x'te açılır ve otomatik göç edilir; göçten önce yedek alınır. Geri göç (downgrade) desteklenmez. | `tests/compat/test_workspaces.py` (`tests/compat/workspaces/`: her sürümden dondurulmuş küçük workspace) |
| **CLI çıkış kodları** | 0–6'nın anlamı değişmez; yeni kod yalnızca eklenir. | `tests/compat/test_codes.py`, `tests/unit/test_exit_codes.py` |
| **Hata kodları** | `E####` kodlarının anlamı değişmez, kod kaldırılmaz; yeni kod eklenir. | `tests/compat/test_codes.py` (bilgi tabanındaki kod listesi) |
| **CLI `--json` çıktıları** | Aşağıdaki 8 komutun çıktısı yayımlanmış şemaya uyar; alan yalnızca eklenir. | `tests/unit/test_cli_json_schemas.py` (çıktı ↔ şema), `tests/compat/test_schema_snapshots.py` (şema ↔ anlık görüntü) |
| **JSON rapor şeması** | `report-v1.json`'a yalnızca isteğe bağlı alan eklenir; kırıcı değişiklik `report-v2` demektir. | `tests/unit/test_report_formats.py` (rapor ↔ şema), `tests/compat/test_schema_snapshots.py` |

### `--json` taahhüdündeki komutlar

| Komut | Şema |
|---|---|
| `orbis --json scan services\|web\|run …` | [cli-scan.json](schemas/cli-scan.json) — önizleme (`--dry-run` ya da kapsam reddi) veya sonuç (`--yes`) |
| `orbis --json history` | [cli-history.json](schemas/cli-history.json) — `risk` her zaman şemadaki dört değerden biridir; komutu kurulamadan reddedilen taramada profilin riski, eski sürümlerin boş bıraktığı kayıtta saklanan araç ve profilden hesaplanan değer, araç artık kurulu değilse "bilinmiyor" anlamında `intrusive` |
| `orbis --json assets list [--type host\|service\|endpoint\|technology]` | [cli-assets-list.json](schemas/cli-assets-list.json) |
| `orbis --json findings list` | [cli-findings-list.json](schemas/cli-findings-list.json) |
| `orbis --json scope check <hedef>` | [cli-scope-check.json](schemas/cli-scope-check.json) |
| `orbis --json plugin list` | [cli-plugin-list.json](schemas/cli-plugin-list.json) |
| `orbis --json workflow status [çalışma]` | [cli-workflow-status.json](schemas/cli-workflow-status.json) — liste ya da tekil; `workflow run`, `approve`, `resume` da tekil biçimi verir |
| `orbis --json assets suggestions [--state …]` | [cli-assets-suggestions.json](schemas/cli-assets-suggestions.json) — liste; `accept`, `reject` tekil öneriyi verir |

Diğer komutların `--json` çıktısı var ama taahhüt dışındadır (ileride eklenebilir).

### `--json` kuralları (8 komutun hepsi)

- **Tek belge, stdout'ta.** Hata durumunda stdout boştur; hata insan okunur biçimde stderr'e
  yazılır ve anlam çıkış kodundadır (`E####` kodu iletide). `--json`'da stdout'a bir hata
  nesnesi v1.0'da yok; gerekirse v1.x'te ekleme olarak gelir (karar 2026-12-16).
- **Zaman damgaları** ISO 8601 / RFC 3339, her zaman açık UTC: `2026-12-16T11:57:49.707413Z`.
  Mikrosaniye kısmı sıfırsa yazılmaz (`…T05:46:41Z`).
- **Yokluk `null`'dır.** Boş metin (`""`) "yok" anlamında kullanılmaz. Listeler hiçbir zaman
  `null` değildir; boşsa `[]`.
- **Sıra belirlenimcidir.** Her listenin sıralama anahtarı şemanın `description` alanında yazılı;
  eşitlikte ikincil anahtarlar kullanılır. Aynı veriyle aynı komut aynı sırayı verir. Host'lar IP
  metnine göre sıralanır (`192.0.2.10`, `192.0.2.9`'dan önce gelir); sayısal sıra değil
  (karar 2026-12-16).
- **Enum değerleri olduğu gibi kalır.** Durum değerlerinin yazımı kavrama göre değişir ve
  dondurulmuştur: tarama, ayrıştırma, workflow çalışması ve görev durumları BÜYÜK
  (`COMPLETED`, `PAUSED`); risk, test türü, bulgu, kapsam ve plugin değerleri küçük
  (`active-light`, `open`, `in_scope`, `loaded`). Yeni değer eklenebilir; okuyan betikler
  bilinmeyen değere hazırlıklı olmalı.
- **Kimlik alanları:** bir öğenin kendi kimliği `history`, `findings list` ve `plugin list`'te
  `id`; `scan` çıktısında `scan`, workflow çıktısında `run` adını taşır. Başka bir kayda gönderme
  yapan alanlar o kaydın adını taşır (ör. görevdeki `scan`). Bu adlar olduğu gibi dondurulmuştur
  (karar 2026-12-16).

## Taahhüt verilmeyenler

- İnsan okunur CLI çıktısı, TUI düzeni ve kısayollar.
- HTML/Markdown rapor görünümü, bilgi tabanı (KB) metinleri.
- `orbis.sdk` dışındaki tüm Python modülleri (`orbis.core`, `orbis.storage` …).
- Workspace dizin düzeninin iç ayrıntıları (yalnızca açılma ve göç garantisi var).
- Taahhüt tablosundakiler dışındaki komutların `--json` çıktıları.

## Bilgi tabanı: "desteklenen parametreler"

KB, bir aracın **tüm** parametrelerini değil, **desteklenen** parametrelerini kapsar (Faz 7 kararı 5).
Çekirdek araçlar (nmap, httpx, dnsx, ffuf, gobuster, whatweb) için desteklenen parametreler:

- **profillerde kullanılanlar** ve orbis'in komuta kendisi eklediği bayraklar (çıktı dosyası,
  hedef, sessiz kip …): önizlemede görünürler;
- **ham argümanda yasak bayraklar**, "neden yasak" açıklamasıyla (`forbidden_reason`);
- **ham argüman olarak izin verilen yaygın seçenekler**: araç başına seçilmiş bir liste. Ölçüt:
  aracın kendi yardımında var, yasak değil, dosya okumuyor ya da yazmıyor, keşif işine uygun.
  KB'de girdisi olan ama yukarıdakilerden olmayan her bayrak bu listededir.

**Kapsam ölçütü** (`scripts/kb_coverage.py`, `tests/unit/test_kb_lint.py`): yukarıdaki her bayrak
için bir girdi; her girdide Türkçe ve İngilizce metin (Türkçe alan hangileriyse İngilizcesi de);
yasak bayraklarda neden; her girdide doğrulama işareti (`verified`: aracın yardımı, kılavuz sayfası
ya da resmi belgesi ve aracın sürümü; doğrulanamayan girdi `verified: false`). Ayrıntı:
[knowledge-base.md](knowledge-base.md).

Topluluk plugin'leri (nuclei, subfinder) KB'lerini kendileri taşır; bu ölçüt onlara uygulanmaz.
KB metinleri taahhüt dışıdır; bir parametre girdisinin varlığı değil, metni değişebilir.

## Kırıcı değişiklik süreci

1. Anlık görüntüler `tests/compat/snapshots/` altındadır. Bir yüzeyi kaldıran ya da değiştiren
   değişiklik `tests/compat` testlerini kırar. Yalnızca ekleme yapan değişiklik geçer, ama
   anlık görüntünün güncellenmesi gerekir:
   `ORBIS_UPDATE_SNAPSHOTS=1 pytest tests/compat`.
2. `tests/compat/snapshots/` altını değiştiren bir PR, metninde **KIRICI** geçen bir
   `changelog.d/` parçası eklemelidir ([changelog.d/README.md](../changelog.d/README.md)).
   Yalnızca ekleme ise parça bunu söyler (ör. "KIRICI değil — yalnızca ekleme: …"). CI'da
   zorunlu `test` işinin "CHANGELOG bekçisi" adımı (`scripts/check_breaking.py`) bunu denetler.
3. v1.x içinde gerçekten kırıcı bir değişiklik yapılamaz. Gerekirse yeni bir sürüm (`plugin_api`
   "2", `report-v2`, yeni bir şema dosyası) eskisinin yanında yayımlanır.
