# CHANGELOG parçaları / changelog fragments

**Türkçe.** PR'lar `CHANGELOG.md`'yi değiştirmez. Her PR bu dizine bir parça ekler:

```text
changelog.d/<PR-no ya da kısa-ad>.<tür>.md      ör. 104.security.md, nse-deep.breaking.md
```

| Tür | CHANGELOG başlığı | Ne zaman |
|---|---|---|
| `breaking` | `### KIRICI` | Dışarıdan görünen sözleşme değişti; metinde **KIRICI** geçmeli |
| `security` | `### Security` | Güvenlik düzeltmesi |
| `added` | `### Added` | Yeni özellik |
| `changed` | `### Changed` | Davranış, CI, süreç değişikliği |
| `fixed` | `### Fixed` | Hata düzeltmesi |
| `docs` | `### Docs` | Yalnızca belge |

Ad yalnızca `a-z`, `0-9`, `-`. İsteğe bağlı ilk satır `# konu` başlığa parantez içinde girer
(`### Security (kapsam)`); gerisi madde işaretli metin, CHANGELOG'daki gibi.

```markdown
# kapsam
- Dışlanmış bir IP'ye çözülen ad her test türünde reddedilir.
```

- `tests/compat/snapshots/` altını değiştiren PR, metninde **KIRICI** geçen bir parça ekler.
  Yalnızca ekleme ise: `- KIRICI değil — yalnızca ekleme: …` (ör. `.changed.md` içinde).
- Dependabot PR'ları parça istemez.
- Parçaları yalnızca sürüm PR'ı (`release/X.Y.Z` dalı) birleştirir:
  `python scripts/changelog.py build --version X.Y.Z --date YYYY-AA-GG`. `[Unreleased]`
  altındaki girdiler ve parçalar yeni sürüm bölümüne taşınır, parça dosyaları silinir.
- Denetleme: `python scripts/changelog.py check`. CI'da zorunlu `test` işinin
  "CHANGELOG bekçisi" adımı (`scripts/check_breaking.py`) kuralları uygular;
  `scripts/release_check.py` birleştirilmemiş parça kalırsa yayını durdurur.

**English.** PRs do not edit `CHANGELOG.md`. Each PR adds a fragment here named
`<PR number or short name>.<type>.md`; types: `breaking` (KIRICI — must contain the word
**KIRICI**), `security`, `added`, `changed`, `fixed`, `docs`. An optional first line `# topic`
goes into the heading in parentheses; the rest is the bullet text. A PR that changes
`tests/compat/snapshots/` adds a fragment containing **KIRICI** (for an addition only:
"KIRICI değil — yalnızca ekleme: …"). Dependabot PRs need no fragment. Only the release PR
(branch `release/X.Y.Z`) runs `python scripts/changelog.py build --version X.Y.Z --date
YYYY-MM-DD`, which moves the `[Unreleased]` entries and all fragments into the new section and
deletes the fragments. CI (the "CHANGELOG bekçisi" step of the required `test` job) enforces
this; `scripts/release_check.py` stops a release while fragments remain.
