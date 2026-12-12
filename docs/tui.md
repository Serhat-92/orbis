# TUI (terminal arayüzü)

```bash
orbis tui                 # aktif workspace
orbis -w lab-01 tui       # belirli bir workspace
ORBIS_LANG=en orbis tui   # İngilizce (bkz. cli.md)
```

Durum: **iskelet** (`faz-5/tui-core`). Dashboard özet sayıları ve canlı olay günlüğünü gösterir;
Assets, Scans, Workflows, Findings ve Reports ekranlarının içerikleri sonraki dallarda gelir
([plan](plans/faz-5.md)).

![Dashboard](images/tui-dashboard.png)

## Kısayollar

Uygulama tamamen klavye ile kullanılır; `?` tüm kısayolları listeler (spec 12.7).

| Tuş | İşlem |
|---|---|
| `d` `a` `s` `w` `f` `r` | Dashboard, Assets, Scans, Workflows, Findings, Reports |
| `?` | Yardım (tüm kısayollar); `Esc` veya `?` ile kapanır |
| `t` | Açık/koyu tema |
| `ctrl+r` | Yenile |
| `q` | Çık |

![Yardım ekranı](images/tui-help.png)

`NO_COLOR` tanımlıysa arayüz tek renkli çizilir. Renk hiçbir zaman tek başına bilgi taşımaz
(⚠, durum adları ve metin).

## Mimari

- TUI, CLI'yı alt süreç olarak çağırmaz; aynı Application Core servislerini doğrudan kullanır
  (`orbis/tui/bridge.py`). Depolama, yürütme, adaptör ve parser katmanlarını, SQLAlchemy'yi veya
  `subprocess`'i içe aktaramaz (mimari test: `tests/unit/test_tui.py`).
- Event Bus'taki her olay bir Textual mesajına çevrilir; olay başka bir iş parçacığından gelse
  bile güvenlidir. Senkron servis okumaları iş parçacığı worker'larında çalışır, arayüz donmaz.
- Olay sözleşmesi (yayınlayan ve veri alanları): `orbis/core/events.py`. Faz 5'te eklenenler:
  `scan.progress`, `observation.created`, `asset.created`/`asset.updated`,
  `scope.candidate_found`, `workflow.task_state_changed`, `workflow.run_state_changed`,
  `approval.requested`.
- **T9:** hedef kaynaklı her metin düz metin olarak gösterilir: markup yorumlanmaz, terminal
  kaçış dizileri ve kontrol karakterleri atılır (`orbis/tui/text.py`).
