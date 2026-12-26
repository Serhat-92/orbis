# önizleme: hedef açıklaması kapsam kararını söyler (B-06)
- Kapsamca reddedilen hedefin parametre açıklaması da "Hedef (kapsam kontrolünden geçti)"
  diyordu: metni adaptör, kapsam kararından habersiz yazıyordu. Artık çekirdek metni bu
  önizlemenin kararına bağlar: izinli hedefte önceki metin, reddedilende
  `Hedef (kapsam dışı: <neden>; çalıştırılmaz)` / `Target (out of scope: <reason>; will not run)`.
  CLI, TUI ve `--json` önizlemesinin `explanations` alanı aynı metni gösterir.
- Yerleşik adaptörlerin kendi metni yansız `Hedef`; plugin adaptörlerinin hedef açıklamaları
  da çekirdekçe karara bağlanır (`orbis.sdk` değişmedi).
