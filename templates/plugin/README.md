# orbis-mytool

A `mytool` adapter for [orbis](https://github.com/Serhat-92/orbis).

> This repository was made from the orbis plugin template. Step-by-step guide:
> [plugin guide](https://github.com/Serhat-92/orbis/tree/main/docs/en/plugin-guide).

```bash
python rename.py acmescan          # change the names (mytool → acmescan)
pip install -e ".[dev]"
orbis plugin test . --verified     # contract tests
pytest -q
```

Install (users): `pip install orbis-mytool`, then `orbis plugin install orbis-mytool`. orbis
does not load third-party plugins without approval; this plugin is code that runs with the
same rights as the platform.

---

## Türkçe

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
