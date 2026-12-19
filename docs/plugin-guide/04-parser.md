# 04 — Parser

English: [04-parser](../en/plugin-guide/04-parser.md)

Parser aracın ham çıktı dosyasını **değişmez gözlemlere** çevirir. Ağ, süreç ve yazma yoktur;
aynı dosya her zaman aynı gözlemleri üretir (golden testleri bunun üzerine kuruludur).

```python
from orbis.sdk import BaseParser, ParseContext, ParseResult, endpoint_observation


class AcmescanJsonlParser(BaseParser):
    id = "acmescan_jsonl"
    version = 1

    def parse(self, raw, ctx: ParseContext) -> ParseResult:
        result = ParseResult()
        for line_no, rec in self.jsonl(raw, result):  # bozuk satır: uyarı + PARTIAL
            ...
        return result
```

## Kurallar

- **Durum**: tamamı okunduysa `OK` (varsayılan); bazı kayıtlar atlandıysa `PARTIAL` ve
  uyarı; dosya hiç okunamadıysa `FAILED`. Parser istisna fırlatmaz.
- **Konum (`locator`)**: her gözlem ham dosyadaki yerini taşır (`line:3`, `/0/plugins/nginx`);
  kanıt zinciri buna dayanır.
- **Yardımcılar**: `endpoint_observation`, `technology_observation` (adları normalleştirir),
  `as_int`, `clip` (uzun metni kırpar), `self.json()` (boyut sınırlı).
- **Adlar**: `hostname_observation(ad, ..., source=…)`. Pasif kaynaklardan gelen (IP'siz) ad
  envanterde ad olarak görünür; kapsam kurallarınca tanımlı değilse **aday**dır ve hiçbir
  taramanın girdisi olmaz (spec 10.5).
- **Bulgular**: araç bir bulguyu kendisi raporluyorsa (ör. şablon eşleşmesi)
  `finding_observation(tür, başlık, konum, ..., severity=…, signal=…, source_id=…, url=…)`.
  Önem derecesini **aracın** verdiği değerden alın, uydurmayın; `signal="direct"` yalnızca araç
  koşulu gerçekten doğruladıysa. Aynı tür + konum + kaynak tekrar raporlanınca yeni bulgu
  açılmaz. Geçersiz derece veya sinyal `ValueError` olur: kaydı atlayın, uyarı ekleyin.
- **Sürüm**: çıktı biçimi ya da ürettiğiniz gözlemler değişirse `version`'ı artırın ve
  manifestteki `output.primary.parser`'ı güncelleyin (`acmescan_jsonl@2`). Golden'lar sürüm
  dizininde tutulur.
- Parser `parsers` listesinde olmalı; manifestteki ref oradan çözülür (SDK012). Bir çekirdek
  parser'ı (ör. `whatweb_json@1`) yeniden kullanmak da mümkündür.
