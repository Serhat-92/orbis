# Tanıtım sayfası (`docs/site`)

Tek sayfalık, statik tanıtım sitesi. `main`'e giden her değişiklikte
[`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) ile GitHub Pages'e yayımlanır.

| Dosya | Ne |
|---|---|
| `index.html` | Sayfanın tamamı; açılıştaki yörünge/nişangâh görseli satır içi SVG'dir |
| `styles.css` | Koyu terminal/uzay teması, tek palet (README'deki marka paletiyle aynı) |
| `app.js` | Dil değiştirme (TR/EN), kopyala düğmesi, kaydırdıkça canlanan adımlar, terminal oynatıcı |
| `session.js` | **Gerçek** bir `orbis 1.0.0` oturumunun kaydı (yalnızca `127.0.0.1`), oynatıcının verisi |

## Kurallar

- **Dış bağımlılık yok:** üçüncü taraf script, font, CDN, analitik ve izleyici yoktur. Sayfa
  yalnızca kendi dosyalarını ve `docs/images/` altındaki görselleri yükler (bunları iş akışı
  yayın sırasında kopyalar; depoda tek kopya durur).
- **Uydurma çıktı yok:** terminal bölümü sahte metin yazmaz; `session.js` yayımlanmış sürümle
  gerçekten çalıştırılmış komutların ANSI çıktısından üretilir ve sayfa bunun bir kayıt olduğunu
  yazar. Komutlar yalnızca yerel bir dinleyiciye (`127.0.0.1:8000`) karşı çalıştırıldı.
- **`prefers-reduced-motion`:** animasyonlar durur, adım kartları doğrudan görünür ve terminal
  oynatmak yerine son kareyi gösterir.
- **Mobil:** tek sütuna iner; karşılaştırma tablosu kartlara dönüşür.

## Yerelde bakmak

ES modülü kullanıldığı için `file://` ile açılmaz; küçük bir sunucu gerekir:

```bash
mkdir -p /tmp/orbis-site/images/brand
cp docs/site/* /tmp/orbis-site/
cp docs/images/brand/*.svg docs/images/brand/social-preview.png /tmp/orbis-site/images/brand/
cp docs/images/tui-en-assets.png docs/images/report-evidence.png /tmp/orbis-site/images/
(cd /tmp/orbis-site && python3 -m http.server 8099 --bind 127.0.0.1)
```

Sonra `http://127.0.0.1:8099/`.
