# Yayın süreci

English: [Releasing](en/releasing.md)

orbis PyPI'ye `orbis-recon` adıyla yalnızca GitHub Actions'tan, yalnızca imzalı bir `v*`
etiketinden, **trusted publishing** ile (API jetonu yok) ve **PEP 740 attestation'larıyla**
yayımlanır. İş akışı: [`.github/workflows/release.yml`](../.github/workflows/release.yml).

```text
v* etiketi ─► verify ─► build ─► publish-testpypi (a/b/rc) ─► verify-testpypi
                            └──► publish-pypi (kararlı)    ─► verify-pypi
```

| İş | Ne yapar | Başarısız olursa |
|---|---|---|
| `verify` | Etiket `vX.Y.Z` ya da `vX.Y.Z{a,b,rc}N`; `pyproject.toml`'daki `project.version`, `orbis.__version__` ve `CHANGELOG.md`'deki `## [X.Y.Z…] - YYYY-AA-GG` başlığıyla aynı (`scripts/release_check.py`) | Hiçbir şey derlenmez, yayımlanmaz |
| `build` | `uv build` (sdist + wheel); temiz bir venv'e yalnızca wheel'i kurar, duman testi (`scripts/release_smoke.sh`: sürüm, `orbis doctor`, kapsam, KB; ağ yok, araç çalışmaz) | Hiçbir şey yayımlanmaz |
| `publish-testpypi` | Yalnızca ön sürümler; `testpypi` environment'ı: **onayınızı bekler** | — |
| `publish-pypi` | Yalnızca kararlı sürümler; `pypi` environment'ı: **onayınızı bekler** | — |
| `verify-testpypi` / `verify-pypi` | Dizindeki dosyalar derlenenle aynı (sha256); her dosyanın attestation'ı `https://github.com/Serhat-92/orbis`'e karşı doğrulanır; temiz kurulum ve duman testi. TestPyPI'den yalnızca `orbis-recon` kurulur (`--no-deps`); bağımlılıkları yalnızca PyPI'den (iki dizin hiç karıştırılmaz) | Sürüm görünür ama doğrulanmamıştır: duyurmadan önce inceleyin |

## Tek seferlik kurulum

### PyPI ve TestPyPI (bakımcı hesabı)

[pypi.org](https://pypi.org) ve [test.pypi.org](https://test.pypi.org)'da ayrı hesaplar, ikisinde
de 2FA. Her birinde: Account → Publishing → "Add a new pending publisher" → GitHub:

| Alan | PyPI | TestPyPI |
|---|---|---|
| PyPI Project Name | `orbis-recon` | `orbis-recon` |
| Owner | `Serhat-92` | `Serhat-92` |
| Repository name | `orbis` | `orbis` |
| Workflow name | `release.yml` | `release.yml` |
| Environment name | `pypi` | `testpypi` |

İş akışı adını tam olarak yazın: yol yok, boşluk yok. Pending publisher **adı ayırmaz**:
oluşturduktan sonra yayını geciktirmeyin.

### GitHub (bu depo için yapıldı)

- `testpypi` ve `pypi` environment'ları: zorunlu inceleyici `Serhat-92`, "Prevent self-review"
  kapalı (tek bakımcı onaylayabilmeli), dağıtım yalnızca `v*` etiketlerinden.
- `v*` için etiket ruleset'leri: `etiket-olusturma` (etiketi yalnızca depo yöneticisi
  oluşturabilir) ve `etiket-koruma` (kimse etiketi güncelleyemez, zorla taşıyamaz, silemez).

## Sürüm kontrol listesi

1. `main` yeşil; `tests/compat` geçiyor; CHANGELOG'un `[Unreleased]` bölümü her **KIRICI**
   değişikliği listeliyor.
2. Bir PR sürümü `pyproject.toml`, `src/orbis/__init__.py` ve `uv.lock`'ta günceller,
   `[Unreleased]`'i `## [X.Y.Z] - YYYY-AA-GG` olarak adlandırır (bilinen sınırlarla). PR
   birleştirilir.
3. Birleştirme commit'ine **imzalı** etiket atılıp itilir (imza anahtarınız git'te ayarlı
   olmalı):

   ```bash
   git switch main && git pull --ff-only
   git tag -s v1.0.0rc1 -m "orbis 1.0.0rc1"
   git tag -v v1.0.0rc1
   git push origin v1.0.0rc1
   ```

4. Actions sekmesinde `release` çalışmasını açın ve environment'ı onaylayın (ön sürüm için
   `testpypi`, kararlı sürüm için `pypi`).
5. `verify-testpypi` / `verify-pypi` işinin yeşil olduğunu denetleyin.
6. Sürüm adayı yalnızca TestPyPI'ye gider. Kararlı `vX.Y.Z` PyPI'ye.

Etiket taşınamaz ve silinemez (ruleset). Bozuk bir yayın yeni bir sürüm numarasıyla düzeltilir.

## Bir sürümü kurmak

```bash
pip install orbis-recon==1.0.0
```

Her dosyayı özetiyle sabitlemek için (tüm bağımlılık ağacı):

```bash
echo "orbis-recon==1.0.0" > requirements.in
uv pip compile --generate-hashes requirements.in -o requirements.txt
pip install --require-hashes -r requirements.txt
```

Attestation'ı kendiniz doğrulamak için:

```bash
pip install pypi-attestations
pypi-attestations verify pypi --repository https://github.com/Serhat-92/orbis \
  pypi:orbis_recon-1.0.0-py3-none-any.whl
```

Bir sürüm adayını TestPyPI'den denemek için oradan **yalnızca** `orbis-recon`'u, bağımlılıklarını
PyPI'den kurun. `--extra-index-url` kullanmayın: pip her paketin en yüksek sürümünü iki dizinden
birinden alır.

```bash
python3 -m venv rc && . rc/bin/activate
pip install --index-url https://test.pypi.org/simple/ --no-deps orbis-recon==1.0.0rc1
python -c "from importlib.metadata import requires; print('\n'.join(r for r in requires('orbis-recon') if 'extra' not in r))" > reqs.txt
pip install --index-url https://pypi.org/simple/ -r reqs.txt
orbis --version
```
