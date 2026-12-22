## Ne değişti, neden

<!-- Kısa açıklama; ilgili issue/plan bölümü. -->

## Güvenlik kontrol listesi (spec 18.4)

- [ ] Yeni bir dış süreç çağrısı var mı? Varsa yalnızca `orbis.execution` üzerinden mi (ADR-003)?
- [ ] Kullanıcı girdisi argv'ye giriyor mu? Doğrulanıyor mu (`-` ile başlayamaz, hedefler `--` sonrasında)?
- [ ] Yeni bir dosya yolu işleniyor mu? Workspace dışına çıkamıyor mu (yol geçişi, sembolik bağ)?
- [ ] Ağa çıkan yeni bir kod yolu var mı? Kapsam denetiminden geçiyor mu?
- [ ] Plugin yükleme/güven davranışı değişiyor mu (T5, T12)?
- [ ] Testler ve fixture'lar yalnızca lab ortamı veya belgeleme aralıkları (`192.0.2.0/24`, `example.com`) kullanıyor mu?

## Dışarıdan görünen değişiklik

- [ ] `changelog.d/<PR-no ya da kısa-ad>.<tür>.md` parçası eklendi; `CHANGELOG.md`'ye dokunulmadı (bkz. `changelog.d/README.md`).
- [ ] Çıkış kodu, CLI sözleşmesi, workspace şeması veya plugin API'si değişti mi? Öyleyse PR başlığında ve bir `breaking` parçasında **KIRICI** olarak işaretlendi.

## Doğrulama

- [ ] `ruff check . && ruff format --check . && mypy && pytest` yeşil
- [ ] Commit'ler `git commit -s` ile imzalı (DCO), Conventional Commits biçiminde
