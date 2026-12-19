# 01 — Başlangıç

English: [01-getting-started](../en/plugin-guide/01-getting-started.md)

Bu sayfadaki komut blokları CI'da **sırayla çalıştırılır** (`scripts/guide_walk.py`): temiz bir
sanal ortama yalnızca orbis wheel'i kurulur, orbis kaynak ağacı yoktur. Rehber bozulursa CI
kırılır. Örnek araç adı `acmescan`; kendi aracınızın adını kullanın.

## Ön koşullar

- Python 3.12+, `pip` ve orbis kurulu (`orbis --version`).
- orbis deposundaki şablon dizini: `templates/plugin/`. Aşağıda yolu `ORBIS_TEMPLATE`
  değişkeninde tutuluyor, ör. `export ORBIS_TEMPLATE=~/src/orbis/templates/plugin`.

## 1. Şablonu kopyala ve adlandır

<!-- guide-walk -->
```bash
cp -r "$ORBIS_TEMPLATE" orbis-acmescan
cd orbis-acmescan
python rename.py acmescan
```

`rename.py` paket (`orbis_acmescan`), dağıtım (`orbis-acmescan`), adaptör ve parser
kimliklerini (`acmescan`, `acmescan_jsonl@1`), sınıf adlarını ve dosya yollarını değiştirir.
Şablon bu hâliyle çalışır: hayali bir `acmescan` aracını JSONL çıktısıyla sarar.

## 2. Kur ve sözleşme testlerini çalıştır

<!-- guide-walk -->
```bash
python -m pip install -e ".[dev]"
orbis plugin test . --verified
python -m pytest -q
```

`orbis plugin test` aracı çalıştırmaz; 15 kuralı (SDK001–SDK015) denetler. `--verified`
uyarıları da başarısızlık sayar (ör. tek araç sürümünün fixture'ı). Ayrıntı: [07 — Test](07-test.md).

## 3. Onayla ve uçtan uca dene

orbis kurulu bir plugin'i siz onaylamadan yüklemez (güven modeli: [09](09-guven.md)).
Uçtan uca deneme şablondaki **sahte araçla** yapılır: ağa çıkmaz, fixture'ı çıktı dosyasına
kopyalar.

<!-- guide-walk -->
```bash
orbis init acme-demo --accept-terms
orbis plugin install orbis-acmescan --yes
orbis plugin list --no-health
export ORBIS_TOOLS_ACMESCAN_EXECUTABLE="$PWD/tests/fake_tool/acmescan"
orbis scope add 127.0.0.1 --tests active-web
orbis scan run acmescan http://127.0.0.1:18080/ --yes
orbis assets show 127.0.0.1
```

Tarama sonunda `assets show` hedefin uç noktasını ve sahte aracın bildirdiği teknolojileri
(nginx, PHP) kanıt zinciriyle gösterir. Gerçek aracı denemek için `ORBIS_TOOLS_ACMESCAN_EXECUTABLE` ayarını kaldırın ve
yalnızca lab ortamına karşı çalıştırın.

## 4. Kendi aracınız için doldurun

1. [Manifest](02-manifest.md): çalıştırılabilir ad, sürüm sorgusu, profiller, yasak bayraklar.
2. [Adaptör](03-adaptor.md): `tool_args()` ve gerekirse `target_flag`.
3. [Parser](04-parser.md): aracın çıktı biçimi.
4. [KB](06-kb.md): argv'deki her seçenek için bir açıklama.
5. [Fixture ve golden](07-test.md): en az iki araç sürümünden gerçek çıktı.
6. `orbis plugin test . --verified` yeşil olana kadar tekrarlayın.
