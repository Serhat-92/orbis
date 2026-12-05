# ADR-008: Plugin sözleşmesi ve web araçlarında yönlendirme politikası

- **Durum:** Kabul edildi (2026-12-06)

## Bağlam

Faz 2 ile birden fazla araç ve harici plugin desteği geliyor. Web araçları (ffuf, httpx,
WhatWeb) yönlendirmeleri takip ederek kapsam dışına istek gönderebilir; bazı bayrakları dosya
okur/yazar veya komut çalıştırır (ffuf `-input-cmd`, WhatWeb `--custom-plugin`).

## Karar

1. Harici plugin'ler `aracim.plugins` entry point grubuyla keşfedilir. Entry point
   `(knowledge=..., executable=...)` kabul eden bir çağrılabilir gösterir ve `manifest`
   özelliği doğrulanmış bir `Manifest` olan bir Adapter döndürür. Kimlik çakışması, sözleşme
   ihlali veya uyumsuz `plugin_api` → plugin reddedilir, platform çalışmaya devam eder.
2. Harici plugin `core` güven seviyesi ilan edemez; `community`'ye düşürülür ve kullanıcı
   uyarılır. Plugin'ler platformla aynı süreçte çalışır (gerçek izolasyon Faz 6).
3. Manifestler `forbidden_raw_flags` ile girdi/çıktı dosyası, komut çalıştırma ve yönlendirme
   takibi bayraklarını yasaklar; `raw_flag_style` (getopt | exact) kısa bayrak önek eşleşmesini
   araç başına belirler.
4. Web araçlarında yönlendirme takibi kapalıdır (WhatWeb'e `--follow-redirect=never` eklenir)
   ve ham argümanla açılamaz; kapsam kontrollü takip Faz 3'te.

## Sonuçlar

(+) Yeni araç, çekirdeğe dokunmadan eklenebilir; tehlikeli bayraklar bildirimsel olarak listelenir.
(−) Bazı meşru kullanım senaryoları (yönlendirme takibi) Faz 3'e kadar mümkün değil.
