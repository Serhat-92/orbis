# ADR-009: Plugin güven modeli — seviye kaynaktan, onaysız kod içe aktarılmaz

- **Durum:** Kabul edildi (2026-12-13). ADR-008'in 2. maddesini genişletir.

## Bağlam

ADR-008, harici plugin'lerin `core` ilan edemeyeceğini söylüyordu; ama `verified` beyanı kabul
ediliyor ve kurulu her plugin her açılışta içe aktarılıyordu (kod çalışıyordu). Python
plugin'leri platformla aynı yetkide çalıştığından (T5), "uyarı göstermek" kodu çalıştırdıktan
sonra gelirse anlamsızdır. Tedarik zincirinde (T12) bir paketin yeni sürümü, kullanıcının
bildiği sürümden farklı kod getirebilir.

## Karar

1. Güven seviyesi kaynaktan belirlenir: platform paketi → `core`; orbis ile gelen salt okunur
   kayıtta (dağıtım adı + sürüm) bulunan entry point → `verified`; diğer entry point'ler →
   `community`; `orbis plugin dev` ile kaydedilen dizin → `local`. Manifest beyanı yok sayılır.
2. `verified` ve `community` plugin'lerin kodu, kullanıcı `orbis plugin install <dağıtım>` ile
   onay verene kadar **içe aktarılmaz**. Onay dağıtım adı ve sürümüyle kaydedilir; sürüm
   değişirse yeniden istenir. `orbis plugin revoke` geri alır.
3. `plugin_api` platformdan bağımsız bir tamsayı sürümüdür; uyumsuzluk şemadan önce ve kendi
   koduyla (E2005) bildirilir; kaldırma öncesi kullanımdan kalkma uyarısı verilir.
4. Yükleme hataları plugin başına yalıtılır (E2006, E2007); `SystemExit` dahil hiçbir plugin
   hatası platformu düşürmez.
5. `orbis plugin install` paket indirmez; kurulum kullanıcının paket yöneticisindedir.

## Sonuçlar

(+) Kullanıcı, kodu çalışmadan önce kimin kodu olduğunu ve ne yetkide çalışacağını görür; bir
güncelleme sessizce yeni kod çalıştıramaz. (+) Bir plugin `verified` görünmek için manifestini
değiştiremez. (−) Kurulu plugin'ler güncellemeden sonra "onay bekliyor"a düşer (kırıcı
değişiklik; tek komut). (−) Bu bir sandbox değildir: onaylanan plugin tam yetkilidir; izolasyon
ve imzalama Faz 6 araştırma konusudur.
