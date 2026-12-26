# belgeler: iç deneme geri bildirimi (tr+en)
- Hızlı başlangıç: TUI satırı formun `ctrl+s` ile gönderildiğini yazar (`Scans: n → ctrl+s →
  önizleme → y`, `Reports: n → ctrl+s`) (B-11); lab'ın bütün dinleyicileri tabloda
  (`127.0.0.1:{18080,12222,18443,15353}`, `127.0.0.2:{18443,18444}`) ve sayfanın yalnızca
  ilk ikisini taradığı (K-05).
- Plugin rehberi: `self.jsonl()` ve `self.json()` imzaları, döndürdükleri ve bozuk girdide
  davranışları (uyarı + `PARTIAL` / `ValueError`), örnekle (E-02); `consumes`, `produces`,
  `capabilities` ve `coverage.check` için v1.0'da bilinen değerler ve çekirdeğin onlarla ne
  yaptığı (E-01; şemaya enum eklenmedi).
- Plugin şablonu: `pyproject.toml` yorumu SDK001–SDK015 (E-07).
- Yol haritası: 1.0'a alınmayan iç deneme bulguları v1.1 adayı.
