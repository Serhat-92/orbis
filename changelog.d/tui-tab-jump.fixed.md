# TUI: sekme kendiliğinden geri dönmez (R16)
- Bir sekmeye geçince arayüz nadiren önceki sekmeye (ör. Dashboard) geri dönüyordu; ardından
  basılan tuşlar yanlış ekrana gidiyordu. Neden: Textual sekme etkinleşme ve odak iletilerini
  geç gönderebiliyor; bırakılan sekmenin geç iletisi odağı oraya veriyor, Textual da odağı
  izleyip sekmeyi değiştiriyordu. Artık etkin olmayan sekmenin iletisi işlenmez, gizli
  sekmeye odak verilmez ve sekmeyi yalnızca kullanıcı değiştirir. CI'da ara sıra görülen
  `test_scan_detail_command_is_masked` zaman aşımının nedeni buydu.
