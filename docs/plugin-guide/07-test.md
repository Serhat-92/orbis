# 07 — Test

English: [07-tests](../en/plugin-guide/07-tests.md)

```bash
orbis plugin test .                 # 15 kural; başarısızlıkta çıkış kodu 1
orbis plugin test . --verified      # uyarılar da başarısızlık (verified kriterleri)
orbis plugin test . --update-golden # golden'ları parser çıktısıyla yeniden yaz
orbis --json plugin test .          # makine okunur
python -m pytest -q                 # pyproject: -p orbis.sdk.pytest_plugin --orbis-verified
```

Kuralların listesi: [plugins.md](../plugins.md#sözleşme-testleri). Testler aracı çalıştırmaz,
ağa çıkmaz; plugin kodunu ise içe aktarır.

## Fixture ve golden

```text
tests/fixtures/<araç sürümü>/<ad>.jsonl       ham çıktı
tests/fixtures/<araç sürümü>/<ad>.meta.yaml   tool_version, argv, source, variant
tests/golden/<parser@sürüm>/<araç sürümü>/<ad>.json
```

- Her fixture'ın bir `meta.yaml`'ı ve `tool_version`'ı olmalı (SDK013).
- `verified` için **en az iki araç sürümünden** fixture gerekir (spec 18.4); aracın çıktı
  biçimi sürümler arasında kayar, parser her ikisini de okumalı.
- Bozuk/yarım çıktı için de bir fixture ekleyin (yarıda kesilmiş satır): `PARTIAL` davranışı
  golden'da sabitlenir.
- Golden'ı elle yazmayın: `--update-golden` üretir, siz **farkı inceleyip** commit edersiniz.

## Gerçek çıktı yakalamak

Şablondaki fixture'lar örnektir; kendi aracınızın gerçek çıktısıyla değiştirin. Çıktıyı
**yalnızca lab ortamına** karşı yakalayın (orbis deposunda `lab/docker-compose.yml`), ardından
temizleyin: gerçek IP ve alan adlarını belgeleme aralıklarıyla değiştirin (`192.0.2.0/24`,
`example.com`), mutlak yolları ve kimlik bilgilerini çıkarın; `meta.yaml`'ın `source` alanına
ne yaptığınızı yazın.
