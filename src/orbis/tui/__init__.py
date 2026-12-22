"""Textual TUI (spec 6.3, 12.4; Faz 5).

Mimari sınır (``tests/unit/test_tui.py::test_tui_package_only_uses_core_services``): bu
paket yalnızca Application Core servislerini ve Event Bus'ı kullanır; depolama, yürütme,
adaptör, parser katmanlarını, SQLAlchemy'yi veya ``subprocess``'i içe aktarmaz. TUI, CLI'yı
alt süreç olarak çağırmaz.
"""
