"""Varlıklar (spec 12.4 taslağı): ağaç host → servis → endpoint ve ayrıntı paneli.

İşaretler: ● kapsam içi, ? kapsam adayı, ⇄ çelişkili gözlem, ⚠ n açık bulgu, son diff'te
NEW / CHANGED / REMOVED / UNVERIFIED. Host seçilince kaynaklar ve zaman çizelgesi gelir.

Ağacın sonunda açık korelasyon Seviye 3 önerileri (≈) listelenir; seçilen önerinin işaretleri
ayrıntı panelinde görünür. Karar CLI'dadır (orbis assets suggestions accept|reject): TUI
birleştirme yapmaz.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Static, Tree

from orbis.core.services.correlation_suggestions import SuggestionView
from orbis.core.services.views import (
    AssetTree,
    EndpointNode,
    HostNode,
    ServiceNode,
    TimelineEntry,
)
from orbis.i18n import _
from orbis.localtime import when
from orbis.tui.fmt import diff_mark, scope_mark, scope_text
from orbis.tui.panes.base import Pane
from orbis.tui.text import plain

if TYPE_CHECKING:
    from orbis.tui.app import OrbisApp


class More:
    """Ağacın sonundaki "daha fazla host" satırı (sayfalama)."""


Node = HostNode | ServiceNode | EndpointNode | SuggestionView | More | str
HOST_PAGE = 200  # büyük workspace'te ağaç sayfa sayfa (Faz 7 dal 6)


@dataclass(frozen=True)
class AssetsData:
    tree: AssetTree
    suggestions: tuple[SuggestionView, ...]


def suggestion_label(v: SuggestionView) -> Text:
    t = Text("≈ ", style="cyan")
    t.append_text(plain(f"{v.short_id} {v.a} ~ {v.b}"))
    return t


def host_label(h: HostNode) -> Text:
    t = plain(h.ip)
    if h.hostnames:
        t.append_text(plain(" (" + ", ".join(h.hostnames) + ")"))
    t.append(" ")
    t.append_text(scope_mark(h.scope_status))
    if h.findings:
        t.append(f" ⚠ {h.findings}", style="yellow")
    t.append_text(diff_mark(h.diff))
    return t


def service_label(s: ServiceNode) -> Text:
    t = plain(f"{s.port}/{s.transport} {s.name}")
    if s.conflicts:
        t.append(" ⇄", style="magenta")
    if s.findings:
        t.append(f" ⚠ {s.findings}", style="yellow")
    t.append_text(diff_mark(s.diff or s.stale))
    return t


def endpoint_label(e: EndpointNode) -> Text:
    t = plain(e.url)
    if e.findings:
        t.append(f" ⚠ {e.findings}", style="yellow")
    t.append_text(diff_mark(e.diff or e.stale))
    return t


class AssetsPane(Pane):
    DEFAULT_CSS = """
    AssetsPane Horizontal { height: 1fr; }
    AssetsPane Tree { width: 2fr; border: round $panel; }
    AssetsPane #detail-box { width: 3fr; border: round $panel; padding: 0 1; }
    AssetsPane #legend { height: 1; color: $text-muted; }
    """

    def compose(self) -> ComposeResult:
        with Horizontal():
            tree: Tree[Node] = Tree(Text(_("Varlıklar")), id="tree")
            tree.show_root = False
            yield tree
            with VerticalScroll(id="detail-box"):
                yield Static(Text(_("Ayrıntı için bir varlık seçin.")), id="detail")
        yield Static(
            Text(_("● kapsam içi  ? kapsam adayı  ⇄ çelişkili gözlem  ⚠ açık bulgu")),
            id="legend",
        )

    page_limit = HOST_PAGE

    def fetch(self) -> AssetsData:
        app = cast("OrbisApp", self.app).bridge.application
        return AssetsData(
            self.views.asset_tree(self.page_limit), tuple(app.correlation_suggestions.list())
        )

    def show(self, full: AssetsData) -> None:
        data = full.tree
        tree = self.query_one("#tree", Tree)
        tree.clear()
        if not data.hosts and not data.candidates:
            tree.root.add_leaf(Text(_("Envanter boş.")), data="")
        for h in data.hosts:
            hn = tree.root.add(host_label(h), data=h, expand=True)
            for s in h.services:
                if not s.endpoints:
                    hn.add_leaf(service_label(s), data=s)
                    continue
                sn = hn.add(service_label(s), data=s, expand=True)
                for e in s.endpoints:
                    sn.add_leaf(endpoint_label(e), data=e)
        rest = data.total_hosts - len(data.hosts)
        if rest > 0:
            tree.root.add_leaf(
                Text(
                    _("… {n} host daha — Enter: sonraki {page}").format(
                        n=rest, page=min(rest, HOST_PAGE)
                    ),
                    style="dim",
                ),
                data=More(),
            )
        # Bir host'un adı olarak zaten görünen aday tekrar listelenmez
        shown = {h.ip for h in data.hosts} | {n for h in data.hosts for n in h.hostnames}
        for value in data.candidates:
            if value not in shown:
                tree.root.add_leaf(plain(value) + Text(" ?", style="yellow"), data=value)
        if full.suggestions:
            group = tree.root.add(
                Text(_("Olası aynı varlıklar (öneri)"), style="bold"),
                data="",
                expand=True,
            )
            for v in full.suggestions:
                group.add_leaf(suggestion_label(v), data=v)
        if data.hosts:  # ilk host'un ayrıntısı hemen görünsün
            self.show_node(data.hosts[0])
        if data.diff_label:
            self.query_one("#legend", Static).update(
                Text(_("● kapsam içi  ? kapsam adayı  ⇄ çelişkili gözlem  ⚠ açık bulgu"))
                + plain("   diff: " + data.diff_label)
            )

    def on_tree_node_selected(self, event: Tree.NodeSelected[Node]) -> None:
        node = event.node.data
        if isinstance(node, More):
            self.page_limit += HOST_PAGE
            self.reload()
            return
        if isinstance(node, ServiceNode) and node.conflicts:
            self.controller.resolve_conflict(node.key)

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted[Node]) -> None:
        if event.node.data is not None:
            self.show_node(event.node.data)

    def show_node(self, node: Node) -> None:
        detail = self.query_one("#detail", Static)
        if isinstance(node, HostNode):
            detail.update(self._host_detail(node, []))
            self.run_worker(
                lambda: self._timeline(node), thread=True, exclusive=True, group="timeline"
            )
        elif isinstance(node, ServiceNode):
            detail.update(self._service_detail(node))
        elif isinstance(node, EndpointNode):
            detail.update(self._endpoint_detail(node))
        elif isinstance(node, SuggestionView):
            detail.update(self._suggestion_detail(node))
        elif isinstance(node, More):
            detail.update(Text(_("Sonraki host'ları yüklemek için Enter.")))
        elif isinstance(node, str) and node:
            detail.update(
                plain(node, "bold")
                + Text("\n")
                + scope_text("candidate")
                + Text("\n\n")
                + Text(_("Kapsam kararı: orbis scope candidates accept|reject <değer>"))
            )

    def _timeline(self, host: HostNode) -> None:
        try:
            entries = self.views.timeline(host.ip)
        except Exception:
            entries = []
        text = self._host_detail(host, entries)
        # DOM sorgusu ana iş parçacığında (eskiden worker iş parçacığında yapılıyordu)
        self.deliver(lambda: self.query_one("#detail", Static).update(text))

    @staticmethod
    def _kv(t: Text, key: str, value: Any) -> None:
        t.append(f"{key}: ", style="bold")
        t.append_text(value if isinstance(value, Text) else plain("—" if value is None else value))
        t.append("\n")

    def _host_detail(self, h: HostNode, timeline: list[TimelineEntry]) -> Text:
        t = plain(h.ip, "bold") + Text("\n")
        self._kv(t, _("Adlar"), ", ".join(h.hostnames) or "—")
        self._kv(t, _("Kapsam"), scope_text(h.scope_status))
        if h.merged_into:
            self._kv(t, _("Birleştirildi"), h.merged_into)
        if h.aliases:
            self._kv(t, _("Takma adlar"), ", ".join(h.aliases))
        t.append("\n")
        t.append(_("Servis") + "\n", style="bold")
        for s in h.services:
            t.append_text(plain(f"  {s.port}/{s.transport:<4} {s.product_version or s.name}"))
            t.append_text(plain(f"   [{s.sources}]", "dim"))
            if s.conflicts:
                t.append(" ⇄", style="magenta")
            t.append("\n")
        t.append("\n")
        t.append(_("Zaman çizelgesi") + "\n", style="bold")
        if not timeline:
            t.append("  …\n", style="dim")
        for e in timeline:
            event = {"first_seen": _("ilk görülme"), "seen": _("görüldü")}.get(e.event, e.event)
            t.append_text(plain(f"  {when(e.at)}  {e.scan} {e.tool:<8} "))
            t.append_text(plain(f"{event:<12} ", "bold" if e.event != "seen" else "dim"))
            t.append_text(plain(e.entity))
            t.append("\n")
        return t

    def _service_detail(self, s: ServiceNode) -> Text:
        t = plain(f"{s.key}", "bold") + Text("\n")
        self._kv(t, _("Servis"), s.name)
        self._kv(t, _("Ürün / Sürüm"), s.product_version)
        self._kv(t, _("Kaynaklar"), s.sources)
        self._kv(t, _("İlk görülme"), when(s.first_seen))
        if s.diff or s.stale:
            self._kv(t, _("Son çalışmada"), s.diff or s.stale)
        if s.findings:
            self._kv(t, _("Açık bulgu"), s.findings)
        for c in s.conflicts:
            t.append("⇄ ", style="magenta")
            t.append_text(plain(c))
            t.append("\n")
        if s.endpoints:
            t.append("\n" + _("Endpoint") + "\n", style="bold")
            for e in s.endpoints:
                t.append_text(plain(f"  {e.status_code or '—'}  {e.url}  {e.title or ''}"))
                t.append("\n")
        return t

    def _endpoint_detail(self, e: EndpointNode) -> Text:
        t = plain(e.url, "bold") + Text("\n")
        self._kv(t, _("Durum kodu"), e.status_code)
        self._kv(t, _("Başlık"), e.title)
        self._kv(t, _("Teknolojiler"), e.technologies)
        if e.diff or e.stale:
            self._kv(t, _("Son çalışmada"), e.diff or e.stale)
        if e.findings:
            self._kv(t, _("Açık bulgu"), e.findings)
        return t

    def _suggestion_detail(self, v: SuggestionView) -> Text:
        t = plain(f"{v.short_id}: {v.a} ~ {v.b}", "bold") + Text("\n")
        self._kv(t, _("Tür"), v.entity_type)
        self._kv(t, _("Güçlü işaret"), v.strong)
        t.append("\n")
        for x in v.signals:
            style = "bold" if x.get("strength") == "strong" else "dim"
            t.append_text(plain(f"  {x.get('strength', ''):<6} {x.get('kind', ''):<9} ", style))
            value = str(x.get("value", ""))
            t.append_text(plain(value if len(value) <= 24 else value[:24] + "…"))
            if x.get("note"):
                t.append_text(plain(f"  ({x['note']})", "dim"))
            t.append("\n")
        t.append("\n")
        t.append_text(
            plain(
                _("Öneri yalnızca bir öneridir; kendiliğinden birleştirilmez. Karar:")
                + f"\n  orbis assets suggestions accept {v.short_id}"
                + f"\n  orbis assets suggestions reject {v.short_id}"
            )
        )
        return t
