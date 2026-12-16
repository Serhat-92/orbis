# ADR-010: Plugin host — plugin kodu ayrı süreçte, JSON-RPC 2.0 ile

- **Durum:** Önerildi (2026-12-13). **v1.1'e ertelendi (Faz 7 kararı, 2026-12-16)**; v1.0'da
  "host'a hazır" sözleşme (SDK015, Faz 7 dal 2) var. Kabul edilmedi.
- **İlgili:** ADR-003, ADR-008, ADR-009; `docs/research/plugin-isolation.md` §2.2, §3.

## Bağlam

Onaylanan plugin'ler orbis süreciyle aynı süreçte çalışır (§6.5 "Önemli kısıt", T5). Kötü
niyetli bir plugin çekirdeğin bellek içi nesnelerini (kapsam değerlendiricisi, `CommandSpec`)
çalışma anında değiştirebilir; onay ekranındaki argv ile çalışan argv ayrışabilir. Python içinde
Python'u kısıtlamak güvenlik sınırı değildir (PEP 578; deneme s1).

## Karar (önerilen)

1. Harici plugin'lerin (`verified`, `community`, `local`) adaptör ve parser kodu, orbis'in
   başlattığı kalıcı bir **plugin host** sürecinde çalışır (plugin başına bir süreç).
2. Çekirdek ile host arasında stdin/stdout üzerinden, satır başına bir mesaj olan **JSON-RPC 2.0**:
   `describe`, `build`, `explain`, `coverage`, `parse`. Host yalnızca yanıt verir; çekirdeğe
   istek göndermez. Mesaj boyutu ve süre sınırları vardır; zaman aşımında host öldürülür.
3. Host süreç başlatmaz; araç yürütmesi yalnızca `orbis.execution` üzerinden (ADR-003).
4. Çekirdek adaptörleri (`core`) süreç içinde kalır. `orbis plugin dev --in-process` hata
   ayıklama için süreç içi çalışmaya izin verir ve bunu açıkça işaretler.
5. SDK (`BaseAdapter`, `BaseParser`) host içinde çalışır; plugin yazarının kodu değişmez.
   `plugin_api` sürümü değişmez; protokol bir uygulama ayrıntısıdır.

## Sonuçlar

- (+) Kapsam atlatmanın çalışma zamanı biçimi kapanır, çünkü çekirdek yalnızca kendi
  doğruladığı veriyi çalıştırır (ADR-013).
- (+) Çökme ve askıda kalma yalıtılır.
- (+) İşletim sistemi sandbox'ı için zemin oluşur (ADR-011).
- (−) Aynı kullanıcı yetkisiyle çalışan host dosya okuyabilir ve ağa çıkabilir; tek başına
  T5'i çözmez.
- (−) Süreç yönetimi, serileştirme ve hata eşleme kodu gerekir. Maliyet ölçüldü: kalıcı
  süreçte çağrı başına ~0,06 ms, başlatma ~170 ms (deneme s4).

## Değerlendirilen alternatifler

- Python düzeyinde kısıtlama: atlatılabilir (s1).
- Her çağrıda yeni süreç: ~166 ms/çağrı, gereksiz.
- Kapsayıcı: başlatma maliyeti yüksek, daemon/rootless sorunları var, taşınabilirlik zayıf.
