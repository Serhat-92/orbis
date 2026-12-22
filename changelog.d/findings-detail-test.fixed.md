# test: bulgu ayrıntısı
- `test_findings_selection_loads_history` seçimi gerçekten denetler: `F-0002` ve
  `false_positive` bulgu tablosunda zaten göründüğü için ekran metnine dayalı bekleme seçimden
  önce geçiyordu; CI'da ardından alınan ekran görüntüsü tablo yeniden doldurulurken boş çıktı.
  Test artık ayrıntı alanını bekler ve denetler (seçim yapılmazsa açık iletiyle başarısız olur).
  Yalnızca test; ürün kodu değişmedi.
