/* ===========================================================
   Carousel Studio — editor client
   Renders the card stack from data-cards, handles contenteditable
   edits, debounced autosave to PATCH /stories/{id}, structure
   (POST /stories/{id}/structure), and export (POST /stories/{id}/export).
   Vanilla JS, no build step. ~13KB minified.
   =========================================================== */

(() => {
  "use strict";

  const root = document.getElementById("editor");
  if (!root) return;
  const storyId = root.dataset.storyId;
  let platform = root.dataset.platform;
  let themeId = root.dataset.theme;
  let maxCards = parseInt(root.dataset.maxCards, 10) || 10;
  let cards = JSON.parse(root.dataset.cards || "[]");
  let activeCard = 0;
  // Tmp-id map for unsaved items/cards (frontend → backend identity).
  const tmpId = () => "_t" + Math.random().toString(36).slice(2, 10);
  for (const c of cards) {
    if (!c.id) c.id = tmpId();
    for (const it of c.items) if (!it.id) it.id = tmpId();
  }

  // Accent palette per platform (mirrors app/schemas/platform.py).
  const PALETTES = {
    x:         [["#ffb454","#ff6f91"], ["#2dd4bf","#6366f1"], ["#a78bfa","#f472b6"], ["#84cc16","#0ea5e9"]],
    linkedin:  [["#ffb454","#ff6f91"], ["#2dd4bf","#6366f1"], ["#a78bfa","#f472b6"], ["#84cc16","#0ea5e9"]],
    instagram: [["#ffb454","#ff6f91"], ["#2dd4bf","#6366f1"], ["#a78bfa","#f472b6"], ["#84cc16","#0ea5e9"]],
    multi:     [["#ffb454","#ff6f91"], ["#2dd4bf","#6366f1"], ["#a78bfa","#f472b6"], ["#84cc16","#0ea5e9"]],
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  // --- DOM refs ----------------------------------------------------------
  const stage       = $("#stage");
  const cardStrip   = $("#cardStrip");
  const emptyStage  = $("#emptyStage");
  const cardCount   = $("#cardCount");
  const sourceInput = $("#sourceText");
  const structureBtn = $("#structureBtn");
  const structureStatus = $("#structureStatus");
  const platformSel = $("#platformSelect");
  const themeSel    = $("#themeSelect");
  const captionInput = $("#captionInput");
  const captionCounter = $("#captionCounter");
  const titleInput  = $("#titleInput");
  const brandInput  = $("#brandInput");
  const dateInput   = $("#dateInput");
  const exportBtn   = $("#exportBtn");
  const exportHint  = $("#exportHint");
  const addCardBtn  = $("#addCardBtn");
  const delCardBtn  = $("#delCardBtn");
  const saveStatus  = $("#autosaveStatus");

  const cardTpl     = $("#cardTemplate");
  const itemTpl     = $("#itemTemplate");
  const dotTpl      = $("#stripDotTemplate");

  // --- Render ------------------------------------------------------------
  function accentGradient(cardIndex) {
    const card = cards[cardIndex];
    const accentIndex = card && card.accent_override != null
      ? card.accent_override
      : cardIndex;
    const [a1, a2] = PALETTES[platform][accentIndex % PALETTES[platform].length];
    return `linear-gradient(135deg, ${a1}, ${a2})`;
  }

  function renderStage() {
    // Wipe the stage (keep the empty placeholder around — hidden if cards).
    Array.from(stage.querySelectorAll(".card")).forEach(n => n.remove());
    emptyStage.hidden = cards.length > 0;
    if (cards.length > 0) {
      activeCard = Math.min(activeCard, cards.length - 1);
      stage.appendChild(buildCardEl(cards[activeCard], activeCard));
    }
    renderStrip();
    updateCardCount();
    document.body.className = `theme-${themeId}`;
  }

  function buildCardEl(card, ci) {
    const node = cardTpl.content.firstElementChild.cloneNode(true);
    node.dataset.cardId = card.id;
    node.style.background = accentGradient(ci);
    node.querySelector(".idx-badge").textContent =
      `${String(ci + 1).padStart(2, "0")} / ${String(cards.length).padStart(2, "0")}`;
    if (card.accent_override != null) node.dataset.hasAccent = "1";
    const accentBtn = node.querySelector(".card-accent");
    accentBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      cycleAccent(ci);
    });
    const itemsEl = node.querySelector(".items");
    if (card.items.length === 0) {
      card.items.push({ id: tmpId(), eyebrow: "", headline: "", body: "" });
    }
    card.items.forEach((it, ii) => itemsEl.appendChild(buildItemEl(it, ci, ii)));
    // Click empty card area to add a new item.
    itemsEl.addEventListener("click", (e) => {
      if (e.target === itemsEl) addItem(ci);
    });
    return node;
  }

  function buildItemEl(item, ci, ii) {
    const node = itemTpl.content.firstElementChild.cloneNode(true);
    node.dataset.itemId = item.id;
    const tagEl = node.querySelector(".item-tag");
    const headEl = node.querySelector(".item-headline");
    const bodyEl = node.querySelector(".item-body");
    setCE(tagEl, item.eyebrow);
    setCE(headEl, item.headline);
    setCE(bodyEl, item.body);
    const onEdit = (field) => (e) => {
      const text = stripHtml(e.target.innerText);
      cards[ci].items[ii][field] = text;
      scheduleSave();
    };
    tagEl.addEventListener("input", onEdit("eyebrow"));
    headEl.addEventListener("input", onEdit("headline"));
    bodyEl.addEventListener("input", onEdit("body"));
    tagEl.addEventListener("blur", () => enforceMax(tagEl, 24));
    headEl.addEventListener("blur", () => enforceMax(headEl, 120));
    node.querySelector(".item-remove").addEventListener("click", (e) => {
      e.stopPropagation();
      removeItem(ci, ii);
    });
    return node;
  }

  function renderStrip() {
    cardStrip.innerHTML = "";
    cards.forEach((c, i) => {
      const d = dotTpl.content.firstElementChild.cloneNode(true);
      d.dataset.index = i;
      d.querySelector(".strip-dot-idx").textContent = String(i + 1).padStart(2, "0");
      d.classList.toggle("active", i === activeCard);
      d.addEventListener("click", () => focusCard(i));
      // Hover-only quick-download icon
      const dl = document.createElement("span");
      dl.className = "strip-dot-dl";
      dl.setAttribute("aria-hidden", "true");
      dl.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 4v12m0 0l-4-4m4 4l4-4M5 20h14"/></svg>';
      dl.addEventListener("click", async (e) => {
        e.stopPropagation();
        if (!c.id || c.id.startsWith("_t")) {
          // Unsaved card — trigger a save first.
          await flushSave();
        }
        const card = cards[i];
        if (!card.id || card.id.startsWith("_t")) {
          alert("Save the story first to download this card.");
          return;
        }
        try {
          const r = await fetch(`/stories/${storyId}/cards/${card.id}/export`, { method: "POST" });
          if (!r.ok) throw new Error(`Export failed (${r.status})`);
          const blob = await r.blob();
          const cd = r.headers.get("content-disposition") || "";
          const m = cd.match(/filename="([^"]+)"/);
          const filename = m ? m[1] : `card-${String(i + 1).padStart(2, "0")}.png`;
          triggerDownload(blob, filename);
          const pos = String(i + 1).padStart(2, "0");
          showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2, "0")}`, filename);
        } catch (err) {
          console.error(err);
          alert(err.message || "Export failed");
        }
      });
      d.appendChild(dl);
      cardStrip.appendChild(d);
    });
  }

  function updateCardCount() {
    cardCount.textContent = `${String(activeCard + 1).padStart(2, "0")} / ${cards.length}`;
    addCardBtn.disabled = cards.length >= maxCards;
    delCardBtn.disabled = cards.length <= 1;
    const badge = stage.querySelector(".idx-badge");
    if (badge) badge.textContent = `${String(activeCard + 1).padStart(2, "0")} / ${String(cards.length).padStart(2, "0")}`;
  }

  function focusCard(i) {
    activeCard = Math.min(Math.max(0, i), cards.length - 1);
    renderStage();
  }

  // --- Mutators ----------------------------------------------------------
  function addCard() {
    if (cards.length >= maxCards) return;
    cards.push({ id: tmpId(), accent_override: null, items: [{ id: tmpId(), eyebrow: "", headline: "", body: "" }] });
    renderStage();
    scheduleSave();
  }

  function delCard() {
    if (cards.length <= 1) return;
    cards.pop();
    if (activeCard >= cards.length) {
      activeCard = cards.length - 1;
    }
    renderStage();
    scheduleSave();
  }

  function addItem(ci) {
    cards[ci].items.push({ id: tmpId(), eyebrow: "", headline: "", body: "" });
    renderStage();
    scheduleSave();
  }

  function removeItem(ci, ii) {
    if (cards[ci].items.length <= 1) return;
    cards[ci].items.splice(ii, 1);
    renderStage();
    scheduleSave();
  }

  function cycleAccent(ci) {
    const cur = cards[ci].accent_override ?? ci;
    cards[ci].accent_override = (cur + 1) % PALETTES[platform].length;
    renderStage();
    scheduleSave();
  }

  // --- Autosave ----------------------------------------------------------
  let saveTimer = null;
  let saveInFlight = null;
  let pendingPatch = null;

  function setSaveStatus(state, msg) {
    saveStatus.classList.remove("saving", "error");
    if (state === "saving") saveStatus.classList.add("saving");
    if (state === "error")  saveStatus.classList.add("error");
    saveStatus.textContent = msg || (state === "saving" ? "Saving…" : state === "error" ? "Save failed" : "Saved");
  }

  function buildPatch() {
    return {
      title: titleInput.value,
      caption: captionInput.value,
      brand: brandInput.value,
      date_mark: dateInput.value,
      theme_id: themeId,
      platform: platform,
      source_text: sourceInput.value,
      cards: cards.map(c => ({
        id: c.id.startsWith("_t") ? null : c.id,
        accent_override: c.accent_override,
        items: c.items.map(it => ({
          id: it.id.startsWith("_t") ? null : it.id,
          eyebrow: it.eyebrow,
          headline: it.headline,
          body: it.body,
        })),
      })),
    };
  }

  function scheduleSave() {
    setSaveStatus("saving");
    clearTimeout(saveTimer);
    saveTimer = setTimeout(flushSave, 600);
  }

  async function flushSave() {
    if (saveInFlight) {
      // Coalesce — chain a save after the current one completes.
      pendingPatch = buildPatch();
      return;
    }
    const patch = buildPatch();
    setSaveStatus("saving");
    saveInFlight = true;
    try {
      const res = await fetch(`/stories/${storyId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      });
      if (!res.ok) {
        const text = await res.text();
        setSaveStatus("error", `Save failed (${res.status})`);
        console.error("Autosave failed", res.status, text);
        return;
      }
      const data = await res.json();
      // The server may have created ids for previously tmp- items; we keep
      // tmp ids in the local model since they round-trip fine on the next
      // save (server drops the field, returns existing row).
      setSaveStatus("ok", data && data.id ? "Saved" : "Saved");
    } catch (err) {
      console.error(err);
      setSaveStatus("error", "Network error");
    } finally {
      saveInFlight = false;
      if (pendingPatch) {
        const p = pendingPatch;
        pendingPatch = null;
        // Fire the coalesced save on the next tick.
        setTimeout(flushSave, 0);
        void p;
      }
    }
  }

  // --- Structure + export -----------------------------------------------
  async function runStructure() {
    if (!sourceInput.value.trim()) {
      setStatus(structureStatus, "warn", "Add source text first");
      return;
    }
    structureBtn.disabled = true;
    setStatus(structureStatus, "", "Structuring…");
    // Save source first so the structure endpoint reads the latest text.
    await flushSave();
    try {
      const res = await fetch(`/stories/${storyId}/structure`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        setStatus(structureStatus, "error", data.detail || "Structure failed");
        return;
      }
      // Reload the page to pick up server-side card ids + structured content.
      window.location.reload();
    } catch (err) {
      console.error(err);
      setStatus(structureStatus, "error", "Network error");
    } finally {
      structureBtn.disabled = false;
    }
  }

  async function runExport() {
    exportBtn.disabled = true;
    setText(exportHint, "Preparing export…");
    try {
      const res = await fetch(`/stories/${storyId}/export`, { method: "POST" });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setText(exportHint, data.detail || `Export failed (${res.status})`);
        return;
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition") || "";
      const m = cd.match(/filename="?([^"]+)"?/);
      const filename = (m && m[1]) || "carousel.zip";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setText(exportHint, "Downloaded.");
    } catch (err) {
      console.error(err);
      setText(exportHint, "Network error");
    } finally {
      exportBtn.disabled = false;
    }
  }

  // --- Helpers -----------------------------------------------------------
  function setStatus(node, cls, text) {
    node.className = "source-status" + (cls ? " " + cls : "");
    node.textContent = text;
  }
  function setText(node, text) { node.textContent = text; }
  function setCE(node, text) { node.textContent = text == null ? "" : String(text); }
  function stripHtml(s) { return (s || "").replace(/\s+/g, " ").trim(); }
  function enforceMax(node, max) {
    const text = node.innerText;
    if (text.length > max) {
      node.textContent = text.slice(0, max);
    }
  }
  function updateCaptionCounter() {
    const len = captionInput.value.length;
    const max = parseInt(captionInput.maxLength, 10) || 0;
    captionCounter.textContent = `${len} / ${max}`;
    captionCounter.classList.toggle("over", max > 0 && len > max);
  }

  // --- Wiring ------------------------------------------------------------
  // Source + meta fields debounce into autosave.
  for (const el of [titleInput, brandInput, dateInput, sourceInput, captionInput]) {
    el.addEventListener("input", () => { updateCaptionCounter(); scheduleSave(); });
  }
  // Platform change requires a reload — caps and theme availability differ.
  platformSel.addEventListener("change", () => {
    platform = platformSel.value;
    // The server is the source of truth on max_cards; refetch via a quick PATCH.
    scheduleSave();
    flushSave().then(() => window.location.reload());
  });
  themeSel.addEventListener("change", () => {
    themeId = themeSel.value;
    document.body.className = `theme-${themeId}`;
    scheduleSave();
  });
  structureBtn.addEventListener("click", runStructure);
  exportBtn.addEventListener("click", () => openExportModal("all"));
  addCardBtn.addEventListener("click", addCard);
  delCardBtn.addEventListener("click", delCard);

  // --- Individual card export (modal + shortcut) ------------------------
  const exportModal       = document.getElementById("exportModal");
  const exportPicker      = document.getElementById("exportPicker");
  const exportPickerWrap  = document.getElementById("exportPickerWrap");
  const exportPickerCount = document.getElementById("exportPickerCount");
  const exportFilenameEl  = document.getElementById("exportFilename");
  const exportModalConfirm = document.getElementById("exportModalConfirm");
  const exportToast       = document.getElementById("exportToast");
  const exportToastTitle  = document.getElementById("exportToastTitle");
  const exportToastMeta   = document.getElementById("exportToastMeta");
  const exportToastDismiss = document.getElementById("exportToastDismiss");

  let exportScope = "all";   // "all" | "one"
  let exportSelectedCardIdx = 0;
  let toastTimer = 0;

  function slugify(s) {
    return (s || "").toString().toLowerCase()
      .normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }

  function buildExportFilename() {
    const storyTitle = (titleInput && titleInput.value) || "carousel";
    const dateMark = (dateInput && dateInput.value) || "";
    const titleSlug = slugify(storyTitle) || "carousel";
    const dateSlug = slugify(dateMark);
    const base = dateSlug ? `${titleSlug}-${dateSlug}` : titleSlug;
    if (exportScope === "all") return { name: base, ext: ".zip" };
    const idx = String(exportSelectedCardIdx + 1).padStart(2, "0");
    return { name: `${base}_card-${idx}`, ext: ".png" };
  }

  function refreshExportFilename() {
    if (!exportFilenameEl) return;
    const { name, ext } = buildExportFilename();
    exportFilenameEl.innerHTML = `<span class="export-filename-name">${name}</span><span class="export-filename-ext">${ext}</span>`;
  }

  function renderExportPicker() {
    if (!exportPicker) return;
    exportPicker.innerHTML = "";
    cards.forEach((card, i) => {
      const it = card.items[0] || {};
      const el = document.createElement("button");
      el.type = "button";
      el.className = "export-pick" + (i === exportSelectedCardIdx ? " is-active" : "");
      el.setAttribute("role", "option");
      el.setAttribute("aria-selected", i === exportSelectedCardIdx ? "true" : "false");
      el.dataset.idx = String(i);
      el.innerHTML = `
        <span class="export-pick-check" aria-hidden="true">✓</span>
        <span class="export-pick-idx">${String(i + 1).padStart(2, "0")} / ${String(cards.length).padStart(2, "0")}</span>
        <span class="export-pick-tag">${(it.eyebrow || "TAG").toString().toUpperCase()}</span>
        <span class="export-pick-h">${(it.headline || "Headline")}</span>
        <span class="export-pick-b">${(it.body || "").slice(0, 80)}</span>
      `;
      el.addEventListener("click", () => {
        exportSelectedCardIdx = i;
        renderExportPicker();
        refreshExportFilename();
      });
      exportPicker.appendChild(el);
    });
    if (exportPickerCount) {
      exportPickerCount.textContent = `${exportSelectedCardIdx + 1} of ${cards.length}`;
    }
  }

  function openExportModal(initialScope) {
    if (!exportModal) return;
    exportScope = initialScope || "all";
    exportSelectedCardIdx = Math.min(exportSelectedCardIdx, Math.max(0, cards.length - 1));
    for (const opt of exportModal.querySelectorAll(".export-scope-opt")) {
      const active = opt.dataset.scope === exportScope;
      opt.classList.toggle("is-active", active);
      opt.setAttribute("aria-checked", active ? "true" : "false");
    }
    if (exportPickerWrap) exportPickerWrap.hidden = exportScope !== "one";
    renderExportPicker();
    refreshExportFilename();
    exportModal.hidden = false;
    const activeOpt = exportModal.querySelector(".export-scope-opt.is-active");
    if (activeOpt) activeOpt.focus();
  }

  function closeExportModal() {
    if (!exportModal) return;
    exportModal.hidden = true;
    if (exportBtn) exportBtn.focus();
  }

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function showToast(title, meta) {
    if (!exportToast) return;
    if (exportToastTitle) exportToastTitle.textContent = title;
    if (exportToastMeta) exportToastMeta.textContent = meta || "";
    exportToast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { exportToast.hidden = true; }, 4000);
  }

  if (exportModal) {
    for (const el of exportModal.querySelectorAll("[data-modal-close]")) {
      el.addEventListener("click", closeExportModal);
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !exportModal.hidden) {
        e.preventDefault();
        closeExportModal();
      }
    });
    for (const opt of exportModal.querySelectorAll(".export-scope-opt")) {
      opt.addEventListener("click", () => {
        exportScope = opt.dataset.scope;
        for (const o of exportModal.querySelectorAll(".export-scope-opt")) {
          const active = o === opt;
          o.classList.toggle("is-active", active);
          o.setAttribute("aria-checked", active ? "true" : "false");
        }
        if (exportPickerWrap) exportPickerWrap.hidden = exportScope !== "one";
        refreshExportFilename();
      });
    }
    if (exportModalConfirm) {
      exportModalConfirm.addEventListener("click", async () => {
        exportModalConfirm.disabled = true;
        try {
          if (exportScope === "all") {
            const r = await fetch(`/stories/${storyId}/export`, { method: "POST" });
            if (!r.ok) throw new Error(`Export failed (${r.status})`);
            const blob = await r.blob();
            const { name, ext } = buildExportFilename();
            triggerDownload(blob, `${name}${ext}`);
            showToast("Downloaded all cards", `${name}${ext}`);
          } else {
            const card = cards[exportSelectedCardIdx];
            if (!card || !card.id || card.id.startsWith("_t")) {
              await flushSave();
            }
            const fresh = cards[exportSelectedCardIdx];
            if (!fresh || !fresh.id || fresh.id.startsWith("_t")) {
              throw new Error("Save the story first to export this card.");
            }
            const r = await fetch(`/stories/${storyId}/cards/${fresh.id}/export`, { method: "POST" });
            if (!r.ok) throw new Error(`Export failed (${r.status})`);
            const blob = await r.blob();
            const cd = r.headers.get("content-disposition") || "";
            const m = cd.match(/filename="([^"]+)"/);
            const filename = m ? m[1] : `${buildExportFilename().name}.png`;
            triggerDownload(blob, filename);
            const pos = String(exportSelectedCardIdx + 1).padStart(2, "0");
            showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2, "0")}`, filename);
          }
          closeExportModal();
        } catch (err) {
          console.error(err);
          alert(err.message || "Export failed");
        } finally {
          exportModalConfirm.disabled = false;
        }
      });
    }
    if (exportToastDismiss) {
      exportToastDismiss.addEventListener("click", () => {
        if (exportToast) exportToast.hidden = true;
        clearTimeout(toastTimer);
      });
    }
  }

  // ⌘⇧E / Ctrl⇧E — export active card (faster than opening the modal)
  async function exportActiveCard() {
    const card = cards[activeCard];
    if (!card) return;
    if (!card.id || card.id.startsWith("_t")) {
      await flushSave();
    }
    const fresh = cards[activeCard];
    if (!fresh || !fresh.id || fresh.id.startsWith("_t")) {
      alert("Save the story first to download this card.");
      return;
    }
    try {
      const r = await fetch(`/stories/${storyId}/cards/${fresh.id}/export`, { method: "POST" });
      if (!r.ok) throw new Error(`Export failed (${r.status})`);
      const blob = await r.blob();
      const cd = r.headers.get("content-disposition") || "";
      const m = cd.match(/filename="([^"]+)"/);
      const filename = m ? m[1] : `card-${String(activeCard + 1).padStart(2, "0")}.png`;
      triggerDownload(blob, filename);
      const pos = String(activeCard + 1).padStart(2, "0");
      showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2, "0")}`, filename);
    } catch (err) {
      console.error(err);
      alert(err.message || "Export failed");
    }
  }
  window.__exportActiveCard = exportActiveCard;

  // Keyboard nav: arrow keys move card focus when not in an editable field.
  document.addEventListener("keydown", (e) => {
    if (e.target && e.target.isContentEditable) return;
    if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT")) return;
    if (cards.length === 0) return;
    const active = $$("#cardStrip .strip-dot").findIndex(d => d.classList.contains("active"));
    const cur = active >= 0 ? active : 0;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      focusCard(Math.min(cur + 1, cards.length - 1));
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      focusCard(Math.max(cur - 1, 0));
    }
  });

  // Cmd/Ctrl-E export, Cmd/Ctrl-Shift-R structure — when not typing.
  // Cmd/Ctrl-Shift-E exports just the active card.
  document.addEventListener("keydown", (e) => {
    if (e.target && (e.target.isContentEditable || e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
    if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === "E" || e.key === "e")) {
      e.preventDefault();
      exportActiveCard();
    } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "e") {
      e.preventDefault();
      runExport();
    } else if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === "r") {
      e.preventDefault();
      runStructure();
    }
  });

  // First card strip dot starts active.
  // Init.
  renderStage();
  updateCaptionCounter();
  if (cards.length) focusCard(0);

  // Expose for tests / debugging only.
  window.__carouselEditor = { get cards() { return cards; } };
})();
