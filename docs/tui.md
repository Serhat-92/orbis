# TUI (terminal arayüzü)

```bash
orbis tui                 # aktif workspace
orbis -w lab-01 tui       # belirli bir workspace
ORBIS_LANG=en orbis tui   # İngilizce (bkz. cli.md)
```

Durum: **ekranlar ve eylemler** (`faz-5/tui-screens`, `faz-5/tui-actions`). Uçtan uca keşif
akışı terminalde komut yazmadan, yalnızca klavyeyle yürür: workspace oluştur → kapsam ekle →
tarama önizle ve onayla → öneriyi çalıştır → bulguyu işaretle → rapor üret.

![Dashboard](images/tui-dashboard.png)

## Ekranlar

| Tuş | Ekran | İçerik |
|---|---|---|
| `d` | Dashboard | Özet sayılar, son taramalar, çalışan işler, öneriler, canlı olay günlüğü |
| `a` | Assets | Ağaç host → servis → endpoint; ayrıntı paneli, kaynaklar ve **zaman çizelgesi** |
| `s` | Scans | Geçmiş; ayrıntıda maskeli komut, ham çıktı dizini, kanıt dosyaları ve SHA-256 |
| `w` | Workflows | Şablonlar, çalışmalar, seçilen çalışmanın görevleri |
| `f` | Findings | Liste; ayrıntıda kanıt zinciri ve durum geçmişi |
| `r` | Reports | Üretilmiş raporlar (`orbis report generate`) |
| `p` | Scope | Kurallar, kapsam adayları, `scope check` (karar audit log'a yazılır, hiçbir şey çalışmaz) |
| `g` | Settings | Workspace'ler (Enter: bu oturumda aç; aktif workspace ayarı değişmez), yapılandırma (salt okunur), dil, tema, araç sağlığı |

Assets işaretleri (renk yanında sembol/metin): `●` kapsam içi, `?` kapsam adayı, `⇄` çelişkili
gözlem, `⚠ n` açık bulgu; son çalışmaya göre `NEW`, `CHANGED`, `REMOVED`, `UNVERIFIED`.
Ağacın sonunda "Olası aynı varlıklar (öneri)" altında `≈` ile korelasyon Seviye 3 önerileri
listelenir. Seçilen önerinin işaretleri ayrıntı panelinde görünür. Karar CLI'dadır
(`orbis assets suggestions accept|reject`); TUI birleştirme yapmaz ([correlation-l3.md](correlation-l3.md)).

![Assets](images/tui-assets.png)

![Scans](images/tui-scans.png)

## Eylemler

Karar mantığı CLI ile aynı servislerdedir (`app.actions` → `ScanService`, `WorkflowExecutor`
…); TUI yalnızca gösterir ve kararı iletir. `n` bulunduğunuz ekranda yeni kayıt, `Enter` seçili
satır üzerinde eylem; formlarda `Tab` sonraki alan, `ctrl+s` gönder, `Esc` vazgeç.

| Ekran | Tuş | Eylem |
|---|---|---|
| Scans | `n` | Yeni tarama: form → **önizleme** (komut maskeli, parametre açıklamaları, kapsam kararı, risk, uyarılar) → `y` çalıştır / `n` reddet |
| Dashboard | `Enter` | Seçili öneriyi önizle ve onayla |
| (tarama sürerken) | `c` | İptal: araç süreç grubuyla sonlandırılır (CLI'daki Ctrl+C ile aynı yol) |
| Workflows | `n` | Şablon ve girdiler → girdi kapsam kontrolü → çalıştırma; onay gereken her görevde `y` evet, `t` bu adımın tümü, `n` hayır, `s` sonra |
| Workflows | `Enter` | Duraklamış çalışma: `r` sürdür, `d` bekleyenleri reddet, `x` iptal |
| Scope | `n` / `Enter` | Yeni kural (geniş CIDR onay ister) / aday: `a` kapsama al, `x` hariç tut |
| Assets | `Enter` | `⇄` çelişkili serviste gözlenmiş değerlerden birini seç (gözlemler silinmez) |
| Findings | `Enter` | Durum ve gerekçe (false_positive/accepted_risk için zorunlu) |
| Reports | `n` | HTML, Markdown veya JSON rapor |
| Settings | `n` / `Enter` | Yeni workspace (yetkili kullanım beyanı her seferinde işaretlenir) / bu oturumda aç |

Güvenlik kuralları TUI'de de aynıdır:

- **MÜDAHALECİ** işlemler yalnızca onay metni (`evet, müdahaleci`) yazılarak onaylanır;
  workflow'da "tümü" bunları kapsamaz.
- **sudo** TUI'den istenmez: ayrıcalık yükseltme açık terminal onayı ister (T11). Root
  gerektiren önizleme reddedilir ve CLI komutu gösterilir.
- Kapsam dışı hedefin önizlemesi onaylanamaz; her onay ve ret audit log'a yazılır.

![Önizleme](images/tui-preview.png)

![Canlı çıktı](images/tui-run.png)

## Kısayollar

Uygulama tamamen klavye ile kullanılır; `?` tüm kısayolları listeler (spec 12.7).

| Tuş | İşlem |
|---|---|
| `d` `a` `s` `w` `f` `r` `p` `g` | Dashboard, Assets, Scans, Workflows, Findings, Reports, Scope, Settings |
| `n` | Yeni (tarama, workflow, kural, rapor, workspace) |
| `↑` `↓` `Enter` | Tablo ve ağaçta gezinme; seçilen satırın ayrıntısı |
| `?` | Yardım (tüm kısayollar); `Esc` veya `?` ile kapanır |
| `t` | Açık/koyu tema |
| `ctrl+r` | Yenile |
| `q` | Çık |

![Yardım ekranı](images/tui-help.png)

`NO_COLOR` tanımlıysa arayüz tek renkli çizilir. Renk hiçbir zaman tek başına bilgi taşımaz
(⚠, durum adları ve metin).

## Mimari

- TUI, CLI'yı alt süreç olarak çağırmaz; aynı Application Core servislerini doğrudan kullanır
  (`orbis/tui/bridge.py`). Ekranların verisi `app.views` okuma modellerinden gelir
  (`orbis/core/services/views.py`): düz, değişmez veri sınıfları; çoğu ortak rapor modelinden,
  yani zaten temizlenmiş ve maskelenmiş. Depolama, yürütme, adaptör ve parser katmanlarını, SQLAlchemy'yi veya
  `subprocess`'i içe aktaramaz (mimari test: `tests/unit/test_tui.py`).
- Event Bus'taki her olay bir Textual mesajına çevrilir; olay başka bir iş parçacığından gelse
  bile güvenlidir. Senkron servis okumaları iş parçacığı worker'larında çalışır, arayüz donmaz.
- Olay sözleşmesi (yayınlayan ve veri alanları): `orbis/core/events.py`. Faz 5'te eklenenler:
  `scan.progress`, `observation.created`, `asset.created`/`asset.updated`,
  `scope.candidate_found`, `workflow.task_state_changed`, `workflow.run_state_changed`,
  `approval.requested`.
- **T9:** hedef kaynaklı her metin düz metin olarak gösterilir: markup yorumlanmaz, terminal
  kaçış dizileri ve kontrol karakterleri atılır (`orbis/tui/text.py`).
