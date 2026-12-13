# Katkı Rehberi

1. Bir issue açın veya mevcut bir issue'yu üstlenin.
2. Dal açın, değişikliği küçük ve odaklı tutun.
3. `ruff check . && ruff format --check . && mypy && pytest` yeşil olmalı.
4. Yeni parser → fixture + golden dosya zorunlu (`tests/fixtures`, `tests/golden`).
5. Fixture'larda gerçek IP/alan adı yerine belgeleme aralıkları kullanın
   (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com`).
6. Yeni dış süreç çağrısı yalnızca `orbis.execution` üzerinden yapılır (ADR-003).
7. Mimari kararlar `docs/adr/` altında ADR olarak kaydedilir.
8. Commit'ler [Conventional Commits](https://www.conventionalcommits.org/) biçiminde ve DCO
   imzalı olmalı: `git commit -s`. PR şablonundaki güvenlik kontrol listesini doldurun.
9. Çıkış kodu, CLI sözleşmesi, workspace şeması veya plugin API'si gibi dışarıdan görünen
   bir değişiklik PR'da ve CHANGELOG'da **kırıcı** olarak işaretlenir.

## Plugin katkıları

Yeni araç adaptörleri orbis deposuna değil, **ayrı paketler** olarak gelir: çekirdek kaynak
koduna dokunmadan `orbis.sdk` ile yazılır.

- Başlangıç: [docs/plugin-guide](docs/plugin-guide/README.md); şablon: `templates/plugin/`.
- Paket deposunda `orbis plugin test . --verified` ve `pytest` yeşil olmalı.
- `verified` seviyesi için [kabul kriterleri ve başvuru akışı](docs/plugin-guide/10-verified.md);
  başvuru "Plugin verified başvurusu" issue şablonuyla yapılır.
- `orbis.sdk`'da eksik bir şey varsa (ör. yeni bir yardımcı), önce bir issue açın: SDK yüzeyi
  `plugin_api` ile korunur ve yalnızca gerçek ihtiyaçla genişler.
