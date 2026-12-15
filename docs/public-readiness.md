# Depoyu public'e açmaya hazırlık — durum raporu

- **Tarih:** 2026-12-15
- **Kapsam:** `Serhat-92/orbis`, `main` @ v0.6.0 kapanış öncesi.
- **Yöntem:** Salt okunur. Git geçmişi taraması, depo içeriği ve GitHub API ile depo ayarları
  okundu (`gh api`). **Hiçbir ayar değiştirilmedi, geçmiş yeniden yazılmadı.**

## Durum güncellemesi (2026-12-16)

| Öneri (aşağıdaki karar bölümü) | Durum |
|---|---|
| 1. Private vulnerability reporting | ✔ açık (`GET …/private-vulnerability-reporting` → `enabled: true`) |
| 2. `main` ruleset | ✔ `main-koruma`: silme ve zorla push yok, doğrusal geçmiş, PR zorunlu (onay sayısı 0: tek bakımcı), zorunlu kontroller `test (3.12)`, `test (3.13)`, `integration`, `guide-walk`; bypass tanımlı değil |
| 3. Secret scanning, push protection, Dependabot | ✔ hepsi açık |
| 4. `CODE_OF_CONDUCT.md` | ◐ eklendi; **bildirim iletişimi bakımcıdan bekleniyor** |
| 5. Issue şablonları ve `config.yml` | ✔ |
| 6. README İngilizce özet ve pre-alpha notu | ✔ (belgelerin geri kalanı Türkçe) |
| 7. CONTRIBUTING kötüye kullanım politikası | ✔ |
| 8. Actions SHA sabitleme, `dependabot.yml`, yalnızca squash | ✔ |
| İsteğe bağlı: DCO denetimi | ✔ CI `dco` işi (zorunlu kontrollere eklenmedi) |
| İsteğe bağlı: SPDX, CodeQL, noreply e-posta | ☐ açık |

## ⚠ Önce: depo zaten public

`gh repo view` ve `GET /repos/Serhat-92/orbis` yanıtları:

- `visibility: PUBLIC`, `isPrivate: false`.
- Oluşturulma: 2026-12-05. Yıldız 0, çatal 0.
- Olay geçmişinde görünürlük değişikliği (`PublicEvent`) yok. Depo büyük olasılıkla **oluşturulduğu
  andan beri public**.

Bu rapor bu yüzden "açmaya hazır mı" değil, **"public olarak yeterince hazır mı"** sorusunu
yanıtlıyor. Görünürlük konusunda bir şey yapılmadı; karar sizin (aşağıda).

---

## 1. Git geçmişinde sır ve kişisel veri

**Tarama:** `git log --all -p` ile 45 commit'in tamamı (≈88 bin satır yama) tarandı. Gitleaks,
trufflehog gibi bir araç kurulu değildi; bu yüzden düzenli ifadelerle tarandı. Aranan desenler:

- AWS anahtarı (`AKIA…`)
- GitHub token'ları (`ghp_`, `github_pat_`)
- `sk-…` biçimli anahtarlar, Slack (`xox?-`)
- özel anahtar blokları (`BEGIN … PRIVATE KEY`)
- `password|parola|şifre = …`, `api_key|secret|token = "…"`
- yerel yollar (`/home/<kullanıcı>`, `Masaüstü`), kullanıcı adı ve ad-soyad

| Bulgu | Sonuç | Nerede |
|---|---|---|
| Anahtar, token, özel anahtar, parola | **Bulunmadı** (0) | — |
| Yerel kullanıcı yolu, kullanıcı adı | **Bulunmadı** (0). Testlerdeki `/home/alice` sentetik | — |
| Ad-soyad ve e-posta (`Yusuf Tümtürk <…@gmail.com>`) | **Var**, ama yalnızca commit üst verisinde: 45 commit'in yazar ve işleyici alanı ve **150 `Signed-off-by` satırı** (DCO). Dosya içeriğinde yok (0) | `git log` başlıkları |
| GitHub hesap adı ile yazar adı farklı | `Serhat-92` (32 commit) / `Yusuf Tümtürk` (13 commit) | commit yazarları |

**Değerlendirme:**
- Sır sızıntısı yok.
- Kişisel e-posta DCO gereği her imzada açık. Depo zaten public olduğundan bu bilgi şu anda da
  görülebilir durumda.
- İstenirse ileriki commit'lerde GitHub'ın `…@users.noreply.github.com` adresine geçilebilir.
  Geçmişteki adresi kaldırmak geçmişi yeniden yazmayı gerektirir; **yapılmadı, karar sizin**. Bu
  durumda DCO imzaları da değişir.

## 2. Lisans

| Madde | Durum |
|---|---|
| `LICENSE` | ✔ Apache-2.0; `pyproject.toml` `license = "Apache-2.0"`, `license-files` |
| Dosya başlıkları (SPDX) | ✘ 274 `.py` dosyasının hiçbirinde `SPDX-License-Identifier` yok. Apache-2.0 bunu zorunlu kılmaz; öneri, zorunluluk değil |
| `docs/third-party.md` | ✔ Çağrılan araçlar (Nmap **NPSL notu yerinde**, FFUF, Gobuster, WhatWeb GPL-2.0, httpx, dnsx), lab imajları, doğrudan Python bağımlılıkları. Nuclei ve Subfinder #36 (`faz-6/closure`) ile ekleniyor |
| Geçişli bağımlılıklar | `third-party.md` yalnızca doğrudan bağımlılıkları listeliyor. Kurulu ortamdaki tüm paketler denetlendi; çalışma zamanı bağımlılıklarının hepsi izin verici ve Apache-2.0 ile uyumlu: MIT, BSD-2/3, ISC, PSF-2.0, Apache-2.0 (Mako, MarkupSafe, markdown-it-py, mdurl, Pygments, shellingham, typing-extensions …). Yalnızca geliştirme bağımlılığı olan `hypothesis` ve `pathspec` **MPL-2.0** (dosya düzeyinde copyleft; dağıtılmıyor, sorun yok) |
| NOTICE | Gerekmiyor (paketlenen Apache-2.0 bileşeni yok) |

## 3. Topluluk dosyaları

| Dosya | Durum |
|---|---|
| `SECURITY.md` | ⚠ Var, ama okuru GitHub **"Private vulnerability reporting"**e yönlendiriyor ve bu özellik **kapalı** (`GET …/private-vulnerability-reporting` → `enabled: false`). Bugün bir açık bildirmek isteyen kişinin özel bir yolu yok. **En acil madde** |
| `CONTRIBUTING.md` | ✔ Ortam, test, DCO (`git commit -s`), Conventional Commits, kırıcı değişiklik işaretleme, plugin katkıları |
| `CODE_OF_CONDUCT.md` | ✘ Yok (spec 18.4 Contributor Covenant tabanlı bir dosya istiyor) |
| PR şablonu | ✔ Güvenlik kontrol listesi (dış süreç, argv'ye giren girdi, dosya yolu, ağ, plugin güveni, lab) |
| Issue şablonları | ◐ Yalnızca "Plugin verified başvurusu". Hata bildirimi ve özellik isteği şablonu yok. `config.yml` yok; güvenlik açıkları için özel bildirime yönlendiren bağlantı ve boş issue kapatma eksik |
| DCO akışı | ◐ Sign-off kuralı belgede var ve commit'ler imzalı, ama **zorlanmıyor** (DCO uygulaması ya da CI denetimi yok) |

## 4. README (yabancı bir okur için)

- **Dil:** README ve belgelerin neredeyse tamamı **Türkçe**. Arayüz Türkçe/İngilizce
  (`ORBIS_LANG=en`), ama İngilizce bir README ya da belge yok. Türkçe bilmeyen bir okur projenin
  ne olduğunu, nasıl kurulacağını ve etik sınırları anlayamaz.
- **İçerik (Türkçe okur için):**
  - ✔ tek cümlelik tanım ve "neden orbis";
  - ✔ etik uyarı (yalnızca yetkili hedefler, TCK atfı, istismar modülü yok);
  - ✔ durum (v0.6.0), kurulum, lab ile 5 dakikalık kullanım, komut özeti, güvenlik tasarımı,
    plugin uyarısı, lisans;
  - ✔ yol haritası ve demo bağlantıları.
- **Eksik:**
  - İngilizce özet (en az: ne, kimin için, etik sınır, kurulum, durum, lisans);
  - "Pre-alpha, API değişebilir" açık uyarısı (`pyproject`'te var, README'de yok);
  - PyPI'de yayımlanmadığı notu (kurulum kaynaktan).

## 5. Lab ve fixture dosyalarında gerçek adresler

Taranan dizinler: `tests/fixtures`, `lab`, `plugins`, `templates`, `docs/examples`.

| Tür | Sonuç |
|---|---|
| IPv4 | Yalnızca belgeleme aralıkları (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), 127.0.0.1 ve birim testlerde sentetik RFC 1918 adresleri (10.x, ör. kapsam hesapları). `1.1.1.1` ve `8.8.8.8` yalnızca nuclei'nin varsayılan çözücülerini anlatan metinlerde geçiyor. Diğer eşleşmeler User-Agent içindeki sürüm numaraları |
| Alan adı | Yalnızca `example.com/net/org` ve belgelerde `owasp.org`, `github.com` bağlantıları |
| Lab | Portlar yalnızca `127.0.0.1`'e bağlı; `labnet` internal; CoreDNS dışarı iletmiyor |

Gerçek bir hedef adresi bulunmadı.

## 6. GitHub ayarları: mevcut durum ve öneriler

| Ayar | Şu an | Öneri |
|---|---|---|
| `main` koruması / ruleset | **Yok** (`Branch not protected`, ruleset `[]`) | Ruleset: `main`'e doğrudan push yok, PR zorunlu, zorla push ve silme yok, doğrusal geçmiş (squash). **Zorunlu kontroller:** `test (3.12)`, `test (3.13)`, `integration`, `guide-walk`. `plugin-isolation` yalnızca PR'da çalışır; zorunlu tutulabilir |
| Private vulnerability reporting | **Kapalı** | **Açın** (SECURITY.md bunu vaat ediyor) |
| Secret scanning + push protection | Kapalı | Açın (public depolarda ücretsiz) |
| Dependabot uyarıları / güvenlik güncellemeleri | **İkisi de kapalı** (`GET …/vulnerability-alerts` → 404) | Açın; `uv.lock` için `dependabot.yml` (haftalık) ekleyin |
| Merge seçenekleri | merge commit **açık**, squash açık; birleştirmede dal silme kapalı | Yalnızca squash; "Automatically delete head branches" açık |
| Actions | `permissions: contents: read` ✔; eylemler etiketle (`@v5`, `@v6`) | Üçüncü taraf eylemleri commit SHA ile sabitleyin (T12); `astral-sh/setup-uv`, `actions/setup-go` vb. |
| CODEOWNERS | Yok | `* @Serhat-92` (tek bakımcı; inceleme zorunluluğu ruleset ile) |
| Kod tarama | Yok | İsteğe bağlı: CodeQL (Python) |

## 7. Public olmanın getirdiği sorumluluklar

- **Açık bildirimi:**
  - SECURITY.md 72 saat içinde yanıt ve 90 günde düzeltme hedefliyor. Tek bakımcı için
    gerçekçi olabilir, ama bunun için özel bildirim yolunun **açık olması** gerekiyor (bugün
    kapalı).
  - Bir GitHub Security Advisory akışı ve CVE talebi için hazırlık önerilir.
- **Kötüye kullanım (R6):**
  - orbis bir keşif orkestratörü, istismar aracı değil.
  - Kod tabanında varsayılan ret, kapsam kontrolü, onay, `init` kullanım beyanı ve
    müdahaleci işlemlerde güçlü onay var.
  - Public olunca "yetkisiz hedefe nasıl taranır" türü issue'lar gelebilir. Önerilen yanıt
    politikası: davranış kurallarına ve README etik bölümüne atıf, kapatma.
  - **İstismar modülü kabul edilmez** kuralı CONTRIBUTING'e açıkça yazılmalı.
- **Plugin ekosistemi (R7, R13):**
  - "orbis plugin'i" adıyla kötü niyetli paketler yayımlanabilir.
  - README ve rehberdeki "plugin'ler kod çalıştırır" uyarısı var.
  - `verified` kaydı yalnızca bakımcı inceledikten sonra güncelleniyor.
- **Kişisel veri:** commit e-postası (bölüm 1) public.
- **Yük:** issue ve PR moderasyonu, Dependabot PR'ları. Tek bakımcı için ruleset ve şablonlar
  yükü azaltır.

## Karar önerisi

Depo **zaten public**. Önerim, görünürlüğü değiştirmeden aşağıdaki maddeleri kapatmak:

**Acil (bir oturumluk iş):**
1. Private vulnerability reporting'i açın (SECURITY.md'deki vaadi karşılar).
2. `main` için ruleset: PR zorunlu, zorunlu CI kontrolleri, zorla push ve silme yok.
3. Secret scanning + push protection ve Dependabot uyarılarını açın.

**Kısa vadede (v0.6.x):**

4. `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1).
5. Issue şablonları: hata ve özellik; güvenliği özel bildirime yönlendiren `config.yml`.
6. README'ye İngilizce özet ve "pre-alpha" notu.
7. CONTRIBUTING: "istismar modülü kabul edilmez" ve kötüye kullanım politikası.
8. Actions'ları SHA ile sabitleme, `dependabot.yml`, yalnızca squash birleştirme.

**İsteğe bağlı:** SPDX başlıkları, CodeQL, DCO denetimi (uygulama ya da CI), ileriki
commit'lerde noreply e-posta.

**Hazır mı?** Sır ve gerçek adres açısından **evet**. Güvenlik bildirimi ve dal koruması
açısından **hayır**: 1–3 kapanınca "hazır", 4–8 kapanınca "topluluğa açık" demek doğru olur.

Gerekirse depoyu geçici olarak private'a almak bir seçenek. Yıldız ve çatal 0 olduğu için
etkisi düşük; ama özellikle istemediğiniz sürece önerilmez.
