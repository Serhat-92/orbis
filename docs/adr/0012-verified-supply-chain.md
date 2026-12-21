# ADR-012: `verified` tedarik zinciri — dosya özeti sabitleme ve inceleme anında attestation doğrulaması

- **Durum:** Kabul edildi (2026-12-16, Faz 7 kararı). Faz 7 dal 2'de (`faz-7/plugin-hardening`,
  [#56](https://github.com/Serhat-92/orbis/pull/56)) uygulandı. Önerilme: 2026-12-13.
- **İlgili:** ADR-009; `docs/research/plugin-isolation.md` §5.

## Bağlam

`verified` bugün dağıtım adı ve sürümüne bağlı (ADR-009). Aynı sürüm numaralı farklı bir
derleme ya da kurulumdan sonra değiştirilmiş dosyalar fark edilmez (T12). PyPI attestation'ları
(PEP 740, Final; PyPI Kasım 2024'ten beri) yayımlayan kimliği kanıtlar, ama pip kurulumda
doğrulamaz. Proje tek bakımcılı; süreç küçük olmalı.

## Karar

1. `verified.yaml`'da her incelenen sürüm için şunlar tutulur:
   - `wheel_sha256`
   - `files_sha256` (kurulu `.py`/`.yaml` dosyalarının sıralı, birleşik özeti)
   - `publisher` (beklenen depo ve iş akışı kimliği)
2. Yüklemede orbis kurulu dağıtımın dosyalarını özetler ve kayıtla karşılaştırır. Uyuşmazlıkta
   plugin `community` muamelesi görür ve onay yeniden istenir. Ağ gerekmez.
3. Bakımcı, kayda eklemeden önce sürümün PyPI attestation'ını `sigstore`/`pypi-attestations` ile
   doğrular ve `publisher`'ı yazar (elle ya da CI'da; kurulum zamanında değil).
4. Kayıt, kullanıcıya hash sabitli kurulum satırı önerir (`pip install --require-hashes`).
5. orbis'in kendi yayını trusted publishing ve attestation ile yapılır.

## Sonuçlar

- (+) Değiştirilmiş kurulum ve aynı sürüm numaralı farklı derleme yakalanır.
- (+) Yaklaşık bir günlük iş; dış bağımlılık yok.
- (−) İncelenen kodun kendisindeki kötülüğü yakalamaz.
- (−) Geçişli bağımlılıkları kapsamaz (yalnızca doğrudan bağımlılık sürümleri kayda eklenebilir).
- (−) Kurulum zamanı attestation doğrulaması, pip/uv desteğine kadar ertelenir.
