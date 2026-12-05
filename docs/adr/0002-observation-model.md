# ADR-002: Gözlem tabanlı veri modeli

- **Durum:** Kabul edildi (2026-12-05)

## Bağlam

Araçlar aynı varlık hakkında örtüşen ve çelişen bilgiler üretir; kanıt korunmalı, parser'lar değişebilmeli, diff güvenilir olmalı.

## Karar

Araç çıktıları önce değişmez Observation kayıtlarına dönüştürülür. Host/Service gözlemlerden türetilir ve EntityObservation ile kaynaklarına bağlanır. Her gözlem `locator` (ham dosya içi konum) ve `parser_id` (sürümlü) taşır.

## Sonuçlar

(+) İzlenebilirlik, Replay, çelişki görünürlüğü. (−) Veri hacmi ve türetme karmaşıklığı.

## Değerlendirilen alternatifler

Doğrudan envanter tablolarına yazma.
