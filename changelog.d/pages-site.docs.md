# belgeler: tanıtım sayfası (GitHub Pages)
- `docs/site/`: tek sayfalık statik tanıtım sitesi — açılış, "orbis nedir?", 4 adım, gerçek bir
  1.0.0 oturumunun kaydını oynatan terminal, kanıt ekran görüntüleri, "orbis ne değil" ve
  kopyalanabilir kurulum komutu. TR/EN düğmesi, mobil uyumlu, `prefers-reduced-motion` destekli.
- Üçüncü taraf script, font, CDN, analitik ve izleyici yok; sayfa yalnızca kendi dosyalarını ve
  `docs/images/` altındaki görselleri yükler.
- `.github/workflows/pages.yml`: `main`'e `docs/site/**` ya da `docs/images/**` değişikliği
  gidince siteyi toplayıp Pages'e yayımlar (actions SHA ile sabitli). Pages'in bir kez
  Settings → Pages → Source: "GitHub Actions" ile açılması gerekir.
