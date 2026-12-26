# yayın: kararlı sürüm PyPI'de otomatik doğrulanır
- `release.yml`'in `verify-pypi` işi kararlı sürümlerde atlanıyordu: TestPyPI işleri kararlı
  sürümde bilerek atlanır ve GitHub'ın örtük `success()` koşulu dolaylı gerekleri de sayar.
  1.0.0 yayınında oldu; aynı denetimler (dosya özetleri, attestation, temiz kurulum, duman
  testi) elle yapıldı ve geçti. Koşul artık açık; test atlama kuralını benzetir. Ürün kodu
  değişmedi.
