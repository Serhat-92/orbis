# ADR-004: Önce CLI, sonra TUI

- **Durum:** Kabul edildi (2026-12-05)

## Bağlam

Tek geliştirici, sınırlı kaynak.

## Karar

Faz 1–4 yalnızca CLI. İş mantığı Application Core servislerinde; CLI yalnızca render ve onay alır. TUI Faz 5'te aynı servisler üzerine kurulur.

## Sonuçlar

(+) İş mantığı arayüzden ayrılır. (−) İlk sürümler görsel olarak sade.

## Değerlendirilen alternatifler

Önce TUI, paralel geliştirme.
