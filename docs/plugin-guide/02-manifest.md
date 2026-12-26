# 02 — Manifest

English: [02-manifest](../en/plugin-guide/02-manifest.md)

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
| `consumes`, `produces`, `capabilities` | Ne tükettiği, ne ürettiği, ne yaptığı (aşağıda, bilinen değerler) |

## Bilinen değerler: `consumes`, `produces`, `capabilities`, `coverage.check`

Şema bu alanları serbest metin listesi olarak tanımlar (enum yok); aşağıdaki değerler v1.0'da
çekirdeğin ve topluluk adaptörlerinin kullandıklarıdır. Yeni bir değer geçerlidir, ama çekirdek
yalnızca burada anlamı yazılı olanları tanır.

| Alan | Bilinen değerler | Çekirdek ne yapar |
|---|---|---|
| `consumes` | `network_target` (IP, CIDR, ad), `web_service` (URL), `hostname` | Workflow statik kontrolü: adımın girdisi önceki adımın ürettiğiyle beslenebilir mi? `network_target` ← `host`, `hostname`; `web_service` ← `service`, `endpoint`, `url`; `hostname` ← `hostname`. Bilinmeyen bir değer yalnızca aynı adla beslenir. |
| `produces` | `host`, `service`, `endpoint`, `technology`, `hostname`, `finding`, `os_guess` | `builtin/select` `entity` verilmezse sırayla ilk üretileni seçer: `service`, `endpoint`, `technology`, `hostname`, `host`. `finding` ve `os_guess` bilgi amaçlıdır (seçilemez). |
| `capabilities` | `host_discovery`, `port_discovery`, `service_detection`, `http_probe`, `technology_detection`, `content_discovery`, `dns_resolution`, `wildcard_detection`, `vulnerability_scanning`, `subdomain_enumeration` | Yalnızca beyan: v1.0 çekirdeği bu alanı okumaz, hiçbir karar ona dayanmaz. |
| `coverage[].check` | `tcp_ports`, `udp_ports`, `sctp_ports`, `service_version`, `web_paths`, `web_tech`, `http_probe`, `dns_resolve`, `nuclei_templates`, `subdomains_passive` | Port check'lerinde (`tcp_ports`, `udp_ports`, `sctp_ports`, `service_version`) alan bir port listesidir (`ports:22,80`); `web_paths`'te iki çalışma ancak alan birebir aynıysa karşılaştırılır. Diğerleri bir hedef için "kontrol edildi" iddiasıdır ([05](05-coverage.md)). |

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

## Sağlık denetimi ağ bağlantısı kurmamalı (kural)

`orbis doctor` ve her taramadan sonra gösterilen öneriler, aracın sürümünü öğrenmek için sağlık
denetimi yapar. **Sağlık denetimi hiçbir koşulda ağ bağlantısı kurmamalıdır**; buna hedefe değil,
herhangi bir dış adrese bağlantı **denemesi** de dahildir.

Bazı araçlar sürüm sorgusunda bile dışarıya bağlanmaya çalışır. Örnek: ProjectDiscovery'nin Go
araçları (dnsx, httpx, nuclei, subfinder) başlangıçta, bayraklar okunmadan önce
`[2001:4860:4860::8888]:53`'e UDP connect yapar. Bu `-version`, `-h` ve `-duc` ile de olur.
Böyle bir araç için:

```yaml
tool:
  executable: mytool
  version_command: ["-version", "-duc"]
  version_regex: "Current Version: v?([0-9.]+)"
  go_module: github.com/example/mytool   # sürüm ikilinin Go yapı bilgisinden okunur
```

- **`go_module` verilirse** orbis sürümü Go ikilisinin gömülü yapı bilgisinden okur ve aracı
  **hiçbir durumda çalıştırmaz**. Bu bilgi `go install` ile kurulan dosyalarda vardır. Dağıtım
  paketlerinin `exec /mutlak/yol "$@"` biçimindeki basit sarmalayıcısı bir düzey izlenir.
  - Dosya Go ikilisi değilse ya da başka bir modülse: "beklenen araç değil" (hata).
  - Doğru modül ama sürümsüzse (`(devel)`): "sürüm bilinmiyor" (uyarı).
  - İkiliyi çalıştırmaya geri dönülmez.
- **Go aracı olmayan** ama sürüm sorgusunda ağa çıkan bir araç için
  `version_probe_offline: true`. Sürüm komutu yalnızca boş bir ağ ad alanında (`unshare -rn`)
  çalışır; o da yoksa çalıştırılmaz ("sürüm bilinmiyor").

Aracınızın sürüm sorgusunun ağa çıkıp çıkmadığını görmek için:
`strace -f -e trace=socket,connect <araç> -version`. orbis'in kendi testleri, kayıtlı tüm
adaptörlerin sağlık denetimini ağsız bir ad alanında sıfırdan çalıştırır ve hiçbir bağlantı
denemesi olmadığını doğrular (`tests/integration/test_health_offline.py`).
