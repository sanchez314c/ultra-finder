"""Theme engine — color token registry, QPalette builder, and QSS generator.

All themes share the neo-noir-glass structural foundation (frameless window,
rounded container, glass borders) but swap color palettes. Each theme is
defined as a dict of color tokens. The engine generates both QPalette and
QSS from these tokens.

Supported themes:
  neo-noir-glass  — Electric blue accent on void-dark (default, Neo-Noir Glass Monitor)
  dracula         — Purple accent on Dracula dark
  nord            — Frost blue on Polar Night
  gruvbox-dark    — Orange accent on warm dark
  solarized-dark  — Cyan accent on base03 dark
  monokai-pro     — Green/yellow on warm charcoal
  one-dark        — Blue accent on Atom dark
  catppuccin      — Mauve accent on Mocha base
  tokyo-night     — Blue accent on storm dark
"""

import re

from PyQt6.QtGui import QColor, QPalette

# ─── Theme Color Token Registry ───────────────────────────────────────

THEME_REGISTRY: dict[str, dict] = {
    "neo-noir-glass": {
        "name": "Neo-Noir Glass",
        "dark": True,
        # Backgrounds (darkest → lightest) — void-dark palette per Neo-Noir Glass Monitor spec
        "bg_void": "#080a0f",
        "bg_surface": "#0e1018",
        "bg_card": "#12151e",
        "bg_tertiary": "#161922",
        "bg_sidebar": "#0b0d14",
        "bg_alt_row": "#101319",
        # Text
        "text_primary": "#e2e8f0",
        "text_secondary": "#94a3b8",
        "text_muted": "#546880",
        "text_dim": "#3a4a5c",
        "text_bright": "#f8fafc",
        # Accent — electric blue per Neo-Noir Glass Monitor design system
        "accent": "#00d4ff",
        "accent_hover": "#00b8e0",
        "accent_rgb": "0, 212, 255",
        # Extended accent tokens for glow/focus effects (neo-noir only)
        "accent_glow": "rgba(0, 212, 255, 0.18)",
        "accent_glow_strong": "rgba(0, 212, 255, 0.35)",
        "accent_subtle": "rgba(0, 212, 255, 0.08)",
        # Borders
        "border_subtle": "#1a2030",
        "border_glass": "rgba(255, 255, 255, 0.06)",
        "border_hover": "rgba(255, 255, 255, 0.10)",
        # Status — neon green glow dot
        "status_dot": "#00ff87",
        # Danger
        "danger": "#ff4466",
        # Scrollbar
        "scrollbar_rest": "rgba(0, 212, 255, 0.12)",
        "scrollbar_hover": "rgba(0, 212, 255, 0.30)",
        # Container paint colors (RoundedContainer gradient)
        "container_top": "#090b12",
        "container_bottom": "#0d1018",
        # Glass composite tokens — enhanced for Neo-Noir Glass Monitor
        "glass_alpha": 242,
        "glass_noise_opacity": 0.018,
        "glass_vignette_opacity": 0.08,
        "glass_highlight_opacity": 0.16,
        "glass_inner_shadow_opacity": 0.10,
    },
    "dracula": {
        "name": "Dracula",
        "dark": True,
        "bg_void": "#1e1f29",
        "bg_surface": "#282a36",
        "bg_card": "#2d303e",
        "bg_tertiary": "#343746",
        "bg_sidebar": "#21222c",
        "bg_alt_row": "#2a2c38",
        "text_primary": "#f8f8f2",
        "text_secondary": "#bfbfbf",
        "text_muted": "#6272a4",
        "text_dim": "#4d5778",
        "text_bright": "#ffffff",
        "accent": "#bd93f9",
        "accent_hover": "#a87bf0",
        "accent_rgb": "189, 147, 249",
        "border_subtle": "#343746",
        "border_glass": "rgba(255, 255, 255, 0.06)",
        "border_hover": "rgba(255, 255, 255, 0.10)",
        "status_dot": "#50fa7b",
        "danger": "#ff5555",
        "scrollbar_rest": "rgba(68, 71, 90, 0.5)",
        "scrollbar_hover": "#6272a4",
        "container_top": "#1e1f29",
        "container_bottom": "#21222c",
        # Glass composite tokens
        "glass_alpha": 238,
        "glass_noise_opacity": 0.02,
        "glass_vignette_opacity": 0.05,
        "glass_highlight_opacity": 0.11,
        "glass_inner_shadow_opacity": 0.07,
    },
    "nord": {
        "name": "Nord",
        "dark": True,
        "bg_void": "#242933",
        "bg_surface": "#2e3440",
        "bg_card": "#3b4252",
        "bg_tertiary": "#434c5e",
        "bg_sidebar": "#2a2f3b",
        "bg_alt_row": "#313845",
        "text_primary": "#eceff4",
        "text_secondary": "#d8dee9",
        "text_muted": "#7b88a1",
        "text_dim": "#5a6478",
        "text_bright": "#ffffff",
        "accent": "#88c0d0",
        "accent_hover": "#6eb3c4",
        "accent_rgb": "136, 192, 208",
        "border_subtle": "#3b4252",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#a3be8c",
        "danger": "#bf616a",
        "scrollbar_rest": "rgba(67, 76, 94, 0.5)",
        "scrollbar_hover": "#5e6a82",
        "container_top": "#262c36",
        "container_bottom": "#2c3340",
        # Glass composite tokens
        "glass_alpha": 240,
        "glass_noise_opacity": 0.02,
        "glass_vignette_opacity": 0.05,
        "glass_highlight_opacity": 0.10,
        "glass_inner_shadow_opacity": 0.07,
    },
    "gruvbox-dark": {
        "name": "Gruvbox Dark",
        "dark": True,
        "bg_void": "#1d2021",
        "bg_surface": "#282828",
        "bg_card": "#32302f",
        "bg_tertiary": "#3c3836",
        "bg_sidebar": "#1d2021",
        "bg_alt_row": "#2c2a29",
        "text_primary": "#ebdbb2",
        "text_secondary": "#d5c4a1",
        "text_muted": "#928374",
        "text_dim": "#665c54",
        "text_bright": "#fbf1c7",
        "accent": "#fe8019",
        "accent_hover": "#d65d0e",
        "accent_rgb": "254, 128, 25",
        "border_subtle": "#3c3836",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#b8bb26",
        "danger": "#fb4934",
        "scrollbar_rest": "rgba(80, 73, 69, 0.5)",
        "scrollbar_hover": "#665c54",
        "container_top": "#1d2021",
        "container_bottom": "#222120",
        # Glass composite tokens
        "glass_alpha": 238,
        "glass_noise_opacity": 0.025,
        "glass_vignette_opacity": 0.06,
        "glass_highlight_opacity": 0.11,
        "glass_inner_shadow_opacity": 0.08,
    },
    "solarized-dark": {
        "name": "Solarized Dark",
        "dark": True,
        "bg_void": "#001e26",
        "bg_surface": "#002b36",
        "bg_card": "#073642",
        "bg_tertiary": "#0a3f4e",
        "bg_sidebar": "#002028",
        "bg_alt_row": "#003340",
        "text_primary": "#93a1a1",
        "text_secondary": "#839496",
        "text_muted": "#657b83",
        "text_dim": "#586e75",
        "text_bright": "#fdf6e3",
        "accent": "#2aa198",
        "accent_hover": "#1a8a82",
        "accent_rgb": "42, 161, 152",
        "border_subtle": "#073642",
        "border_glass": "rgba(255, 255, 255, 0.04)",
        "border_hover": "rgba(255, 255, 255, 0.07)",
        "status_dot": "#859900",
        "danger": "#dc322f",
        "scrollbar_rest": "rgba(7, 54, 66, 0.6)",
        "scrollbar_hover": "#586e75",
        "container_top": "#001e26",
        "container_bottom": "#002630",
        # Glass composite tokens
        "glass_alpha": 236,
        "glass_noise_opacity": 0.02,
        "glass_vignette_opacity": 0.06,
        "glass_highlight_opacity": 0.10,
        "glass_inner_shadow_opacity": 0.07,
    },
    "monokai-pro": {
        "name": "Monokai Pro",
        "dark": True,
        "bg_void": "#19181a",
        "bg_surface": "#2d2a2e",
        "bg_card": "#363339",
        "bg_tertiary": "#403e41",
        "bg_sidebar": "#221f22",
        "bg_alt_row": "#302d31",
        "text_primary": "#fcfcfa",
        "text_secondary": "#c1c0c0",
        "text_muted": "#939293",
        "text_dim": "#727072",
        "text_bright": "#ffffff",
        "accent": "#a9dc76",
        "accent_hover": "#8bc34a",
        "accent_rgb": "169, 220, 118",
        "border_subtle": "#403e41",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#a9dc76",
        "danger": "#ff6188",
        "scrollbar_rest": "rgba(64, 62, 65, 0.5)",
        "scrollbar_hover": "#727072",
        "container_top": "#19181a",
        "container_bottom": "#1e1d1f",
        # Glass composite tokens
        "glass_alpha": 237,
        "glass_noise_opacity": 0.025,
        "glass_vignette_opacity": 0.06,
        "glass_highlight_opacity": 0.12,
        "glass_inner_shadow_opacity": 0.08,
    },
    "one-dark": {
        "name": "One Dark",
        "dark": True,
        "bg_void": "#1b1d23",
        "bg_surface": "#282c34",
        "bg_card": "#2c313c",
        "bg_tertiary": "#333842",
        "bg_sidebar": "#21252b",
        "bg_alt_row": "#2a2e36",
        "text_primary": "#abb2bf",
        "text_secondary": "#9da5b4",
        "text_muted": "#636d83",
        "text_dim": "#4b5263",
        "text_bright": "#e6e6e6",
        "accent": "#61afef",
        "accent_hover": "#4d99d6",
        "accent_rgb": "97, 175, 239",
        "border_subtle": "#333842",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#98c379",
        "danger": "#e06c75",
        "scrollbar_rest": "rgba(51, 56, 66, 0.5)",
        "scrollbar_hover": "#636d83",
        "container_top": "#1b1d23",
        "container_bottom": "#1f222a",
        # Glass composite tokens
        "glass_alpha": 239,
        "glass_noise_opacity": 0.02,
        "glass_vignette_opacity": 0.05,
        "glass_highlight_opacity": 0.11,
        "glass_inner_shadow_opacity": 0.07,
    },
    "catppuccin": {
        "name": "Catppuccin Mocha",
        "dark": True,
        "bg_void": "#11111b",
        "bg_surface": "#1e1e2e",
        "bg_card": "#24243b",
        "bg_tertiary": "#313244",
        "bg_sidebar": "#181825",
        "bg_alt_row": "#212135",
        "text_primary": "#cdd6f4",
        "text_secondary": "#bac2de",
        "text_muted": "#7f849c",
        "text_dim": "#585b70",
        "text_bright": "#ffffff",
        "accent": "#cba6f7",
        "accent_hover": "#b48bef",
        "accent_rgb": "203, 166, 247",
        "border_subtle": "#313244",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#a6e3a1",
        "danger": "#f38ba8",
        "scrollbar_rest": "rgba(49, 50, 68, 0.5)",
        "scrollbar_hover": "#585b70",
        "container_top": "#11111b",
        "container_bottom": "#161622",
        # Glass composite tokens
        "glass_alpha": 236,
        "glass_noise_opacity": 0.025,
        "glass_vignette_opacity": 0.06,
        "glass_highlight_opacity": 0.13,
        "glass_inner_shadow_opacity": 0.08,
    },
    "tokyo-night": {
        "name": "Tokyo Night",
        "dark": True,
        "bg_void": "#16161e",
        "bg_surface": "#1a1b26",
        "bg_card": "#1f2335",
        "bg_tertiary": "#24283b",
        "bg_sidebar": "#16161e",
        "bg_alt_row": "#1d1e2c",
        "text_primary": "#c0caf5",
        "text_secondary": "#a9b1d6",
        "text_muted": "#565f89",
        "text_dim": "#3b4261",
        "text_bright": "#e0e6ff",
        "accent": "#7aa2f7",
        "accent_hover": "#5d8bef",
        "accent_rgb": "122, 162, 247",
        "border_subtle": "#24283b",
        "border_glass": "rgba(255, 255, 255, 0.05)",
        "border_hover": "rgba(255, 255, 255, 0.08)",
        "status_dot": "#9ece6a",
        "danger": "#f7768e",
        "scrollbar_rest": "rgba(36, 40, 59, 0.5)",
        "scrollbar_hover": "#565f89",
        "container_top": "#16161e",
        "container_bottom": "#191b25",
        # Glass composite tokens
        "glass_alpha": 237,
        "glass_noise_opacity": 0.02,
        "glass_vignette_opacity": 0.06,
        "glass_highlight_opacity": 0.14,
        "glass_inner_shadow_opacity": 0.09,
    },
}


def get_theme_names() -> list[str]:
    """Return sorted list of available theme names."""
    return list(THEME_REGISTRY.keys())


def get_theme_display_names() -> list[tuple[str, str]]:
    """Return list of (theme_id, display_name) tuples."""
    return [(k, v["name"]) for k, v in THEME_REGISTRY.items()]


def is_dark_theme(theme: str) -> bool:
    """Check if a theme is a dark theme (needs QPalette)."""
    if theme in THEME_REGISTRY:
        return THEME_REGISTRY[theme].get("dark", False)
    return theme in ("dark", "neo-noir-glass")


def build_palette(theme: str) -> QPalette | None:
    """Build a QPalette from theme color tokens. Returns None for light themes."""
    tokens = THEME_REGISTRY.get(theme)
    if not tokens or not tokens.get("dark"):
        return None

    palette = QPalette()

    bg_void = QColor(tokens["bg_void"])
    bg_surface = QColor(tokens["bg_surface"])
    bg_card = QColor(tokens["bg_card"])
    bg_tertiary = QColor(tokens["bg_tertiary"])
    text_primary = QColor(tokens["text_primary"])
    text_muted = QColor(tokens["text_muted"])
    text_dim = QColor(tokens["text_dim"])
    text_bright = QColor(tokens["text_bright"])
    accent = QColor(tokens["accent"])
    r, g, b = accent.red(), accent.green(), accent.blue()
    accent_dim = QColor(r, g, b, 65)  # ~25% alpha
    border = QColor(tokens["border_subtle"])

    # Window/base backgrounds
    palette.setColor(QPalette.ColorRole.Window, bg_surface)
    palette.setColor(QPalette.ColorRole.WindowText, text_primary)
    palette.setColor(QPalette.ColorRole.Base, bg_surface)
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens["bg_alt_row"]))
    palette.setColor(QPalette.ColorRole.Text, text_primary)
    palette.setColor(QPalette.ColorRole.BrightText, text_bright)

    # Buttons
    palette.setColor(QPalette.ColorRole.Button, bg_tertiary)
    palette.setColor(QPalette.ColorRole.ButtonText, text_primary)

    # Tooltips
    palette.setColor(QPalette.ColorRole.ToolTipBase, bg_card)
    palette.setColor(QPalette.ColorRole.ToolTipText, text_primary)

    # Highlights (selection)
    palette.setColor(QPalette.ColorRole.Highlight, accent_dim)
    palette.setColor(QPalette.ColorRole.HighlightedText, accent)

    # Links
    palette.setColor(QPalette.ColorRole.Link, accent)
    accent_hover = QColor(tokens["accent_hover"])
    palette.setColor(QPalette.ColorRole.LinkVisited, accent_hover)

    # Placeholder text
    palette.setColor(QPalette.ColorRole.PlaceholderText, text_dim)

    # Mid tones
    palette.setColor(QPalette.ColorRole.Mid, border)
    palette.setColor(QPalette.ColorRole.Dark, bg_void)
    midlight = QColor(bg_card)
    midlight = midlight.lighter(108)
    palette.setColor(QPalette.ColorRole.Midlight, midlight)
    palette.setColor(QPalette.ColorRole.Shadow, QColor(0, 0, 0, 200))
    light = QColor(bg_tertiary)
    light = light.lighter(115)
    palette.setColor(QPalette.ColorRole.Light, light)

    # Disabled state
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, text_dim)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, text_dim)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, text_dim)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, text_muted)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, bg_void)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Window, bg_void)

    return palette


def generate_qss(theme: str, font_scale: float = 1.0) -> str:
    """Generate full QSS stylesheet from theme color tokens.

    All themes share the neo-noir-glass structural foundation
    (frameless window, rounded container, glass borders) with
    theme-specific color substitution.

    font_scale multiplies every px font size in the output — this is how
    zoom works: the stylesheet owns typography (px sizes on every widget),
    so application-font changes alone have no visible effect.
    """
    tokens = THEME_REGISTRY.get(theme)
    if not tokens:
        return ""

    t = tokens  # shorthand
    ar = t["accent_rgb"]  # e.g. "20, 184, 166"

    # Extract danger RGB components for rgba usage
    dc = QColor(t["danger"])
    danger_rgb = f"{dc.red()}, {dc.green()}, {dc.blue()}"

    # Extract bg_void RGB for about dialog overlay
    vc = QColor(t["bg_void"])
    void_rgb = f"{vc.red()}, {vc.green()}, {vc.blue()}"

    # Optional extended tokens — fall back gracefully for themes that don't define them
    accent_subtle = t.get("accent_subtle", f"rgba({ar}, 0.07)")

    qss = f"""/* UltraFinder — {t["name"]} Theme
   Auto-generated by theme engine from color tokens.
   Structural foundation: Neo-Noir Glass Monitor frameless design. */

/* ===== Global ===== */
QMainWindow {{
    background: transparent;
}}

QWidget {{
    font-family: "Inter", -apple-system, "SF Pro Display", "Ubuntu", "Cantarell", sans-serif;
    font-size: 13px;
    color: {t["text_primary"]};
    selection-background-color: rgba({ar}, 0.28);
    selection-color: {t["text_bright"]};
}}

/* ===== Custom Title Bar ===== */
#titleBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {t["bg_sidebar"]},
        stop:1 {t["bg_void"]});
    border-bottom: 1px solid {t["border_subtle"]};
    min-height: 48px;
    max-height: 48px;
}}

#titleBarAppName {{
    font-size: 15px;
    font-weight: bold;
    color: {t["accent"]};
    letter-spacing: 0.5px;
}}

#titleBarTagline {{
    font-size: 12px;
    color: {t["text_muted"]};
}}

/* Flat action buttons (About, Settings) */
#titleBarAction {{
    background: none;
    border: none;
    color: {t["text_muted"]};
    font-size: 16px;
    padding: 4px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}

#titleBarAction:hover {{
    color: {t["text_primary"]};
}}

/* Circular window control buttons — visible dark circles like VidBeast */
#windowCtrlBtn {{
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    color: {t["text_secondary"]};
    font-size: 12px;
    font-weight: bold;
}}

#windowCtrlBtn:hover {{
    background: rgba(255, 255, 255, 0.18);
    border-color: rgba(255, 255, 255, 0.15);
    color: {t["text_bright"]};
}}

#windowCloseBtn {{
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    color: {t["text_secondary"]};
    font-size: 12px;
    font-weight: bold;
}}

#windowCloseBtn:hover {{
    background: {t["danger"]};
    border-color: {t["danger"]};
    color: #ffffff;
}}

/* ===== App Container ===== */
#appContainer {{
    background: transparent;
    border-radius: 20px;
}}

/* ===== Menu Bar ===== */
QMenuBar, #appMenuBar {{
    background-color: {t["bg_sidebar"]};
    border-bottom: 1px solid {t["border_subtle"]};
    color: {t["text_secondary"]};
    padding: 0 8px;
    font-size: 13px;
}}

QMenuBar::item {{
    background: transparent;
    padding: 6px 12px;
    color: {t["text_secondary"]};
    border-radius: 4px;
    margin: 2px 1px;
}}

QMenuBar::item:selected {{
    background: rgba(255, 255, 255, 0.06);
    color: {t["text_primary"]};
}}

QMenuBar::item:pressed {{
    background: rgba({ar}, 0.15);
    color: {t["accent"]};
}}

QMenu {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 10px;
    padding: 6px 0;
    color: {t["text_primary"]};
}}

QMenu::item {{
    padding: 8px 28px 8px 16px;
    color: {t["text_primary"]};
}}

QMenu::item:selected {{
    background: rgba({ar}, 0.15);
    color: {t["accent"]};
    border-radius: 6px;
    margin: 0 6px;
}}

QMenu::icon {{
    padding-left: 8px;
}}

QMenu::separator {{
    height: 1px;
    background: {t["border_subtle"]};
    margin: 4px 12px;
}}

QMenu::right-arrow {{
    width: 12px;
    height: 12px;
}}

/* ===== Tab Bar ===== */
QTabBar, #panelTabBar {{
    background: {t["bg_sidebar"]};
    border-bottom: 1px solid {t["border_subtle"]};
}}

QTabBar::tab, #panelTabBar::tab {{
    background: rgba(255, 255, 255, 0.03);
    color: {t["text_muted"]};
    padding: 7px 24px 7px 14px;
    margin: 4px 2px 0 2px;
    border: 1px solid {t["border_glass"]};
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    min-width: 100px;
    max-width: 200px;
}}

QTabBar::tab:selected, #panelTabBar::tab:selected {{
    background: {t["bg_card"]};
    color: {t["accent"]};
    border-color: {t["border_hover"]};
}}

QTabBar::tab:hover:!selected, #panelTabBar::tab:hover:!selected {{
    background: rgba(255, 255, 255, 0.05);
    color: {t["text_secondary"]};
}}

/* Custom tab close button */
#tabCloseBtn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 2px;
    margin-right: 2px;
}}
#tabCloseBtn:hover {{
    background: rgba({danger_rgb}, 0.25);
}}

/* ===== Toolbar ===== */
QToolBar, #panelToolbar {{
    background-color: {t["bg_tertiary"]};
    border: none;
    border-bottom: 1px solid {t["border_subtle"]};
    padding: 0 6px;
    spacing: 0;
}}

/* Navigation buttons */
#navBtn {{
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 2px 8px;
    margin: 0 1px;
    color: {t["text_secondary"]};
}}

#navBtn:hover {{
    background: rgba(255, 255, 255, 0.08);
}}

#navBtn:pressed {{
    background: rgba(255, 255, 255, 0.14);
}}

#navBtn:disabled {{
    color: {t["text_dim"]};
}}

#navBtn:checked {{
    background: rgba(255, 255, 255, 0.10);
    color: {t["text_primary"]};
}}

/* View mode segmented control */
#viewModeSegment {{
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 6px;
}}

#segBtn {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px 8px;
    margin: 0;
    color: {t["text_muted"]};
}}

#segBtn:hover {{
    background: rgba(255, 255, 255, 0.06);
    color: {t["text_primary"]};
}}

#segBtn:checked {{
    background: rgba(255, 255, 255, 0.12);
    border-color: rgba(255, 255, 255, 0.06);
    color: #ffffff;
}}

#segBtn:pressed {{
    background: rgba(255, 255, 255, 0.16);
}}

/* Search field */
#toolbarSearch {{
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
    padding: 2px 10px;
    color: {t["text_primary"]};
    font-size: 12px;
    selection-background-color: rgba({ar}, 0.3);
}}

#toolbarSearch:hover {{
    background: rgba(255, 255, 255, 0.07);
    border-color: rgba({ar}, 0.25);
}}

#toolbarSearch:focus {{
    border-color: rgba({ar}, 0.55);
    background: rgba({ar}, 0.04);
}}

/* Generic toolbar buttons */
QToolBar QToolButton {{
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 2px 6px;
    margin: 0 1px;
    color: {t["text_secondary"]};
}}

QToolBar QToolButton:hover {{
    background: rgba(255, 255, 255, 0.08);
    color: {t["text_primary"]};
}}

QToolBar QToolButton:pressed {{
    background: rgba(255, 255, 255, 0.12);
}}

QToolBar QToolButton:checked {{
    background: rgba(255, 255, 255, 0.10);
    color: {t["text_primary"]};
}}

QToolBar QToolButton:disabled {{
    color: {t["text_dim"]};
}}

/* ===== Body Splitter ===== */
#bodySplitter::handle {{
    background: {t["border_subtle"]};
    width: 2px;
}}
#bodySplitter::handle:hover {{
    background: rgba({ar}, 0.4);
}}
#bodySplitter::handle:pressed {{
    background: {t["accent"]};
}}

/* ===== Sidebar ===== */
#sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t["bg_sidebar"]}, stop:1 {t["bg_void"]});
    border-right: none;
}}

QTreeWidget, #sidebarTree {{
    background: transparent;
    border: none;
    outline: none;
    color: {t["text_secondary"]};
}}

QTreeWidget::item, #sidebarTree::item {{
    padding: 5px 10px;
    border-radius: 6px;
    margin: 1px 8px;
    color: {t["text_secondary"]};
    border-left: 3px solid transparent;
}}

QTreeWidget::item:selected, #sidebarTree::item:selected {{
    background: rgba({ar}, 0.12);
    color: {t["accent"]};
    border-left: 3px solid {t["accent"]};
}}

QTreeWidget::item:hover:!selected, #sidebarTree::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.03);
    color: {t["text_primary"]};
}}

/* Section headers */
QTreeWidget::item:disabled, #sidebarTree::item:disabled {{
    color: {t["text_dim"]};
    font-size: 10px;
    font-weight: bold;
    padding-top: 14px;
    padding-bottom: 4px;
    background: transparent;
    border-left: 3px solid transparent;
    letter-spacing: 1px;
}}

/* ===== All Tree Views & List Views ===== */
QTreeView {{
    background-color: {t["bg_surface"]};
    color: {t["text_primary"]};
    border: none;
    outline: none;
    alternate-background-color: {t["bg_alt_row"]};
}}

QTreeView::item {{
    padding: 4px 10px;
    min-height: 24px;
    color: {t["text_primary"]};
    border-radius: 0px;
}}

QTreeView::item:selected {{
    background: rgba({ar}, 0.25);
    color: {t["accent"]};
}}

QTreeView::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.04);
}}

QTreeView::item:alternate {{
    background: {t["bg_alt_row"]};
}}

QListView {{
    background-color: {t["bg_surface"]};
    color: {t["text_primary"]};
    border: none;
    outline: none;
}}

QListView::item {{
    color: {t["text_primary"]};
}}

QListView::item:selected {{
    background: rgba({ar}, 0.2);
    color: {t["accent"]};
}}

QListView::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.04);
}}

/* ===== Miller Columns ===== */
#millerView {{
    background-color: {t["bg_void"]};
}}

#millerScroll {{
    background-color: {t["bg_void"]};
    border: none;
}}

#millerSplitter {{
    background-color: {t["bg_void"]};
}}

#millerSplitter::handle {{
    background: {t["border_subtle"]};
    width: 2px;
}}

#millerSplitter::handle:hover {{
    background: rgba({ar}, 0.4);
}}

#millerSplitter::handle:pressed {{
    background: {t["accent"]};
}}

#millerColumn {{
    background-color: {t["bg_surface"]};
    border-right: 1px solid {t["border_subtle"]};
    alternate-background-color: {t["bg_alt_row"]};
}}

#millerColumn::item {{
    padding: 4px 10px;
    min-height: 24px;
    color: {t["text_primary"]};
    border-radius: 4px;
    margin: 1px 4px;
}}

#millerColumn::item:selected {{
    background: rgba({ar}, 0.25);
    color: {t["accent"]};
}}

#millerColumn::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.04);
}}

#millerColumn::item:alternate {{
    background: {t["bg_alt_row"]};
}}

/* ===== QHeaderView ===== */
QHeaderView {{
    background: {t["bg_sidebar"]};
    border: none;
}}

QHeaderView::section {{
    background-color: {t["bg_sidebar"]};
    border: none;
    border-right: 1px solid {t["border_subtle"]};
    border-bottom: 1px solid {t["border_subtle"]};
    padding: 6px 10px;
    font-size: 10px;
    font-weight: bold;
    color: {t["text_dim"]};
    text-transform: uppercase;
}}

QHeaderView::section:hover {{
    background-color: {t["bg_card"]};
    color: {t["text_secondary"]};
}}

/* ===== List View ===== */
#listView {{
    background-color: {t["bg_surface"]};
    alternate-background-color: {t["bg_alt_row"]};
}}

#listView::item {{
    padding: 4px 10px;
    min-height: 26px;
    color: {t["text_primary"]};
    border: 1px solid transparent;
    border-radius: 4px;
    margin: 1px 4px;
}}

#listView::item:selected {{
    background: rgba({ar}, 0.2);
    color: {t["accent"]};
    border-color: rgba({ar}, 0.15);
}}

#listView::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.03);
}}

#listView::item:alternate {{
    background: {t["bg_alt_row"]};
}}

/* ===== Icon View ===== */
#iconView {{
    background-color: {t["bg_surface"]};
}}

#iconView::item {{
    padding: 10px;
    border-radius: 10px;
    color: {t["text_primary"]};
    border: 1px solid transparent;
}}

#iconView::item:selected {{
    background: rgba({ar}, 0.15);
    color: {t["accent"]};
    border-color: rgba({ar}, 0.12);
}}

#iconView::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.04);
    border-color: rgba(255, 255, 255, 0.05);
}}

/* ===== Path Bar ===== */
#pathBar {{
    background-color: {t["bg_sidebar"]};
    border-top: 1px solid {t["border_subtle"]};
}}

#pathButton {{
    color: {t["accent"]};
    font-size: 12px;
    padding: 3px 6px;
    border: none;
    background: transparent;
    border-radius: 4px;
}}

#pathButton:hover {{
    background: rgba({ar}, 0.1);
}}

#pathSeparator {{
    color: {t["text_dim"]};
    font-size: 14px;
}}

/* ===== Neo Status Bar ===== */
#neoStatusBar {{
    background-color: {t["bg_void"]};
    border-top: 1px solid rgba({ar}, 0.15);
    min-height: 28px;
    max-height: 28px;
}}

#statusDot {{
    min-width: 8px;
    max-width: 8px;
    min-height: 8px;
    max-height: 8px;
    border-radius: 4px;
    background: {t["status_dot"]};
    border: 1px solid rgba(0, 255, 135, 0.25);
}}

#statusText {{
    color: {t["text_muted"]};
    font-size: 12px;
}}

#statusItems {{
    color: {t["text_muted"]};
    font-size: 12px;
}}

#statusSep {{
    color: {t["text_dim"]};
    font-size: 12px;
}}

#statusVersion {{
    color: {t["accent"]};
    font-size: 12px;
    font-weight: bold;
}}

/* ===== Preview Panel ===== */
#previewPanel {{
    background-color: {t["bg_sidebar"]};
    border-left: 1px solid {t["border_subtle"]};
}}

#previewPanel QLabel {{
    color: {t["text_primary"]};
}}

#previewName {{
    color: {t["text_primary"]};
    font-size: 12px;
}}

#previewThumbnail {{
    background: transparent;
}}

#millerPreview {{
    background-color: {t["bg_sidebar"]};
    border-left: 1px solid {t["border_subtle"]};
}}

/* Preview panel thumbnail slider */
#previewSliderRow {{
    background: transparent;
}}
#previewSliderLabel {{
    color: {t["text_muted"]};
    font-size: 11px;
}}
#previewSliderValue {{
    color: {t["accent"]};
    font-size: 11px;
    font-family: 'SF Mono', 'Fira Code', monospace;
}}
#previewSizeSlider::groove:horizontal {{
    background: {t["border_subtle"]};
    height: 4px;
    border-radius: 2px;
}}
#previewSizeSlider::handle:horizontal {{
    background: {t["accent"]};
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}}
#previewSizeSlider::handle:horizontal:hover {{
    background: {t["accent_hover"]};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
#previewSizeSlider::sub-page:horizontal {{
    background: rgba({ar}, 0.3);
    border-radius: 2px;
}}

QLabel#previewTextContent {{
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.05);
    border-radius: 4px;
    padding: 6px;
    color: {t["text_muted"]};
}}

QLabel#previewInfoRow {{
    font-size: 11px;
    color: {t["text_muted"]};
}}

/* ===== View Stack ===== */
#viewStack {{
    background-color: {t["bg_surface"]};
}}

/* ===== Stacked Widget ===== */
QStackedWidget {{
    background-color: {t["bg_surface"]};
}}

/* ===== File Panel ===== */
#filePanel {{
    background-color: {t["bg_surface"]};
}}

/* ===== Scroll Areas ===== */
QScrollArea {{
    background-color: transparent;
    border: none;
}}

/* ===== Scrollbars ===== */
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: {t["scrollbar_rest"]};
    border-radius: 3px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t["scrollbar_hover"]};
}}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{
    border: none;
    background: none;
    height: 0;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 6px;
    margin: 0;
}}

QScrollBar::handle:horizontal {{
    background: {t["scrollbar_rest"]};
    border-radius: 3px;
    min-width: 30px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {t["scrollbar_hover"]};
}}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {{
    border: none;
    background: none;
    width: 0;
}}

/* ===== Splitter ===== */
QSplitter {{
    background: transparent;
}}

QSplitter::handle {{
    background: {t["border_subtle"]};
    width: 1px;
}}

QSplitter::handle:hover {{
    background: {t["accent"]};
}}

/* ===== Focus ===== */
QTreeView:focus, QListView:focus, QTreeWidget:focus {{
    border: none;
    outline: none;
}}

/* ===== Dialogs & Inputs ===== */
QInputDialog, QMessageBox, QFileDialog {{
    background-color: {t["bg_card"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 14px;
}}

QDialog {{
    background-color: {t["bg_card"]};
    color: {t["text_primary"]};
}}

QLabel {{
    color: {t["text_primary"]};
    background: transparent;
}}

QLineEdit {{
    background-color: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: rgba({ar}, 0.3);
}}

QLineEdit:hover {{
    border-color: {t["border_hover"]};
    background-color: {t["bg_card"]};
}}

QLineEdit:focus {{
    border: 1px solid {t["accent"]};
    background-color: {t["bg_card"]};
}}

QPushButton {{
    background-color: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 8px;
    padding: 6px 18px;
    min-height: 26px;
}}

QPushButton:hover {{
    background-color: {t["bg_card"]};
    border-color: rgba({ar}, 0.35);
    color: {t["text_bright"]};
}}

QPushButton:pressed {{
    background-color: {accent_subtle};
    border-color: {t["accent"]};
    color: {t["accent"]};
}}

QPushButton:focus {{
    border-color: rgba({ar}, 0.50);
    outline: none;
}}

QPushButton:disabled {{
    background-color: {t["bg_void"]};
    color: {t["text_dim"]};
    border-color: {t["border_subtle"]};
}}

QPushButton:default {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {t["accent"]}, stop:1 {t["accent_hover"]});
    color: {t["bg_void"]};
    font-weight: bold;
    border: none;
}}

QPushButton:default:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {t["accent_hover"]}, stop:1 {t["accent"]});
}}

QPushButton:default:pressed {{
    background: {t["accent_hover"]};
}}

/* ===== Settings Dialog ===== */
#settingsDialog {{
    background-color: {t["bg_card"]};
}}

#settingsCategoryList {{
    background-color: {t["bg_sidebar"]};
    border: none;
    border-right: 1px solid {t["border_subtle"]};
    outline: none;
    font-size: 13px;
    color: {t["text_secondary"]};
}}

#settingsCategoryList::item {{
    padding: 10px 16px;
    color: {t["text_secondary"]};
    border-left: 3px solid transparent;
}}

#settingsCategoryList::item:selected {{
    background: rgba({ar}, 0.12);
    color: {t["accent"]};
    border-left: 3px solid {t["accent"]};
}}

#settingsCategoryList::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.03);
}}

QGroupBox {{
    font-weight: bold;
    font-size: 12px;
    color: {t["text_secondary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 10px;
    margin-top: 8px;
    padding-top: 16px;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: {t["accent"]};
}}

QCheckBox {{
    color: {t["text_primary"]};
    spacing: 8px;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    background: {t["bg_tertiary"]};
}}

QCheckBox::indicator:checked {{
    background: {t["accent"]};
    border-color: {t["accent"]};
}}

QCheckBox::indicator:hover {{
    border-color: {t["accent"]};
}}

QComboBox {{
    background-color: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 8px;
    padding: 4px 10px;
    min-height: 24px;
}}

QComboBox:hover {{
    border-color: rgba({ar}, 0.30);
    background-color: {t["bg_card"]};
}}

QComboBox:focus {{
    border-color: {t["accent"]};
    background-color: {t["bg_card"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 8px;
    color: {t["text_primary"]};
    selection-background-color: rgba({ar}, 0.2);
    selection-color: {t["accent"]};
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {t["border_subtle"]};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {t["accent"]};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}

QSlider::handle:horizontal:hover {{
    background: {t["accent_hover"]};
}}

QSlider::sub-page:horizontal {{
    background: {t["accent"]};
    border-radius: 2px;
}}

QDialogButtonBox QPushButton {{
    min-width: 80px;
}}

QKeySequenceEdit {{
    background-color: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 6px;
    padding: 4px 8px;
}}

QKeySequenceEdit:hover {{
    border-color: {t["border_hover"]};
}}

QKeySequenceEdit:focus {{
    border-color: {t["accent"]};
    background-color: {t["bg_card"]};
}}

/* ===== Command Palette ===== */
#commandPalette {{
    background-color: {t["bg_card"]};
    border: 1px solid rgba({ar}, 0.20);
    border-radius: 12px;
}}

#commandSearch {{
    background-color: {t["bg_surface"]};
    color: {t["text_primary"]};
    border: none;
    border-bottom: 1px solid rgba({ar}, 0.15);
    padding: 12px 16px;
    font-size: 14px;
}}

#commandSearch:focus {{
    outline: none;
}}

#commandResults {{
    background: transparent;
    border: none;
    color: {t["text_secondary"]};
}}

#commandResults::item {{
    padding: 10px 16px;
    color: {t["text_secondary"]};
    border-radius: 6px;
    margin: 2px 6px;
}}

#commandResults::item:selected {{
    background: rgba({ar}, 0.15);
    color: {t["accent"]};
}}

#commandResults::item:hover:!selected {{
    background: rgba(255, 255, 255, 0.03);
}}

/* ===== About Dialog ===== */
#aboutDialog {{
    background: rgba({void_rgb}, 0.94);
}}

#aboutModal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t["bg_card"]}, stop:1 {t["bg_tertiary"]});
    border: 1px solid {t["border_glass"]};
    border-radius: 14px;
}}

#aboutAppName {{
    font-size: 22px;
    font-weight: bold;
    color: {t["text_bright"]};
}}

#aboutVersion {{
    font-size: 14px;
    color: {t["accent"]};
    font-family: "SF Mono", "Fira Code", "Cascadia Code", monospace;
}}

#aboutDesc {{
    font-size: 14px;
    color: {t["text_secondary"]};
}}

#aboutLicense {{
    font-size: 13px;
    color: {t["text_muted"]};
}}

#aboutGithubBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t["accent"]}, stop:1 {t["accent_hover"]});
    color: {t["bg_void"]};
    font-weight: bold;
    font-size: 14px;
    border: none;
    border-radius: 16px;
    padding: 10px 24px;
}}

#aboutGithubBtn:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t["accent_hover"]}, stop:1 {t["accent"]});
}}

#aboutCloseBtn {{
    background: rgba(255, 255, 255, 0.06);
    border: none;
    border-radius: 14px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    color: {t["text_muted"]};
    font-size: 14px;
}}

#aboutCloseBtn:hover {{
    background: {t["danger"]};
    color: #ffffff;
}}

#aboutEmail {{
    font-size: 12px;
    color: {t["text_muted"]};
}}

/* ===== Tooltip ===== */
QToolTip {{
    background-color: {t["bg_card"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 6px;
    padding: 6px 10px;
}}

/* ===== Frames ===== */
QFrame {{
    border: none;
}}

/* ===== QSizeGrip ===== */
QSizeGrip {{
    background: transparent;
    width: 16px;
    height: 16px;
}}

/* ===== Embedded Terminal ===== */
QPlainTextEdit#terminalWidget {{
    background: rgba({void_rgb}, 0.96);
    color: {t["text_primary"]};
    border: none;
    border-top: 1px solid rgba({ar}, 0.10);
    padding: 4px;
    selection-background-color: rgba({ar}, 0.3);
    font-family: "Fira Code", "Cascadia Code", "JetBrains Mono", "SF Mono", monospace;
    font-size: 12px;
}}

QWidget#terminalHeader {{
    background: rgba({void_rgb}, 0.97);
    border-bottom: 1px solid rgba({ar}, 0.12);
    padding: 2px 6px;
}}

QLabel#terminalHeaderLabel {{
    font-weight: bold;
    font-size: 11px;
    color: {t["text_secondary"]};
    font-family: "SF Mono", "Fira Code", monospace;
}}

QPushButton#terminalCloseBtn {{
    color: {t["text_muted"]};
    font-size: 14px;
    background: transparent;
    border: none;
}}

QPushButton#terminalCloseBtn:hover {{
    color: {t["danger"]};
}}

/* ===== Glass Panel Base (dialogs, overlays) ===== */
#glassPanel {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {t["bg_card"]}, stop:1 {t["bg_void"]});
    border: 1px solid {t["border_glass"]};
    border-radius: 14px;
}}

/* ===== QTextEdit (general) ===== */
QTextEdit {{
    background-color: {t["bg_surface"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 6px;
    selection-background-color: rgba({ar}, 0.28);
}}

QTextEdit:focus {{
    border-color: rgba({ar}, 0.45);
}}

/* ===== QSpinBox / QDoubleSpinBox ===== */
QSpinBox, QDoubleSpinBox {{
    background-color: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_glass"]};
    border-radius: 6px;
    padding: 3px 6px;
}}

QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: rgba({ar}, 0.30);
}}

QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {t["accent"]};
}}

QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background: transparent;
    border: none;
    width: 16px;
}}

/* ===== QRadioButton ===== */
QRadioButton {{
    color: {t["text_primary"]};
    spacing: 8px;
}}

QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: {t["bg_tertiary"]};
}}

QRadioButton::indicator:checked {{
    background: {t["accent"]};
    border-color: {t["accent"]};
}}

QRadioButton::indicator:hover {{
    border-color: rgba({ar}, 0.50);
}}

/* ===== QProgressBar ===== */
QProgressBar {{
    background-color: {t["bg_tertiary"]};
    border: 1px solid {t["border_subtle"]};
    border-radius: 4px;
    text-align: center;
    color: {t["text_muted"]};
    font-size: 11px;
    min-height: 8px;
    max-height: 8px;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {t["accent"]}, stop:1 {t["accent_hover"]});
    border-radius: 4px;
}}

/* ===== Active panel focus indicator ===== */
#filePanel[active="true"] {{
    border: 1px solid rgba({ar}, 0.18);
}}

/* ===== Tab bar hover enhancement ===== */
QTabBar::tab:hover:!selected, #panelTabBar::tab:hover:!selected {{
    background: rgba({ar}, 0.06);
    color: {t["text_secondary"]};
    border-color: rgba({ar}, 0.12);
}}

/* ===== Sidebar item hover accent border ===== */
QTreeWidget::item:hover:!selected, #sidebarTree::item:hover:!selected {{
    background: rgba({ar}, 0.05);
    color: {t["text_primary"]};
    border-left: 3px solid rgba({ar}, 0.25);
}}

/* ===== Splitter handle hover glow ===== */
#bodySplitter::handle:hover {{
    background: rgba({ar}, 0.50);
}}

/* ===== Menu selected item left accent bar ===== */
QMenu::item:selected {{
    background: rgba({ar}, 0.14);
    color: {t["accent"]};
    border-radius: 6px;
    margin: 0 6px;
    border-left: 2px solid {t["accent"]};
    padding-left: 14px;
}}

/* ===== Header sort indicator ===== */
QHeaderView::section:checked {{
    background-color: {t["bg_card"]};
    color: {t["accent"]};
}}

/* ===== Group box focus ===== */
QGroupBox:focus {{
    border-color: rgba({ar}, 0.30);
}}
"""

    if font_scale and font_scale != 1.0:
        qss = re.sub(
            r"font-size: (\d+)px",
            lambda m: f"font-size: {max(8, round(int(m.group(1)) * font_scale))}px",
            qss,
        )
    return qss
