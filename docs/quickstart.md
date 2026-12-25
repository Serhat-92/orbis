# Hızlı başlangıç: yerel laboratuvarda ilk tarama

English: [Quickstart](en/quickstart.md)

Bu sayfa yaklaşık beş dakika sürer. Kendi makinenizde çalışan küçük bir laboratuvarı tarar,
orbis'in bulduklarına bakar ve bir rapor yazarsınız. Önce orbis ve dış araçlar kurulu olmalı:
README'deki [Kurulum](../README.tr.md#kurulum) bölümüne bakın.

Her komutu orbis deposunun kökünden (klonladığınız dizin) çalıştırın. Laboratuvar dosyaları
(`lab/…`) oradadır.

## 1. Laboratuvarı başlat

Laboratuvar birkaç Docker konteyneridir ve yalnızca `127.0.0.1` üzerinde dinler: `18080`
portunda bir web sunucusu, `12222` portunda bir SSH sunucusu.

```bash
lab/gen-certs.sh && docker compose -f lab/docker-compose.yml up -d --wait
```

## 2. Workspace oluştur ve kapsamı belirle

Workspace bir çalışmanın taramalarını, ham çıktılarını ve sonuçlarını tutar. orbis,
tanımladığınız kapsamın dışındaki hiçbir şeyi taramaz.

<!-- guide-walk -->
```bash
orbis init lab --accept-terms                          # workspace + tek seferlik kullanım beyanı
orbis scope add 127.0.0.1 --tests active-discovery,active-web
orbis scope add 12222,18080 --kind port                # yalnızca lab portları
```

`--accept-terms` yetkili kullanım beyanını sormadan kabul eder. Verilmezse orbis bir kez sorar.

## 3. Önce önizle, sonra servis taraması yap

`--dry-run` çalıştırılacak komutu, her parametrenin anlamını ve kapsam kararını gösterir; hiçbir
şey çalışmaz.

<!-- guide-walk -->
```bash
orbis scan services 127.0.0.1 --ports 12222,18080 --dry-run
orbis scan services 127.0.0.1 --ports 12222,18080 --yes
```

`--yes` verilmezse orbis aynı önizlemeyi gösterir ve aracı çalıştırmadan önce onayınızı ister.
`--yes`, müdahaleci testlerde ve `sudo` gerektiğinde onayı hiçbir zaman atlamaz.

## 4. Önerileri izle

Taramadan sonra orbis sonraki adımları önerir; ör. bulduğu web sunucusu için WhatWeb taraması.

<!-- guide-walk -->
```bash
orbis suggest                                          # ör. [1] whatweb → http://127.0.0.1:18080/
orbis suggest run 1 --yes
orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt --yes
```

## 5. Sonuçlara bak ve rapor yaz

<!-- guide-walk -->
```bash
orbis assets show 127.0.0.1                            # tek ağaç; her bilgi kaynağını gösterir
orbis findings list
orbis report generate --format html                    # workspace'in reports/ dizininde tek HTML dosyası
```

Rapordaki her servis, uç nokta ve bulgu; onu üreten taramaya, ham çıktı dosyasına ve o dosyadaki
konumuna bağlanır.

## Aynı akış terminal arayüzünde

Aynısını yalnızca klavyeyle yapabilirsiniz (`n` yeni, `Enter` seçili satırda eylem, `?` tüm
kısayollar):

```bash
orbis tui                      # Scans: n → önizleme → y · Dashboard: öneride Enter · Reports: n
```

## Aynı keşif tek workflow olarak

Workflow birkaç adımı sırayla çalıştırır. FFUF adımı onay ister: `e` evet, `t` bu adımın tümü,
`h` hayır, `s` sonra (Enter hayırdır).

```bash
orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080
```

## Bilmekte yarar var

- Kapsamda port kuralı varken portları açıkça vermeyen bir tarama (ör. `--profile fast`, en
  yaygın 100 port) çalıştırılmadan reddedilir; aynı makinedeki başka servislere dokunamaz.
- İşiniz bitince laboratuvarı durdurun:
  `docker compose -f lab/docker-compose.yml down`.
- Sonraki adım: tüm komutlar ve seçenekler için [CLI başvurusu](cli-reference.md).
