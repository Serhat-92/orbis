# orbis marka varlıkları

Bu dizindeki görseller elle yazılmış SVG'dir; hazır ya da üçüncü taraf bir varlık kullanılmaz.

| Dosya | Ne için |
|---|---|
| `logo-light.svg`, `logo-dark.svg` | 128x128 işaret: yörünge halkası, nişangâh çerçevesi, merkezde reticle, halka üzerinde tek gözlem noktası (kanıt) |
| `banner-light.svg`, `banner-dark.svg` | 1280x320 README üst başlığı |
| `architecture-light.svg`, `architecture-dark.svg` | 900 px genişlikte akış diyagramı: kapsam → önizleme → çalıştırma → gözlem → envanter → rapor/diff |
| `social-preview.png` | 1280x640; GitHub **Settings → General → Social preview** alanına yüklenir |

Açık/koyu çiftler README'de `<picture>` ile `prefers-color-scheme` üzerinden seçilir; PyPI
`<picture>` desteklemediği için yedek `<img>` koyu sürümü gösterir.

## Palet

| Rol | Koyu tema | Açık tema |
|---|---|---|
| Zemin / panel | `#0B1120` / `#111C33` | `#F8FAFC` / `#E8EEF7` |
| Yörünge (birincil) | `#38BDF8` | `#0284C7` |
| Plazma (ikincil halka) | `#22D3EE` | `#0891B2` |
| Kapsam / uyarı | `#F59E0B` | `#B45309` |
| Kanıt / onay | `#34D399` | `#047857` |
| Metin / ikincil metin | `#E2E8F0` / `#94A3B8` | `#0F172A` / `#475569` |
| Red | `#F43F5E` | `#F43F5E` |

Tipografi: yalnızca monospace yığını
(`ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', monospace`).

README'deki `docs/images/orbis-demo.gif` de aynı paletle üretildi: komutlar yayımlanmış
`orbis-recon` 1.0.0 ile yalnızca `127.0.0.1` üzerinde gerçekten çalıştırıldı, terminal çıktısı
kaydedilip kare kare render edildi. Çıktılar düzenlenmemiştir.
