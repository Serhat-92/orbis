# Yayın süreci

English: [Releasing](en/releasing.md)

orbis PyPI'ye `orbis-recon` adıyla yalnızca GitHub Actions'tan, yalnızca imzalı bir `v*`
etiketinden, **trusted publishing** ile (API jetonu yok) ve **PEP 740 attestation'larıyla**
yayımlanır. İş akışı: [`.github/workflows/release.yml`](../.github/workflows/release.yml).

```text
kararlı     vX.Y.Z       verify ─► build ─► publish-pypi ─► verify-pypi
ön sürüm    vX.Y.ZrcN    verify ─► build ─► publish-testpypi ─► verify-testpypi ─► publish-pypi ─► verify-pypi
```

| İş | Ne yapar | Başarısız olursa |
|---|---|---|
| `verify` | Etiket `vX.Y.Z` ya da `vX.Y.Z{a,b,rc}N`; `pyproject.toml`'daki `project.version`, `orbis.__version__` ve `CHANGELOG.md`'deki `## [X.Y.Z…] - YYYY-AA-GG` başlığıyla aynı; `changelog.d/`'de birleştirilmemiş parça yok (`scripts/release_check.py`) | Hiçbir şey derlenmez, yayımlanmaz |
| `build` | `uv build` (sdist + wheel); temiz bir venv'e yalnızca wheel'i kurar, duman testi (`scripts/release_smoke.sh`: sürüm, `orbis doctor`, kapsam, KB; ağ yok, araç çalışmaz) | Hiçbir şey yayımlanmaz |
| `publish-testpypi` | Yalnızca ön sürümler; `testpypi` environment'ı: **onayınızı bekler** | PyPI'ye hiçbir şey gitmez |
| `publish-pypi` | Kararlı sürümler doğrudan; ön sürümler **yalnızca** `publish-testpypi` ve `verify-testpypi` başarılı olduktan sonra; `pypi` environment'ı: **onayınızı bekler** (ön sürümde ikinci, ayrı bir onay). Çalışma iptal edildiyse başlamaz | — |
| `verify-testpypi` / `verify-pypi` | Dizindeki dosyalar derlenenle aynı (sha256); her dosyanın attestation'ı `https://github.com/Serhat-92/orbis`'e karşı doğrulanır; temiz kurulum ve duman testi. TestPyPI'den yalnızca `orbis-recon` kurulur (`--no-deps`); bağımlılıkları yalnızca PyPI'den (iki dizin hiç karıştırılmaz). PyPI'de de aynı: `orbis-recon` `--no-deps` ile, ardından bağımlılıkları | Sürüm görünür ama doğrulanmamıştır: duyurmadan önce inceleyin |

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

1. `main` yeşil; `tests/compat` geçiyor; her **KIRICI** değişiklik `[Unreleased]`'de ya da
   bir `changelog.d/*.breaking.md` parçasında (`python scripts/changelog.py pending` listeler).
2. Sürüm PR'ı `release/X.Y.Z` dalından açılır (CHANGELOG bekçisi `CHANGELOG.md` değişikliğine
   yalnızca bu dallarda izin verir). PR sürümü `pyproject.toml`, `src/orbis/__init__.py` ve
   `uv.lock`'ta günceller ve parçaları birleştirir:

   ```bash
   python scripts/changelog.py build --version X.Y.Z --date YYYY-AA-GG
   ```

   `[Unreleased]` altındaki girdiler ve tüm parçalar `## [X.Y.Z] - YYYY-AA-GG` bölümüne
   taşınır (bilinen sınırları elle ekleyin), parça dosyaları silinir. Parça kalırsa CI ve
   `release_check.py` durur. PR birleştirilir.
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
6. Sürüm adayı önce TestPyPI'ye, orada doğrulandıktan ve siz yeniden onayladıktan sonra PyPI'ye
   gider. Kararlı `vX.Y.Z` doğrudan PyPI'ye.

## PyPI'de ön sürümler

Sürüm adayları (`a`, `b`, `rc`) PyPI'ye de yayımlanır. pip kararlı sürümü tercih eder, ama
**projede hiç kararlı sürüm yoksa ön sürüme döner**. Bu yüzden:

```bash
pip install orbis-recon               # v1.0.0'dan önce: en yeni sürüm adayı (pip'in geri dönüşü)
                                      # v1.0.0'dan sonra: yalnızca en yeni kararlı sürüm
pip install --pre orbis-recon         # ön sürümler dahil en yeni sürüm
pip install orbis-recon==1.0.0rc2     # tam bu sürüm
```

PyPI'de orbis-recon 1.0.0rc2 ile denetlendi: `pip install --dry-run orbis-recon` (`--pre`
olmadan) "Would install orbis-recon-1.0.0rc2" diyor.

## Bozuk bir sürümü geri çekmek (yank)

PyPI'deki bir sürüm **yeniden yüklenemez**: bir dosya adı, sürüm silinse bile bir daha
kullanılamaz. Sürümü silmek mümkündür ama sürüm numarasını boşaltmaz ve onu sabitlemiş herkesi
kırar. Bu yüzden bozuk sürüm silinmez, **yank** edilir:

1. pypi.org'da: proje → Manage → Releases → sürüm → Options → **Yank**, gerekçesiyle (ör.
   "kurulum bozuk, 1.0.0rc3'ü kullanın").
2. Yank edilen sürüm tam sürümle (`==`) isteyen için indirilebilir kalır; ama pip onu bir aralık
   için ya da `pip install orbis-recon` için artık seçmez (PEP 592).
3. Sorun **yeni** bir sürüm ve yeni bir etiketle düzeltilir. `v*` etiketleri taşınamaz ve
   silinemez (ruleset).

TestPyPI de aynı biçimde çalışır, ama bir deneme dizinidir: verisi PyPI tarafından temizlenebilir.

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
