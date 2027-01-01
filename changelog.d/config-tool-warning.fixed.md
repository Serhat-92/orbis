# config set: araç yolu
- `orbis config set tools.<araç>.executable` bulunamayan ya da çalıştırılamayan dosyada, göreli
  yolda, bilinmeyen araç adında ve kullanılmayan ayarda uyarı verir (K-02). Ayar yine yazılır,
  çıkış kodu 0 kalır; uyarı stderr'e gider.
- `tools.nmap.executable` ayarlıyken `config set tools.nmap …` (ya da tersi) `config.toml`'u
  okunamaz hale getiriyordu; artık yazılmadan reddedilir (E1009).
