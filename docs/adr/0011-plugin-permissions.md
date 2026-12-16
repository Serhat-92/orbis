# ADR-011: Plugin izinleri — bildirimsel manifest; Linux'ta uygulanır, diğer sistemlerde gösterilir

- **Durum:** Önerildi (2026-12-13). **v1.1'e ertelendi (Faz 7 kararı, 2026-12-16)**; v1.0'da
  "host'a hazır" sözleşme (SDK015, Faz 7 dal 2) var. Kabul edilmedi.
- **İlgili:** ADR-010; `docs/research/plugin-isolation.md` §2.3, §4.

## Bağlam

T5 önlemi "plugin'lerin manifestinde istediği izinlerin gösterilmesi" diyor, ama bugün izin
alanı yok. `build()`/`parse()` dosya, ağ ya da alt süreç gerektirmez (SDK005; parser yalnızca
ham çıktıyı okur). Linux'ta yetkisiz kısıtlama mümkün: Landlock (dosya; TCP ABI 4+) ve ağ ad
alanı (s2, s3). macOS'ta `sandbox-exec` belgesiz ve kullanımdan kalkmış; Windows AppContainer
zahmetli.

## Karar (önerilen)

1. Manifestte, varsayılanı "hiçbir şey" olan bir bölüm:
   `permissions: {network: none|[host:port], read: [package, …], write: [], env: [], subprocess: false}`.
2. **Linux:** plugin host (ADR-010) başlarken bu izinlerden bir Landlock kural kümesi kurulur.
   `network: none` ise ağ ad alanında, kullanılabiliyorsa bubblewrap ile çalışır. `subprocess:
   false` ise seccomp `execve` yasağı uygulanır. Landlock ABI'si yetersizse uygulanamayan kısım
   raporlanır.
3. **macOS/Windows:** izinler uygulanmaz. `plugin install`, `plugin list` ve önizleme bunu
   "bildirimsel — bu sistemde uygulanmıyor" diye gösterir. `env` her yerde uygulanır: host
   yalnızca izinli ortam değişkenleriyle başlatılır.
4. `orbis plugin install` istenen izinleri onaydan önce gösterir. İzinler sürümle birlikte
   değişirse yeniden onay istenir (ADR-009).

## Sonuçlar

- (+) Dosya hırsızlığı, kalıcılık ve ağ sızdırması Linux'ta sınırlanır.
- (+) Kullanıcı ne istendiğini görür.
- (−) İki platformda yalnızca bilgi verir.
- (−) Landlock'ta host bazlı ağ kısıtı yoktur (yalnızca port); UDP kuralları yeni ABI'lerde.
- (−) Kural kümesi, Python yorumlayıcısının ve paketlerinin dizinlerini okuma iznini kapsamalı;
  bu bir bakım ayrıntısıdır.
