# TUI (terminal arayüzü)

```bash
orbis tui                 # aktif workspace
orbis -w lab-01 tui       # belirli bir workspace
ORBIS_LANG=en orbis tui   # İngilizce (bkz. cli.md)
```

Durum: **okuma ekranları** (`faz-5/tui-screens`). Ekranlar veriyi gösterir; onay, iptal ve
tarama başlatma gibi eylemler `faz-5/tui-actions` dalında gelir ([plan](plans/faz-5.md)).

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

![Assets](images/tui-assets.png)

![Scans](images/tui-scans.png)

## Kısayollar

Uygulama tamamen klavye ile kullanılır; `?` tüm kısayolları listeler (spec 12.7).

| Tuş | İşlem |
|---|---|
| `d` `a` `s` `w` `f` `r` `p` `g` | Dashboard, Assets, Scans, Workflows, Findings, Reports, Scope, Settings |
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
