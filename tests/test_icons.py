from pathlib import Path

import pytest

from rulecanon import gui

GUI_AVAILABLE = gui.tk is not None

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def test_gui_icons_match_logo_source() -> None:
    assert (ASSETS / "logo.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert (ASSETS / "icon.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert (ASSETS / "icon.icns").read_bytes()[:4] == b"icns"
    bundled = ROOT / "src/rulecanon/assets/logo.png"
    assert bundled.read_bytes() == (ASSETS / "logo.png").read_bytes()
    if GUI_AVAILABLE:
        assert gui.icon_bytes() == (ASSETS / "logo.png").read_bytes()
    else:
        pytest.skip("Tkinter is unavailable in this Python interpreter")
