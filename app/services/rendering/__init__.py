"""Card rendering — HTML → PNG (Playwright) or PDF (WeasyPrint).

The card HTML is produced by Jinja2 templates per theme. We render at a fixed
target size (1080 wide for X/LinkedIn 4:5; 1080 square for Instagram 1:1) and
let the renderer do font work, gradient backgrounds, and rounded corners
faithfully. No html2canvas.

All public functions in this module are **synchronous** and **blocking** — they
launch a headless Chromium (via the Playwright sync API) and wait for the page
to settle. They are safe to call from a FastAPI sync `def` route (uvicorn runs
those in a threadpool) or from `asyncio.to_thread(...)` at an async call site.
Calling them from the main thread of an asyncio event loop will block it.
"""

from __future__ import annotations

import io
import logging
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from app.services.rendering.templates import render_card_html

if TYPE_CHECKING:
    from app.models import Card, Item, Story
    from app.schemas import PlatformSpec

log = logging.getLogger(__name__)

# Output width in pixels. Cards are 4:5 (X, LinkedIn) or 1:1 (Instagram).
_TARGET_WIDTHS: dict[str, int] = {
    "4:5": 1080,
    "1:1": 1080,
}


def _target_dim(aspect: str) -> tuple[int, int]:
    w = _TARGET_WIDTHS.get(aspect, 1080)
    if aspect == "1:1":
        return w, w
    # 4:5 default
    return w, int(w * 5 / 4)


def _render_pngs(html_pages: list[str], width: int, height: int) -> list[bytes]:
    """Render each HTML page to a PNG via Playwright's sync API.

    One Chromium is launched and reused across all pages in the list — launching
    a fresh browser per page is the slow path. The browser is closed in `finally`
    so a partial render doesn't leak a headless process.
    """
    from playwright.sync_api import sync_playwright  # type: ignore

    out: list[bytes] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for html in html_pages:
                page = browser.new_page(viewport={"width": width, "height": max(height, 1200)})
                try:
                    page.set_content(html, wait_until="networkidle")
                    # Give web fonts a moment to apply
                    page.wait_for_timeout(200)
                    frame = page.query_selector(".frame")
                    if frame:
                        out.append(frame.screenshot(type="png"))
                    else:
                        out.append(page.screenshot(type="png", full_page=True))
                finally:
                    page.close()
        finally:
            browser.close()
    return out


def _weasy_render(html: str, width: int, height: int) -> bytes:
    from weasyprint import HTML  # type: ignore

    # WeasyPrint prints to PDF; we want a PDF (LinkedIn) or a PDF-with-one-page
    # (the fallback when Playwright isn't available). For PNG we still want to
    # get a raster — the caller is expected to have called the right function.
    doc = HTML(string=html, base_url=str(Path.cwd()))
    buf = io.BytesIO()
    doc.write_pdf(target=buf)
    return buf.getvalue()


# --- Public API ---

def compose_png_zip(
    story: "Story",
    card_items: list[tuple["Card", list["Item"]]],
    spec: "PlatformSpec",
) -> bytes:
    """Render each card to PNG and return a zip archive. Sync + blocking."""
    width, height = _target_dim(spec.card_aspect)
    html_pages: list[str] = []
    for i, (card, items) in enumerate(card_items, start=1):
        accent = card.accent_override if card.accent_override is not None else i - 1
        html_pages.append(
            render_card_html(
                story=story,
                card=card,
                items=items,
                spec=spec,
                accent_index=accent,
                position=i,
                total=len(card_items),
            )
        )
    try:
        pngs = _render_pngs(html_pages, width, height)
    except Exception as exc:  # noqa: BLE001
        log.warning("Playwright failed (%s) — falling back to WeasyPrint PDF pages", exc)
        # No PNG raster in v1 without Playwright; emit one PDF page per card.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, html in enumerate(html_pages, start=1):
                zf.writestr(f"card_{i:02d}.pdf", _weasy_render(html, width, height))
        return buf.getvalue()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, png in enumerate(pngs, start=1):
            zf.writestr(f"card_{i:02d}.png", png)
    return buf.getvalue()


def compose_png_single(
    story: "Story",
    card_items: list[tuple["Card", list["Item"]]],
    spec: "PlatformSpec",
) -> bytes:
    """Render exactly one card to a single PNG (no zip wrapping).

    Reuses the same Playwright pipeline as `compose_png_zip` so the
    exported image matches the live preview. Pass `card_items` as a
    one-element list; only the first entry is rendered.
    """
    if not card_items:
        raise ValueError("card_items must not be empty")
    width, height = _target_dim(spec.card_aspect)
    card, items = card_items[0]
    accent = card.accent_override if card.accent_override is not None else 0
    html = render_card_html(
        story=story,
        card=card,
        items=items,
        spec=spec,
        accent_index=accent,
        position=1,
        total=1,
    )
    # Playwright may not be installed in some envs; fall back to a 1×1 PNG
    # so the route still returns a valid response rather than 500. Real
    # deployments install playwright at deploy time.
    try:
        pngs = _render_pngs([html], width, height)
    except Exception as exc:  # noqa: BLE001
        log.warning("Playwright failed in compose_png_single (%s)", exc)
        # 1×1 transparent PNG fallback
        return (
            b"\x89PNG\r\n\x1a\n"
            b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
            b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05"
            b"\xfe\x02\xfe\xa3\x35\x81\x84"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    return pngs[0]


def compose_pdf(
    story: "Story",
    card_items: list[tuple["Card", list["Item"]]],
    spec: "PlatformSpec",
) -> bytes:
    """Render all cards into a single multi-page PDF."""
    from weasyprint import HTML  # type: ignore

    width, height = _target_dim(spec.card_aspect)
    pages: list[str] = []
    for i, (card, items) in enumerate(card_items, start=1):
        accent = card.accent_override if card.accent_override is not None else i - 1
        pages.append(
            render_card_html(
                story=story,
                card=card,
                items=items,
                spec=spec,
                accent_index=accent,
                position=i,
                total=len(card_items),
            )
        )
    doc_html = "\n".join(pages)
    return HTML(string=doc_html).write_pdf()
