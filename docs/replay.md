# Replay Mode

Replay, bir taramanın **saklanan ham çıktısını** hedefe yeniden gitmeden, yeni (ya da aynı)
bir parser sürümüyle yeniden ayrıştırır (spec 5.9). Yeni gözlemler ayrı saklanır; envanter siz
`apply` demeden değişmez. Ağ kullanılmaz, süreç başlatılmaz.

```bash
orbis replay 0004                          # taramanın kendi parser'ıyla (ör. bir düzeltmeden sonra)
orbis replay 0004 --parser nmap_xml@2      # başka bir parser sürümüyle
orbis replay diff 0004 [P-0001] [--json]   # etkin ↔ replay: eklenen (+), kaybolan (−), değişen (~)
orbis replay apply 0004 P-0001 [--yes]     # onaylı: replay gözlemleri etkin olur
orbis replay list [0004]
```

## Garantiler

1. **Ham çıktı doğrulanır.** Taramanın birincil kanıtının SHA-256'sı kayıtla karşılaştırılır.
   Dosya yoksa, workspace dışına işaret ediyorsa ya da özeti uyuşmuyorsa replay reddedilir
   (`E6003`); doğrulanamayan çıktıdan gözlem üretilmez.
2. **Parser sürümleri birlikte yaşar.** Parser kaydı `kimlik@sürüm` tutar. Bir parser'ın yeni
   sürümü geldiğinde eski sürüm en az bir küçük orbis sürümü boyunca kayıtta kalır. Plugin
   parser'ları için de aynı kural geçerlidir ([plugins.md](plugins.md)).
3. **`ParseContext` taramanın kaydından yeniden kurulur.** Gerekli alanlar:
   - taramanın kısa kimliği (`scans.short_id`);
   - araç sürümü (`scans.tool_version`, yoksa `null`);
   - hedefler (`scans.targets`; parser'ın hedef ipucu).
   IP sabitlemeli web taramalarında `scans/<kimlik>/command.json`'daki `url_pins` da gerekir. Bu
   alan Faz 7'den önceki kayıtlarda yoktur; replay bunu uyarı olarak yazar.
4. **Karşılaştırma anahtarı** `(type, subject_key)`; nitelikler gözlemin `as_dict()` biçimindeki
   `attributes`'tır. Aynı anahtar birden çok kez geçerse nitelikler ayrıştırma sırasıyla
   birleştirilir. Platformun ürettiği gözlemler (IP sabitlemedeki çözücü yanıtı,
   `orbis-resolver@1`) karşılaştırmaya girmez.

Parser çıktısı, normal taramadaki gibi güvenilmez veri olarak doğrulanır (ADR-013): bilinmeyen
tür, eksik zorunlu nitelik ya da sınırı aşan gözlemler atılır ve replay `PARTIAL` olur.

## `apply`

- Replay gözlemleri taramanın **etkin** gözlemleri olur; envanter onlardan yeniden türetilir.
  Ardından kapsam, korelasyon ve bulgular, bir taramadan sonraki gibi yenilenir.
- Önceki gözlemler **silinmez**: aynı replay kimliğine taşınır. `replay diff` uygulanmış bir
  replay'de de aynı farkı gösterir (eski ↔ etkin).
- **Sınır:** yalnızca eski gözlemlerde olan varlıklar (ör. yeni parser'ın artık üretmediği bir
  servis) envanterden silinmez; o taramadaki kaynakları kalkar. Envanter türetmesi artımlıdır;
  silme ayrı bir karar ister.
- Bir replay yalnızca bir kez uygulanır.

## Saklama

Göç `0008` (workspace şeması 8): `replays` tablosu ve `observations.replay_id`. `replay_id` dolu
satırlar envanter, bulgu, tarama diff'i ve rapor sorgularına girmez.
