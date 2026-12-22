# ADR-013: Çekirdek, plugin çıktısını güvenilmez veri olarak doğrular

- **Durum:** Kabul edildi (2026-12-16, Faz 7 kararı). Faz 7 dal 2'de (`faz-7/plugin-hardening`,
  [#56](https://github.com/Serhat-92/orbis/pull/56)) uygulandı. Önerilme: 2026-12-13.
- **İlgili:** ADR-003, ADR-010; spec §10 (kapsam), T1, T3, T10.

## Bağlam

Kapsam kararı (ScopeDecision) çekirdekte verilir; ama çalıştırılan argv'yi plugin'in
`build()`'i üretir. Bugün sözleşme testleri (SDK006–SDK009) argv'nin biçimini yalnızca
`orbis plugin test` sırasında denetliyor; çalışma anında aynı denetim yok. Bir plugin hatası ya
da kötü niyet, kapsam kararı verilmemiş bir hedefi argv'ye ekleyebilir.

## Karar

Çekirdek, her `CommandSpec`'i ve her gözlem listesini kullanmadan önce yeniden doğrular.

1. **`argv[0]`:** çekirdeğin çözdüğü çalıştırılabilir dosya (manifest `tool.executable` ya da
   kullanıcı ayarı).
2. **Hedefler:** `targets`, kapsam kararı verilen hedeflerin alt kümesi olmalı. Argv'de hedef
   değerleri yalnızca `--` sonrasında ya da `target_flag` değeri olarak görünür. Kapsamdaki
   hedeflerin dışında URL/IP/ad benzeri bir değer argv'de yer alıyorsa ve bilinen bir seçeneğin
   değeri değilse reddedilir.
3. **Bayraklar ve risk:** yasak bayrak denetimi çekirdekte tekrarlanır. `risk` ve `test_type`,
   çekirdeğin manifestten hesapladığından düşük olamaz.
4. **Ortam ve yollar:** `env_overrides` anahtarları izinli bir küme dışındaysa reddedilir. Çıktı
   yolları çalışma dizini dışındaysa reddedilir.
5. **Gözlemler:** tür bilinen kümede olmalı; nitelik şeması, alan uzunluğu ve kayıt sayısı
   sınırlıdır (T3).

## Sonuçlar

- (+) Dürüst plugin hatası kapsam dışına çıkamaz.
- (+) ADR-010 ile birlikte kötü niyetli plugin de çıkamaz.
- (+) Kapsamın "tek kapı" güvencesi plugin'den bağımsız hâle gelir.
- (−) Süreç içi bugünkü modelde kötü niyetli plugin doğrulamayı da değiştirebilir; tam etki
  ADR-010 ile gelir.
- (−) Araca özgü seçenek değerlerinin anlamı genel kurallarla tam doğrulanamaz.
