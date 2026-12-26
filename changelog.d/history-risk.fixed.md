# history: risk her zaman şemaya uyar (B-03)
- Komutu kurulamadan reddedilen tarama (bilinmeyen profil, yasak ham argüman) `risk` alanını
  boş (`""`) yazıyordu; `orbis --json history` çıktısı `cli-history` şemasındaki enum'a
  uymuyordu. Şema değişmedi; artık gerçek risk yazılır: profilin riski, ham argümanların
  manifestteki yükseltmeleriyle (ör. `standard` + `-A` → `active`); bilinmeyen profilde aracın
  manifest riski.
- Eski workspace'lerde kayıtlı `""` değerleri `--json` çıktısında saklanan araç ve profilden
  hesaplanır (veritabanı değişmez); araç artık kurulu değilse "bilinmiyor" anlamında
  `intrusive`. `docs/stability.md` (tr+en) bunu bir cümleyle yazar.
- Yeni test (`tests/unit/test_cli_json_states.py`): tamamlanan, zaman aşımına uğrayan,
  reddedilen, vazgeçilen ve içe aktarılan taramalar, onay bekleyen workflow görevleri ve eski
  `""` kayıtlarıyla her tarama durumu; 8 `--json` komutunun hepsi şemaya göre doğrulanır.
