# Harici katkıcı denemesi: rehberle bir adaptör yazın

English: [Outside contributor trial](en/contributor-trial.md)

> Bu sayfa Faz 6 bitti tanımının ilk maddesini doğrulamak içindir: **"Başka bir geliştirici
> çekirdek kaynak kodunu değiştirmeden yeni bir araç adaptörü geliştirebiliyor (en az bir harici
> katkıyla doğrulanmış)."** orbis'i daha önce görmemiş birine verilir. Görev sırasında orbis
> geliştiricisinden yardım istenmez; takıldığınız her yeri not edin, bu notlar asıl çıktıdır.

## Görev (≈ 2–4 saat)

1. **Temiz bir makinede** (ya da yeni bir kullanıcı hesabında / sanal makinede) Linux,
   Python 3.12+, Docker ve `git` olsun.
2. orbis'i **PyPI'deki sürüm adayından** kurun (kaynak koddan değil):

   ```bash
   python3 -m venv ~/orbis-trial && . ~/orbis-trial/bin/activate
   pip install --pre "orbis-recon==1.0.0rc6"
   orbis --version                     # orbis 1.0.0rc6
   ```

3. Şablon, laboratuvar ve belgeler için depoyu aynı sürümün etiketinden klonlayın ama
   **`src/` altına bakmayın ve dokunmayın**:

   ```bash
   git clone --branch v1.0.0rc6 https://github.com/Serhat-92/orbis orbis-src
   export ORBIS_TEMPLATE="$PWD/orbis-src/templates/plugin"
   ```

   Yalnızca şunları okuyun: [plugin rehberi](plugin-guide/README.md)
   ([English](en/plugin-guide/README.md)), [plugins.md](plugins.md) ([English](en/plugins.md)),
   `templates/plugin/` (şablon).
4. Laboratuvarı başlatın (yalnızca `127.0.0.1` üzerinde dinler; HTTP `127.0.0.1:18080`):

   ```bash
   cd orbis-src && lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait web-static && cd ..
   ```

5. Aşağıdaki araç için **ayrı bir paket** olarak bir orbis adaptörü yazın: şablonu kopyalayın,
   `python rename.py <ad>` ile adlandırın, manifest/adaptör/parser/KB'yi doldurun.
6. Aracın **gerçek** çıktısını yalnızca lab hedefine (`http://127.0.0.1:18080/`) karşı yakalayın,
   fixture olarak ekleyin (rehber §07: belgeleme aralıklarıyla temizleyin) ve
   `orbis plugin test . --update-golden` ile golden üretin.
7. Bitti ölçütü:
   - `orbis plugin test .` **geçer** (tek araç sürümü uyarısı kabul).
   - `orbis plugin install <paket>` sonrası `orbis plugin list` plugin'i `yüklendi` (İngilizce
     arayüzde `loaded`) gösterir.
   - `orbis scan run <id> http://127.0.0.1:18080/` lab'a karşı `COMPLETED` olur ve
     `orbis assets list` / `orbis findings list` bir şey gösterir.
8. Paketinizi bir depo ya da arşiv olarak ve aşağıdaki geri bildirim formunu teslim edin.

**Kurallar:** Lab dışında hiçbir hedefe tarama yapmayın. Çekirdekte bir değişiklik gerekiyor
gibi görünüyorsa durun ve bunu forma yazın; bu da geçerli bir sonuçtur.

## Önerilen araç: `wafw00f`

| Ölçüt | Neden |
|---|---|
| Kurulum kolay | `pip install wafw00f` (Python; Go ya da derleme yok) |
| Yapılandırılmış çıktı | JSON çıktı dosyası (`-o <dosya>.json`, `-f json`). Kayıt başına URL, WAF tespit edildi mi, WAF adı ve üreticisi |
| Lab'a karşı güvenli | Tek bir web hedefine az sayıda istek. Lab nginx'inde WAF yoktur; beklenen sonuç "WAF yok" |
| Çekirdekte yok | Mevcut adaptörlerle çakışmaz; yeni bir gözlem eşlemesi gerekir (teknoloji ya da bulgu) |
| Öğretici kararlar | Risk düzeyi: wafw00f WAF'ı tetiklemek için saldırı benzeri yükler gönderebilir, bu yüzden `active` mi `active-light` mı? Yasak bayraklar: girdi dosyası `-i`, başlık dosyası `-H`, proxy `-p`, çıktı `-o`. Yönlendirme takibi (`-r` ile kapatma) |

Bayrak adlarını ve JSON alanlarını kurduğunuz sürümün `wafw00f -h` çıktısından doğrulayın. Bu
sayfa aracı çalıştırmadan yazıldı; sürüm farkı rehberin ele alması gereken gerçek bir durumdur.

**Alternatif:** `katana` (ProjectDiscovery tarayıcısı; JSONL çıktı, `-d 1` ile sığ tarama). Go
ikili dosyası gerektirir. Dikkat: dış bağlantılara gitmemesi için kapsam/alan sınırı
bayraklarının rehberde nasıl ele alındığını görmek de denemenin parçasıdır.

## Geri bildirim formu

Teslimde bu soruları kısaca yanıtlayın (madde işaretleri yeterli):

1. **Süre:** Toplam kaç saat sürdü? En çok zaman nerede gitti (kurulum, manifest, parser,
   fixture, testler)?
2. **İlk takılma:** İlk nerede durdunuz ve rehberde ne arayıp bulamadınız?
3. **Rehber:** Hangi bölüm yanlış, eksik ya da güncel değildi? (sayfa ve satır)
4. **Şablon:** `rename.py` ve şablon kodu işinizi kolaylaştırdı mı? Neyi silmek ya da
   değiştirmek zorunda kaldınız?
5. **SDK:** `orbis.sdk` dışından bir şeye ihtiyaç duydunuz mu? (Evet ise ne ve neden; SDK003
   bunu reddeder.)
6. **Sözleşme testleri:** Hangi kural (SDK001–SDK015) başarısız oldu, hata mesajı neyi
   düzelteceğinizi açıkça söyledi mi?
7. **Çekirdek:** orbis'in kaynak kodunu değiştirmeniz ya da okumanız gerekti mi? Hangi dosya,
   neden?
8. **Güvenlik:** Onay ekranı ve uyarılar (`orbis plugin install`) anlaşılır mıydı?
9. **Genel:** 1–5 arasında "bir sonraki aracı yazmaya istekli olurum" puanınız ve tek cümlelik
   en önemli öneriniz.

## Durum

**Harici doğrulama bekliyor; deneme açık.** Planlanan süre 2026-12-20 → 2027-01-03 idi. Bakımcı
2026-12-27'de süre dolmadan v1.0.0'ı çıkarma kararı aldı; o güne kadar harici geri bildirim
gelmedi. Bu yüzden Faz 6 bitti tanımının ilk maddesi v1.0.0'da **karşılanmadı** olarak
kayıtlıdır (Faz 7 planı, dal G) ve ancak gerçek bir harici denemeyle kapanır. Gelen geri
bildirimin düzeltmeleri ayrı küçük PR'lar olur. `plugin_api` ve `orbis.sdk` yüzeyi 1.x boyunca
[kararlılık taahhüdü](stability.md) altındadır.

CI'daki rehber yürüyüşü ve iki topluluk adaptörü, çekirdeğe dokunmadan adaptör yazmanın teknik
olarak mümkün olduğunu gösterir. Harici katkının yerini tutmaz.

**Bu sayfanın denetimi (2026-12-26):** adımlar temiz bir ortamda (yeni venv, geçici ev dizini)
PyPI'deki `orbis-recon 1.0.0rc6` ile yürütüldü: kurulum ve `orbis --version`,
`git clone --branch v1.0.0rc6`, şablon kopyalama ve `rename.py`,
`orbis plugin test . --verified` (SDK001–SDK015), şablonun testleri, `orbis plugin install`,
`plugin list` (`yüklendi`), şablonun sahte aracıyla `http://127.0.0.1:18080/` taraması
(`COMPLETED`), `assets show`, `assets list` ve `findings list`. Docker lab (4. adım) rc6 ile
yeniden başlatılmadı: 2026-12-23'te `1.0.0rc4` ile denetlendi (`web-static`
`http://127.0.0.1:18080/`'de yanıt verdi) ve `lab/` o günden beri değişmedi. **Denetlenmedi:**
6. adım, gerçek araç için adaptör ve onunla tarama; denemenin görevi budur. Notlar:
`git clone --branch v1.0.0rc6` "uyarı: refs/tags/v1.0.0rc6 … bir işleme değil!" yazar; imzalı
(açıklamalı) etiketlerde bu normaldir ve doğru commit'e geçilir. Yayından sonraki birkaç dakika
PyPI yeni sürümü henüz listelemeyebilir; bekleyip `pip install`'ı yineleyin. `rename.py` çıktısı
yalnızca Türkçedir.
