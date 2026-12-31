# tarama iptali
- SIGTERM alan bir tarama artık Ctrl+C gibi iptal edilir (CLI ve TUI): araç süreç grubuyla
  sonlandırılır, kayıt `CANCELLED` olur, çıkış kodu 4'tür. Önceden araç arkada çalışmaya devam
  ediyor, kayıt `RUNNING`'de kalıyordu. İptal sürerken gelen ikinci SIGTERM, aracın
  kapatılmasını yarıda kesmez (workflow'larda da). SIGKILL yakalanamaz; o durum değişmedi.
