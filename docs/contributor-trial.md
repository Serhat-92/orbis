# Harici katkıcı denemesi: rehberle bir adaptör yazın

> Bu sayfa Faz 6 bitti tanımının ilk maddesini doğrulamak içindir: **"Başka bir geliştirici
> çekirdek kaynak kodunu değiştirmeden yeni bir araç adaptörü geliştirebiliyor (en az bir harici
> katkıyla doğrulanmış)."** orbis'i daha önce görmemiş birine verilir. Görev sırasında orbis
> geliştiricisinden yardım istenmez; takıldığınız her yeri not edin, bu notlar asıl çıktıdır.

## Görev (≈ 2–4 saat)

1. **Temiz bir makinede** (ya da yeni bir kullanıcı hesabında / sanal makinede) Python 3.12+,
   Docker ve `git` olsun. orbis deposunu klonlayın ama **`src/` altına bakmayın ve
   dokunmayın**. Yalnızca şunları okuyun:
   - [docs/plugin-guide/](plugin-guide/README.md) (rehber)
   - [docs/plugins.md](plugins.md) (plugin komutları ve SDK tablosu)
   - `templates/plugin/` (şablon)
2. orbis'i kurun (`pip install -e .` ya da `uv sync`) ve laboratuvarı başlatın:
   `lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d web-static` (HTTP `127.0.0.1:18080`).
3. Aşağıdaki araç için **ayrı bir paket** olarak bir orbis adaptörü yazın: şablonu kopyalayın,
   `python rename.py <ad>` ile adlandırın, manifest/adaptör/parser/KB'yi doldurun.
4. Aracın **gerçek** çıktısını yalnızca lab hedefine (`http://127.0.0.1:18080/`) karşı yakalayın,
   fixture olarak ekleyin (rehber §07: belgeleme aralıklarıyla temizleyin) ve
   `orbis plugin test . --update-golden` ile golden üretin.
5. Bitti ölçütü:
   - `orbis plugin test .` **geçer** (tek araç sürümü uyarısı kabul).
   - `orbis plugin install <paket>` sonrası `orbis plugin list` plugin'i `yüklendi` gösterir.
   - `orbis scan run <id> http://127.0.0.1:18080/` lab'a karşı `COMPLETED` olur ve
     `orbis assets list` / `orbis findings list` bir şey gösterir.
6. Paketinizi bir depo ya da arşiv olarak ve aşağıdaki geri bildirim formunu teslim edin.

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

**Harici doğrulama bekliyor.** Bu deneme yapılıp geri bildirim gelene kadar Faz 6 bitti
tanımının ilk maddesi "kısmen" kabul edilir. CI'daki rehber yürüyüşü ve iki topluluk adaptörü,
çekirdeğe dokunmadan adaptör yazmanın teknik olarak mümkün olduğunu gösterir. Harici katkının
yerini tutmaz.
