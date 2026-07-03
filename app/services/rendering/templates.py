"""Card HTML rendering — theme-aware.

The export pipeline and the live preview both go through `render_card_html`.
Keeping a single source of truth means the PNG you download matches the
preview you edited.

The card template is inline HTML (no separate .html files in v1) so we can
manipulate it programmatically — the export path needs the same structure
as the preview but at a different size. The theme is selected by `theme_id`
on the story.

Three themes ship in v1:
  - dark_editorial (default, matches the prototype)
  - light_paper
  - mono_terminal
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.schemas import palette_for

if TYPE_CHECKING:
    from app.models import Card, Item, Story
    from app.schemas import PlatformSpec

_BASE_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  width: 100vw;
  min-height: 100vh;
  font-family: 'Inter', system-ui, sans-serif;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px 0;
  overflow-x: hidden;
}
.frame {
  position: relative;
  width: min(760px, 92%);
  margin: 0 auto;
  border-radius: 56px;
  padding: 6px;
  box-shadow: 0 30px 80px rgba(15, 10, 25, 0.25);
}
.card-outer {
  position: relative;
  border-radius: 50px;
  padding: 6px;
  width: 100%;
  display: block;
  background: inherit;
}
.halo {
  position: absolute;
  inset: 0;
  border-radius: inherit;
  filter: blur(72px);
  opacity: 0.45;
}
.card {
  border-radius: 44px;
  padding: 56px 52px 44px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 32px;
}
.idx {
  font-family: 'JetBrains Mono', monospace;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: 0.04em;
  padding: 10px 16px;
  border-radius: 14px;
}
.eyebrow {
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  padding: 10px 16px;
  border-radius: 12px;
  max-width: 65%;
  text-align: right;
}
.headline {
  font-family: 'Fraunces', Georgia, serif;
  font-weight: 600;
  line-height: 1.18;
  margin: 0 0 24px;
  font-size: 56px;
}
.body {
  font-family: 'Inter', system-ui, sans-serif;
  font-size: 28px;
  line-height: 1.5;
  margin: 0;
  opacity: 0.82;
}
.items { display: flex; flex-direction: column; gap: 22px; flex: 1; }
.item { padding: 18px 0; }
.item + .item { border-top: 1px solid rgba(0,0,0,0.08); }
.item .tag {
  display: inline-block;
  font-family: 'JetBrains Mono', monospace;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  padding: 6px 12px;
  border-radius: 10px;
  margin-bottom: 12px;
}
.item .h {
  font-family: 'Fraunces', Georgia, serif;
  font-weight: 600;
  line-height: 1.22;
  font-size: 36px;
  margin: 0 0 10px;
}
.item .b {
  font-family: 'Inter', system-ui, sans-serif;
  font-size: 24px;
  line-height: 1.5;
  margin: 0;
  opacity: 0.8;
}
.foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 24px;
  padding-top: 22px;
  border-top: 1px solid rgba(0,0,0,0.1);
}
.brand, .date {
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.1em;
}
.date { opacity: 0.6; font-weight: 500; }
"""

_THEMES: dict[str, dict[str, str]] = {
    "dark_editorial": {
        "bg": "#15131c",
        "paper": "#fbf7f1",
        "ink": "#1c1a22",
        "ink_soft": "#544e63",
        "muted": "#9a93a8",
        "frame_bg": "linear-gradient(135deg, {a1}, {a2})",
    },
    "light_paper": {
        "bg": "#f3eee5",
        "paper": "#ffffff",
        "ink": "#15131c",
        "ink_soft": "#5d5566",
        "muted": "#8a8392",
        "frame_bg": "linear-gradient(135deg, {a1}, {a2})",
    },
    "mono_terminal": {
        "bg": "#0d0d10",
        "paper": "#13131a",
        "ink": "#e6e6f0",
        "ink_soft": "#8a8a99",
        "muted": "#5a5a6a",
        "frame_bg": "{a1}",  # solid block, no gradient
    },
}


def render_card_html(
    *,
    story: "Story",
    card: "Card",
    items: list["Item"],
    spec: "PlatformSpec",
    accent_index: int,
    position: int,
    total: int,
) -> str:
    """Return a full HTML document for a single card."""
    theme = _THEMES.get(story.theme_id, _THEMES["dark_editorial"])
    a1, a2 = palette_for(spec.key, accent_index)
    frame_bg = theme["frame_bg"].format(a1=a1, a2=a2)

    if theme["bg"] == "#0d0d10":
        ink = theme["ink"]
        ink_soft = theme["ink_soft"]
        muted = theme["muted"]
        # Mono terminal: ink on dark paper
        idx_bg = ink
        idx_fg = theme["paper"]
        tag_bg = "rgba(230,230,240,0.06)"
        tag_fg = ink_soft
        divider = "rgba(230,230,240,0.08)"
    else:
        ink = theme["ink"]
        ink_soft = theme["ink_soft"]
        muted = theme["muted"]
        idx_bg = ink
        idx_fg = "#fff"
        tag_bg = "rgba(28,26,34,0.05)"
        tag_fg = ink
        divider = "rgba(28,26,34,0.08)"

    card_inner = _build_card_inner(items, ink, ink_soft, idx_bg, idx_fg, tag_bg, tag_fg, divider, position, total)
    foot = f"""
      <div class="foot" style="color: {ink_soft}; border-color: {divider};">
        <span class="brand">{_esc(story.brand)}</span>
        <span class="date">{_esc(story.date_mark)}</span>
      </div>
    """

    style = (
        _BASE_CSS
        + f"""
        body {{ background: {theme['bg']}; color: {ink}; }}
        .frame {{ background: {frame_bg}; }}
        .card {{ background: {theme['paper']}; color: {ink}; }}
        """
    )

    return f"""<!doctype html>
<html><head>
<meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>{style}</style>
</head><body>
<div class="frame">
  <div class="halo" style="background:{frame_bg}"></div>
  <div class="card-outer" style="background:{frame_bg}">
    <div class="card">
      {card_inner}
      {foot}
    </div>
  </div>
</div>
</body></html>"""


def _build_card_inner(
    items: list["Item"],
    ink: str,
    ink_soft: str,
    idx_bg: str,
    idx_fg: str,
    tag_bg: str,
    tag_fg: str,
    divider: str,
    position: int,
    total: int,
) -> str:
    idx_label = f"{position:02d} / {total:02d}"
    if not items or (len(items) == 1 and not items[0].headline and not items[0].body):
        return f"""
          <div class="head">
            <span class="idx" style="background:{idx_bg}; color:{idx_fg};">{idx_label}</span>
            <span class="eyebrow" style="color:{tag_fg}; border:1px solid {divider};">CARD</span>
          </div>
          <div class="headline" style="color:{ink};">Tap to edit headline</div>
          <div class="body" style="color:{ink};">Tap to edit body copy.</div>
        """
    if len(items) == 1:
        it = items[0]
        eyebrow = _esc(it.eyebrow or "TAG")
        headline = _esc(it.headline) or "Headline"
        body = _esc(it.body)
        return f"""
          <div class="head">
            <span class="idx" style="background:{idx_bg}; color:{idx_fg};">{idx_label}</span>
            <span class="eyebrow" style="color:{tag_fg}; border:1px solid {divider};">{eyebrow}</span>
          </div>
          <div class="headline" style="color:{ink};">{headline}</div>
          <div class="body" style="color:{ink};">{body}</div>
        """
    blocks = []
    for it in items:
        eyebrow = _esc(it.eyebrow or "TAG")
        headline = _esc(it.headline) or "Headline"
        body = _esc(it.body)
        blocks.append(
            f"""<div class="item">
              <span class="tag" style="background:{tag_bg}; color:{tag_fg};">{eyebrow}</span>
              <div class="h" style="color:{ink};">{headline}</div>
              <div class="b" style="color:{ink}; opacity:0.8;">{body}</div>
            </div>"""
        )
    return f"""
      <div class="head">
        <span class="idx" style="background:{idx_bg}; color:{idx_fg};">{idx_label}</span>
      </div>
      <div class="items">{''.join(blocks)}</div>
    """


def _esc(s: str | None) -> str:
    if not s:
        return ""
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
