# TUI: odak
- Sekme açılınca odağı ana tabloya veren `focus_main`, odak zaten aynı sekmedeki bir alandaysa
  artık dokunmaz. Textual sekme etkinleşme iletisini geç ve birden çok yerden gönderebiliyor; geç
  gelen ileti, kullanıcının seçtiği alandan (ör. Kapsam ekranındaki kontrol kutusu) odağı tabloya
  geri alıyor, ardından yazılan tuşlar tabloya gidiyordu. CI'da ara sıra görülen
  `test_scope_check_from_screen` zaman aşımının (R16) nedeni buydu.
