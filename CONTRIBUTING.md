# Katkı Rehberi

1. Bir issue açın veya mevcut bir issue'yu üstlenin.
2. Dal açın, değişikliği küçük ve odaklı tutun.
3. `ruff check . && ruff format --check . && mypy && pytest` yeşil olmalı.
4. Yeni parser → fixture + golden dosya zorunlu (`tests/fixtures`, `tests/golden`).
5. Fixture'larda gerçek IP/alan adı yerine belgeleme aralıkları kullanın
   (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com`).
6. Yeni dış süreç çağrısı yalnızca `orbis.execution` üzerinden yapılır (ADR-003).
7. Mimari kararlar `docs/adr/` altında ADR olarak kaydedilir.
8. Commit'ler [Conventional Commits](https://www.conventionalcommits.org/) biçiminde ve DCO
   imzalı olmalı: `git commit -s` (CI'daki `dco` işi PR'daki her commit'i denetler; bot
   commit'leri muaf). PR şablonundaki güvenlik kontrol listesini doldurun.
9. Çıkış kodu, CLI sözleşmesi, workspace şeması veya plugin API'si gibi dışarıdan görünen
   bir değişiklik PR'da ve CHANGELOG'da **kırıcı** olarak işaretlenir.

## Kabul edilmeyen katkılar

orbis yetkili testler için bir **keşif ve orkestrasyon** aracıdır. Aşağıdakiler, plugin olarak
da dahil, kabul edilmez:

- istismar (exploit) modülleri veya bir zafiyeti otomatik olarak sömüren akışlar;
- payload, shellcode veya zararlı yazılım üretimi;
- kalıcılık (persistence), uzaktan kontrol (C2), yanal hareket veya kimlik bilgisi toplama
  özellikleri;
- kapsam denetimini, onayı veya güvenlik uyarılarını atlatmaya yönelik değişiklikler;
- tespit/iz atlatma (log silme, EDR/IDS atlatma) özellikleri.

Bir araç adaptörü bu tür işler yapabilen bir aracı çağırıyorsa, o yetenekleri açan bayraklar
manifestte yasaklanmalı (`forbidden_raw_flags`) ve risk düzeyi dürüstçe beyan edilmelidir.

## Kötüye kullanım içeren issue ve PR'lar

Yetkisiz bir sisteme tarama, istismar ya da bir korumayı atlatma için yardım isteyen issue'lar,
tartışmalar veya PR'lar şu yanıtla kapatılır ve gerekirse kilitlenir:

> orbis yalnızca kendi sistemleriniz, yazılı izinli testler, laboratuvar ve CTF ortamları
> içindir. Bu istek kapsam dışında olduğu için kapatılıyor (README "Sorumlu kullanım",
> CODE_OF_CONDUCT.md).

Tekrarlayan durumlar davranış kurallarının uygulama yönergelerine göre ele alınır. Bir
güvenlik açığı şüphesi ise asla herkese açık issue'da tartışılmaz: [SECURITY.md](SECURITY.md).

## Plugin katkıları

Yeni araç adaptörleri orbis deposuna değil, **ayrı paketler** olarak gelir: çekirdek kaynak
koduna dokunmadan `orbis.sdk` ile yazılır.

- Başlangıç: [docs/plugin-guide](docs/plugin-guide/README.md); şablon: `templates/plugin/`.
- Paket deposunda `orbis plugin test . --verified` ve `pytest` yeşil olmalı.
- `verified` seviyesi için [kabul kriterleri ve başvuru akışı](docs/plugin-guide/10-verified.md);
  başvuru "Plugin verified başvurusu" issue şablonuyla yapılır.
- `orbis.sdk`'da eksik bir şey varsa (ör. yeni bir yardımcı), önce bir issue açın: SDK yüzeyi
  `plugin_api` ile korunur ve yalnızca gerçek ihtiyaçla genişler.
