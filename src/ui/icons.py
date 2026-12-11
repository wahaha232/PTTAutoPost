"""Vector font icon helpers powered by open-source `qtawesome` (MIT) + RemixIcon (Apache 2.0).

Only uses the `ri.*` font family so PyInstaller can strip all other bundled icon fonts
and keep the portable build increase under 0.5 MB (no QtSvg required).
"""
from __future__ import annotations

from PySide6.QtGui import QIcon

try:
    import qtawesome as _qta
except ImportError:  # pragma: no cover - graceful fallback if qtawesome is absent
    _qta = None


# Semantic icon identifiers (RemixIcon)
NAV_TERMINAL = "ri.terminal-box-line"
NAV_SITES = "ri.server-line"
NAV_DRAFTS = "ri.draft-line"
NAV_SETTINGS = "ri.settings-3-line"

CONNECT = "ri.plug-line"
DISCONNECT = "ri.shut-down-line"
LOGIN = "ri.login-box-line"
ARTICLE_PANEL = "ri.layout-right-2-line"
RELOAD = "ri.refresh-line"

THEME = "ri.contrast-2-line"
DISGUISE = "ri.eye-off-line"
UPDATE = "ri.download-cloud-2-line"

SEARCH = "ri.search-line"
OPEN = "ri.folder-open-line"
DELETE = "ri.delete-bin-line"
ZIP = "ri.download-cloud-2-line"
UPLOAD = "ri.upload-cloud-2-line"
SEND = "ri.send-plane-2-line"
SAVE = "ri.save-3-line"
NEW = "ri.file-add-line"
CLEAR = "ri.eraser-line"
LINK = "ri.link"
IMAGE = "ri.image-line"

INFO = "ri.information-line"
SUCCESS = "ri.checkbox-circle-line"
WARNING = "ri.alert-line"
ERROR = "ri.error-warning-line"

PALETTE = "ri.palette-line"
SHIELD = "ri.shield-check-line"
BROWSER = "ri.global-line"
KEYBOARD = "ri.keyboard-box-line"
MOUSE = "ri.mouse-line"

COLLAPSE = "ri.menu-fold-line"
EXPAND = "ri.menu-unfold-line"
COPY = "ri.file-copy-line"
ADD = "ri.add-line"
NETWORK = "ri.router-line"
DATABASE = "ri.database-2-line"
WINDOW = "ri.window-line"
HEART = "ri.heart-line"
TEST = "ri.radar-line"


def available() -> bool:
    """True when qtawesome is importable."""
    return _qta is not None


def icon(name: str, color: str | None = None, *, color_active: str | None = None,
         color_disabled: str | None = None, scale: float = 1.0) -> QIcon:
    """Return a crisp vector QIcon from RemixIcon, or an empty QIcon on failure."""
    if not name or _qta is None:
        return QIcon()
    opts: dict[str, object] = {}
    if color:
        opts["color"] = color
    if color_active:
        opts["color_active"] = color_active
    if color_disabled:
        opts["color_disabled"] = color_disabled
    if scale != 1.0:
        opts["scale_factor"] = scale
    try:
        return _qta.icon(name, **opts)
    except Exception:
        return QIcon()
