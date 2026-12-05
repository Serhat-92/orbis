# ADR-006: Workflow tanımlarında kod çalıştırma yok

- **Durum:** Kabul edildi (2026-12-05)

## Bağlam

Workflow dosyaları paylaşılabilir ve güvenilmeyen kaynaklardan gelebilir.

## Karar

eval/exec veya genel amaçlı ifade değerlendirici yok; bildirimsel filtreler ve yol çözümlemeli değişken yerleştirme.

## Sonuçlar

(+) Workflow üzerinden kod çalıştırma sınıfı ortadan kalkar. (−) Karmaşık koşullar için yeni operatör gerekir.

## Değerlendirilen alternatifler

Jinja/Python ifadeleri.
