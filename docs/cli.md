# CLI: dil, çıktı modları, çıkış kodları

English: [CLI](en/cli.md)

Tüm komutlar ve seçenekler: [CLI başvurusu](cli-reference.md) ([English](en/cli-reference.md)).

## Dil (spec 12.7)

Arayüz Türkçe ve İngilizcedir (`gettext`). Seçim sırası, ilk tanımlı olan kazanır:

1. `ORBIS_LANG` ortam değişkeni (`tr` veya `en`)
2. `orbis config set ui.language en` (veya `ORBIS_UI_LANGUAGE`)
3. Sistem dili (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`; ör. `en_US.UTF-8` → `en`)
4. `tr`

```bash
ORBIS_LANG=en orbis scope check 10.10.10.5
orbis config set ui.language en
```

Çevrilenler: komut ve seçenek yardımları, iletiler, tablo başlıkları, hata açıklamaları
(ne/neden/çözüm), `orbis kb` çıktısı (araç, parametre, hata kodu) ve `doctor` çıktısı. **Çevrilmeyenler:** hata kodları
(`E3002`), durum değerleri (`COMPLETED`, `UNVERIFIED`), kapsam karar nedenleri
(`default-deny`), audit log olay adları, log'lar ve `--json` alan adları (kararlı şema).
Raporlar ve bazı `orbis diff` metinleri şimdilik Türkçedir.

Çeviri katkısı:

```bash
python scripts/i18n.py update    # kaynaktan _() metinlerini çıkar, en.po'yu güncelle
# src/orbis/locale/en/LC_MESSAGES/orbis.po içindeki boş msgstr satırlarını doldurun
python scripts/i18n.py compile   # orbis.mo
python scripts/i18n.py check     # eksik çeviri, f-string, eski .mo (testte de çalışır)
```

Kaynak dil Türkçedir: `_("…")` içindeki Türkçe metin msgid'dir. Değişkenli metinler
`_("{n} tarama").format(n=…)` biçiminde yazılır; `_(f"…")` çevrilemez ve testte reddedilir.

## Çıktı modları (spec 6.3)

| Bayrak | Etki |
|---|---|
| (yok) | İnsan okunur (Rich tablolar, paneller) |
| `--json` | Makine okunur JSON (stdout'a tek belge) |
| `--quiet`, `-q` | Yalnızca hata ve sonuç: stdout'taki insan okunur çıktı susar; hatalar (stderr), `--json` ve çıkış kodu kalır |
| `--no-color` | Renksiz; `NO_COLOR` ortam değişkeniyle aynı. Renk hiçbir zaman tek başına bilgi taşımaz (✔ ⚠ ✖ ve metin) |

## Çıkış kodları

| Kod | Anlam |
|---|---|
| 0 | Başarı |
| 1 | Genel hata (araç başarısız, zaman aşımı, geçersiz workflow dosyası) |
| 2 | Kullanım hatası (geçersiz argüman veya girdi, `E1xxx`) |
| 3 | Kapsam reddi (`E3002`; hiçbir süreç başlamadı) |
| 4 | Kullanıcı iptali (Ctrl+C, tarama ya da workflow sürerken SIGTERM ya da terminalin kapanması, reddedilen onay, iptal edilen workflow) |
| 5 | Araç bulunamadı (`E2001`) |
| 6 | Onay bekliyor: workflow etkileşimsiz modda duraklatıldı (orbis'e özgü) |

0–5 spec 6.3'teki tablodur; 6 spec dışıdır ve betiklerin "bekliyor" durumunu hatadan ayırması
için vardır. Kaynak: `src/orbis/cli/exit_codes.py` (tablo testi: `tests/unit/test_exit_codes.py`).
