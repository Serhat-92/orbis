# 03 — Adaptör

English: [03-adapter](../en/plugin-guide/03-adapter.md)

```python
from orbis.sdk import BaseAdapter, ScanRequest, Target

from .parser import AcmescanJsonlParser


class AcmescanAdapter(BaseAdapter):
    id = "acmescan"
    parsers = (AcmescanJsonlParser(),)
    target_flag = None

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        return ["-silent"]
```

`BaseAdapter.build()` argv'yi şu sırayla kurar:

1. `tool.executable` (kullanıcı ayarı varsa o),
2. profil argümanları (`profiles.<ad>.args`) ya da `custom` için hiçbiri,
3. ham argümanlar (Advanced Mode; yasak bayraklar `InputError`),
4. `tool_args()` — araca özgü sabit bayraklar,
5. çıktı argümanı (`output.primary.argv_template`, `{workdir}` doldurulur),
6. hedefler: `target_flag = None` ise `--` ayracından sonra, değilse her hedef bayrağıyla
   (`-u http://…`).

Hedefler `build()`'e ulaşmadan doğrulanır ve normalleştirilir (`targets()`): `-` ile başlayan,
kabuk meta karakteri içeren veya `target_kinds` dışındaki değerler `InputError` olur.

## `build()` kuralları

- **Saf olmalı**: aynı istek → aynı argv. Süreç başlatmaz, ağa çıkmaz, dosya yazmaz (SDK005).
  Araç sürümünü sormak, DNS çözmek, wordlist'i okumak `build()`'de yapılmaz.
- **Shell yok**: argv bir listedir; `sh -c`, `env` veya dize birleştirme yok (SDK006).
- Kullanıcıdan gelen bir değeri (`request.options`) argv'ye koyuyorsanız doğrulayın: `-` ile
  başlamasın, beklenen biçimde olsun; aksi hâlde `InputError` yükseltin.
- Farklı bir argv düzeni gerekirse `build()`'i geçersiz kılın; sözleşme testleri yine
  geçmelidir. `CommandSpec` alanları: `tool_id`, `argv`, `targets`, `test_type`, `outputs`,
  `timeout_s`, `risk`, `requires_root`, `ports`, `raw_args`.

## Kanca noktaları

| Yöntem | Varsayılan | Ne zaman geçersiz kılınır |
|---|---|---|
| `tool_args(request, targets)` | `[]` | Araca özgü sabit bayraklar |
| `target_args(targets)` | `["--", *hedefler]` | Araç `--` desteklemiyorsa `target_flag` yeterli değilse |
| `coverage_domain(spec)` | profil bayrakları | Daha kesin bir alan (ör. `ports:1-1000`) |
| `coverage(spec)` | her hedef × her `coverage` kuralı | Talep hedefe göre değişiyorsa |
