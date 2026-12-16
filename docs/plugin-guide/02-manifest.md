# 02 — Manifest

`src/<paket>/manifest.yaml`, adaptörün yanında durur ve plugin'in beyanıdır. orbis onu kod
çalıştırmadan doğrular (`orbis plugin validate .`); şema:
[plugin-manifest-v1.json](../schemas/plugin-manifest-v1.json).

| Alan | Açıklama |
|---|---|
| `id` | Adaptör kimliği; `[a-z][a-z0-9_]*`, çekirdek adaptörlerle çakışamaz (E2006) |
| `version` | Plugin sürümü (SemVer) |
| `plugin_api` | `"1"`; desteklenmeyen sürüm `E2005` ile reddedilir |
| `tool.executable` | Çalıştırılabilir **ad** (yol değil, `-` ile başlamaz); kullanıcı `tools.<id>.executable` ile değiştirebilir |
| `tool.version_command`, `version_regex`, `supported_versions` | `orbis doctor` sağlık kontrolü |
| `scope_test_type` | Kapsam kurallarındaki test türü (`passive`, `active-discovery`, `active-web` …) |
| `risk` | Varsayılan risk; profil bazında yükseltilebilir |
| `target_kinds` | `ip`, `cidr`, `hostname`, `url`; diğerleri `InvalidTargetError` |
| `profiles` | Ad → `args`, `risk`, `description`; kullanıcı `-p` ile seçer |
| `forbidden_raw_flags` | Ham argümanda (Advanced Mode) **verilemeyecek** bayraklar |
| `output.primary` | `argv_template` (`{workdir}/raw.jsonl`), `format`, `parser` (`ad@sürüm`) |
| `coverage` | Neyin kontrol edildiği ([05](05-coverage.md)) |
| `execution` | `default_timeout`, `max_timeout` (saniye) |
| `knowledge` | `tool_doc` ve `params_dir` ([06](06-kb.md)) |

## Yasak bayraklar

Kullanıcı ham argümanla aracın dosya okumasını, dosya yazmasını, kendi hedef listesini
okumasını, komut çalıştırmasını veya yapılandırma dosyası yüklemesini **sağlayamamalı**.
Aracın kılavuzundaki bu tür her seçeneği `forbidden_raw_flags`'e ekleyin; çıktı bayrağını
platform zaten ekler. `orbis plugin test` boş listeyi ve profilde yasak bayrağı reddeder
(SDK008). Bazı bayraklar her plugin için yasaktır (ör. `-iL`, `-oN`): manifest bunları
profillerde kabul etmez.

## Risk ve test türü

`risk` kullanıcının onay akışını belirler (`passive` < `active-light` < `active` <
`intrusive`). Aracın gerçekte ne yaptığını yazın: ek istek atan, form gönderen veya yük
deneyen profiller daha yüksek risktedir. `scope_test_type` kapsamın bu taramaya izin verip
vermediğini belirler; yanlış beyan kapsam denetimini anlamsızlaştırır.

Çekirdek bunu çalışma anında da denetler (ADR-013): `build()`'in ürettiği komutun riski profilin
ve `param_risk_overrides`'ın verdiğinden düşük olamaz. Test türü ya manifestteki olur ya da en
kısıtlayıcısı (`intrusive`); başka bir türe geçen komut çalıştırılmaz (`E2009`).

## İzin beyanı (`permissions`, isteğe bağlı)

```yaml
permissions:
  network: none            # ya da ["api.example.com:443"]
  read: []                 # okunacak yollar (bilgi)
  write: []
  env: [MYTOOL_TOKEN]      # plugin'in env_overrides ile verebileceği ek değişkenler
  subprocess: false
```

Bu bölüm v1.0'da **bildirimseldir**: `orbis plugin install` onaydan önce gösterir ama uygulamaz.
Uygulanması plugin host ve Linux sandbox ile gelir (ADR-010/011, v1.1).

Tek etkili kısım `env`: burada beyan edilen değişkenleri plugin `env_overrides` ile verebilir.
Aracın kendi adını taşıyan değişkenler (ör. `DISABLE_NUCLEI_…`) ve `LANG`, `LC_ALL`, `NO_COLOR`,
`TERM`, `COLUMNS` beyansız da serbesttir. Yol, yükleyici ve vekil değişkenleri (`PATH`, `LD_*`,
`PYTHON*`, `*_PROXY` …) beyan edilse de reddedilir.
