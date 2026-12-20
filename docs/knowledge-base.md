# Bilgi tabanı (KB): girdi yazma

English: [Knowledge base](en/knowledge-base.md)

KB, orbis'in önizlemede, `orbis kb` komutlarında ve TUI'de gösterdiği parametre, araç ve hata
açıklamalarıdır (spec 5.7). Kod değil veridir: kod bilmeyen bir katkıcı da girdi ekleyebilir.

- Parametreler: `src/orbis/knowledge/data/tools/<araç>/params/<ad>.yaml`
- Araç: `src/orbis/knowledge/data/tools/<araç>/tool.yaml`
- Hata kodları: `src/orbis/knowledge/data/errors.yaml`

Hangi parametrelerin girdi alacağı ("desteklenen parametreler") ve kapsam ölçütü:
[stability.md](stability.md#bilgi-tabanı-desteklenen-parametreler).

## Parametre girdisi

```yaml
token: -sV
summary: Açık portlarda çalışan servisin adını ve sürümünü bulur.
details: Her açık porta ek sondalar gönderir.
takes_value: false
when_to_use: Port taramasından sonra, sürüme göre araştırma yapılacaksa.
performance: Taramayı belirgin şekilde yavaşlatır.
risk: active-light
requires_root: false
see_also: [--version-light, --version-intensity]
docs: https://nmap.org/book/man-version-detection.html
verified: {source: help, version: "7.993"}
en:
  summary: Finds the name and version of the service on each open port.
  details: Sends extra probes to every open port.
  when_to_use: After a port scan, when you will research by version.
  performance: Makes the scan much slower.
```

| Alan | Anlamı |
|---|---|
| `token` | Bayrağın yazımı (zorunlu). |
| `summary` | Tek cümle: ne yapar (zorunlu). |
| `details` | Gerekirse bir iki cümle daha. |
| `takes_value` | Bayrak bir değer alıyorsa `true` (önizleme değeri bayrakla birlikte gösterir). |
| `when_to_use` | Hangi durumda kullanılır. |
| `performance` | Hıza ya da hedefe yükü nasıl etkiler. |
| `risk` | `passive`, `active-light`, `active`, `intrusive` (spec 5.1). |
| `requires_root` | Ham soket ya da root gerekiyorsa `true`. |
| `see_also` | Aynı aracın ilgili bayrakları (KB'de girdisi olmalı). |
| `docs` | Aracın resmi belgesine https bağlantısı. |
| `aliases` | Aynı bayrağın diğer yazımları (ör. `-sc` ve `-status-code`). |
| `forbidden_reason` | Yalnızca ham argümanda yasak bayraklarda: neden yasak. |
| `since`, `until` | Bayrak yalnızca belli sürümlerde varsa: `since` dahil, `until` hariç. |
| `verified` | Bilginin neye karşı doğrulandığı (aşağıda). |
| `en` | Aynı metin alanlarının İngilizcesi. |

İngilizce bir alan yoksa Türkçesi gösterilir. Çekirdek araçlarda bu kabul edilmez: lint testi
her Türkçe metin alanının İngilizcesini ister.

## Doğruluk

- Her bilgi **kurulu aracın kendi yardımından** (`-h`/`--help`), **kılavuz sayfasından** (`man`)
  ya da **resmi belgesinden** doğrulanır. Bellekten yazılmaz.
- `verified: {source: help|man|docs, version: "<aracın sürümü>"}` neye karşı doğrulandığını söyler.
- Doğrulanamayan bilgi uydurulmaz. Girdi `verified: false` ile kalır; kapsam raporu bunları
  listeler. Çekirdek araçlarda hedef 0'dır.
- Yardım komutları yalnızca **ağsız ad alanında** çalıştırılır (`unshare -rn`); güncelleme
  denetimi ya da başka bir ağ isteği yapan yardım komutu çalıştırılmaz.

## Yazım

- Kısa ve sade cümleler. Bir cümle bir şey söyler.
- Kullanıcıya hitap etmeyin; ne yaptığını yazın ("Servis sürümünü bulur.").
- Gereksiz teknik terim kullanmayın; gerekiyorsa bir kez açıklayın.
- İngilizce metin aynı sadelikte olmalı; çeviri değil, aynı bilginin İngilizce yazımı.

## Denetim

```bash
python scripts/kb_coverage.py            # araç başına kapsam tablosu ve eksikler
pytest tests/unit/test_kb_lint.py        # şema, bağlantılar, kapsam (tamamlanan araçlar)
```
