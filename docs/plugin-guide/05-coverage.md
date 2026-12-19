# 05 — Coverage

English: [05-coverage](../en/plugin-guide/05-coverage.md)

Coverage, "ne kontrol edildi" sorusunun cevabıdır: bulgu çıkmaması ile kontrol yapılmamış
olması aynı şey değildir. Manifestte beyan edin:

```yaml
coverage:
  - check: web_tech
```

`BaseAdapter.coverage()` her hedef ve her kural için bir talep üretir; alan (`domain`) profil
bayraklarından türetilir (`args:-rate 10`). Daha kesin bir alanınız varsa (ör. taranan port
aralığı) `coverage_domain()`'i geçersiz kılın. Coverage beyanı olmayan veya bir hedefi talepsiz
bırakan plugin SDK010'da reddedilir.

Parser'ınızda yanıt vermeyen hedefleri uydurma gözlemlere çevirmeyin. Çekirdek adaptörler
yanıtsız hedefin talebini `failed` olarak işaretleyebilir (`assess_coverage`); bu kanca henüz
`orbis.sdk`'nın kararlı yüzeyinde **değildir**. Topluluk adaptörlerinde gerekirse
`plugin_api` 1 içinde geriye uyumlu biçimde eklenecek.
