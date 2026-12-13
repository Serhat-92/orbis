# orbis-mytool

[orbis](https://github.com/Serhat-92/orbis) için `mytool` adaptörü.

> Bu depo orbis plugin şablonundan üretildi. Adım adım rehber:
> [docs/plugin-guide](https://github.com/Serhat-92/orbis/tree/main/docs/plugin-guide).

```bash
python rename.py acmescan          # adları değiştir (mytool → acmescan)
pip install -e ".[dev]"
orbis plugin test . --verified     # sözleşme testleri
pytest -q
```

Kurulum (kullanıcı): `pip install orbis-mytool`, ardından `orbis plugin install orbis-mytool`.
orbis üçüncü taraf plugin'leri onay olmadan yüklemez; bu plugin platformla aynı yetkide
çalışan koddur.
