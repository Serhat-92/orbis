---
name: Plugin verified başvurusu
about: Bir plugin sürümünün bakımcılar tarafından incelenip verified kaydına eklenmesi
title: "Plugin verified başvurusu: <dağıtım> <sürüm>"
labels: plugin-verified
---

Kriterler ve akış: [docs/plugin-guide/10-verified.md](../../docs/plugin-guide/10-verified.md)

- Dağıtım (PyPI): `orbis-…`
- Sürüm(ler):
- Kaynak deposu:
- Sarılan araç ve desteklenen sürümleri:
- `orbis plugin test . --verified` çıktısı (CI bağlantısı):

## Otomatik kriterler

- [ ] `orbis plugin test . --verified` yeşil (SDK001–SDK014, uyarı yok)
- [ ] En az iki araç sürümünden gerçek (lab) çıktı fixture'ı ve golden
- [ ] `pip-audit` temiz

## Yazarın beyanı

- [ ] Risk ve test türü aracın gerçek davranışını yansıtıyor; yüksek riskli işlemler ayrı profilde
- [ ] `forbidden_raw_flags` aracın dosya, komut ve yapılandırma bayraklarının tamamını kapsıyor
- [ ] Plugin kodu ağ, süreç veya dosya erişimi yapmıyor
- [ ] Fixture'lar temizlendi (belgeleme aralıkları, kimlik bilgisi yok)
- [ ] PyPI yayını güvenilir yayıncı (trusted publishing) ile
