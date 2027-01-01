# tarama iptali: terminal kapanınca
- Terminal penceresi kapanınca (SIGHUP) süren tarama ve workflow Ctrl+C gibi iptal edilir, araç
  süreç grubuyla kapanır; TUI da kapanır. Önceden araç arkada çalışmaya devam ediyor, kayıt
  `RUNNING`'de kalıyordu. Taramanın terminalden bağımsız sürmesi için `nohup orbis …`
  kullanılabilir; o durumda sinyal yok sayılmaya devam eder.
