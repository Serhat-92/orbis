"""NSE (Nmap Scripting Engine) sınırı.

NSE betikleri kapsam kararından geçmeyen hostlara bağlanabilir (``external`` kategorisi, ör.
açık vekil denetimi hedef üzerinden dış bir siteye istek yapar), yerel ağa yayın yapabilir
(``broadcast``) ve taramaya yeni hedef ekleyebilir (``newtargets``). Bu yüzden:

- ham argümanda NSE yasaktır: ``--script`` ailesi (tüm yazımlarıyla), ``-sC`` ve ``-A`` (``-A``
  ``-sC``'yi içerir) ve bunların kısa seçenek kümeleri (``-sVC``, ``-nA``);
- yalnızca yerleşik ``deep`` profilindeki sabit ifade çalışır: varsayılan betikler, ``external``
  ve ``broadcast`` olanlar hariç (nmap 7.993'te ``http-open-proxy`` ve ``socks-open-proxy``).

Seçim kullanıcının kurulu nmap'indeki ``script.db``'ye dayanır; elle eklenmiş ya da yanlış
etiketlenmiş bir betiği yakalamaz.
"""

from __future__ import annotations

from collections.abc import Sequence

from orbis.execution.validation import _matches_flag

# deep profilindeki tek NSE seçimi (argv'de tek öğe; shell yok).
NSE_PROFILE_EXPRESSION = "default and not (external or broadcast)"

NSE_LONG_FLAGS = (
    "--script",
    "--script-args",
    "--script-args-file",
    "--script-updatedb",
    "--script-trace",
    "--script-help",
)
NSE_SHORT_FLAGS = ("-sC", "-A")

# Argümansız nmap kısa seçenekleri: kümede A'dan önce gelebilir (-nA, -vA, -6A).
_NO_ARG = frozenset("6AFnRrvVh")


def _short_cluster_enables_nse(token: str, following: str | None) -> bool:
    """``-sC``, ``-sVC``, ``-A``, ``-nA``, ``-s C`` gibi kısa seçenek kümeleri betik taraması
    açar mı? nmap'in kendi ayrıştırmasıyla doğrulandı (``NSE: Loaded … scripts``)."""
    if not token.startswith("-") or token.startswith("--") or len(token) < 2:
        return False
    letters = token[1:]
    for i, c in enumerate(letters):
        if c == "s":  # -s<tarama türleri>; tür harfleri bitişik ya da sonraki öğede
            types = letters[i + 1 :] or (following or "")
            return "C" in types
        if c == "A":
            return True
        if c not in _NO_ARG:
            return False  # değer alan seçenek: kalan harfler onun değeri
    return False


def nse_tokens(args: Sequence[str]) -> list[str]:
    """Betik taraması açan ya da NSE'yi yöneten öğeler (yazım varyantları dahil)."""
    out: list[str] = []
    for i, token in enumerate(args):
        following = args[i + 1] if i + 1 < len(args) else None
        if any(_matches_flag(token, f, True) for f in NSE_LONG_FLAGS) or _short_cluster_enables_nse(
            token, following
        ):
            out.append(token)
    return out
