# Araştırma denemeleri (tek kullanımlık)

`docs/research/plugin-isolation.md` raporu için küçük denemeler. **Ürün kodu değildir**:
`src/`'a girmez, CI'a bağlı değildir, testleri yoktur. Hepsi yalnızca yerel makinede ve
**boş bir ağ ad alanında** (`unshare -rn`) çalıştırıldı; hiçbiri lab dışına (ya da lab'a) ağ
trafiği üretmez. Yalnızca loopback ve geçici dizinler kullanılır.

| Dosya | Soru | Sonuç (rapor §2) |
|---|---|---|
| `s1_audit_hook_bypass.py` | Python denetim kancaları (PEP 578) bir plugin'i durdurabilir mi? | Hayır: kanca `open`'ı reddettiğinde `ctypes` ile libc `open/read` aynı dosyayı okur |
| `s2_landlock_child.py` | Landlock ile bir alt süreç dosya ve TCP erişimini kısıtlayabilir mi (yetkisiz)? | Evet: izinsiz dizin okuma `EACCES`, izinsiz TCP `connect` `EACCES`; çalışma dizinine yazma serbest |
| `s3_bwrap_child.sh` | bubblewrap ile ağsız, ev dizini görünmeyen bir alt süreç mümkün mü? | Evet: ev dizini yok, ağ yalnızca kapalı `lo`; araç ve Python çalışır |
| `s4_ipc_overhead.py` | `build()`'i ayrı süreçte JSON-RPC ile çağırmanın maliyeti ne? | Süreç başlatma ~onlarca ms; kalıcı süreçte çağrı başına milisaniyenin altı |

Çalıştırma (örnek):

```bash
unshare -rn python3 docs/research/spikes/s1_audit_hook_bypass.py
unshare -rn sh -c 'ip link set lo up; python3 docs/research/spikes/s2_landlock_child.py'
unshare -rn sh docs/research/spikes/s3_bwrap_child.sh
unshare -rn sh -c 'ip link set lo up; .venv/bin/python docs/research/spikes/s4_ipc_overhead.py'
```
