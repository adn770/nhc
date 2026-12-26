/**
 * hex_flower.js — Sub-hex flower exploration renderer.
 *
 * Renders the 19-cell hex flower for sub-hex exploration.
 * Follows the same canvas stack pattern as hex_map.js:
 * base (the land) → fog → entity → debug, drawn from state.sheet.
 *
 * Constants are larger than hex_map.js because the flower fills
 * the viewport with only 19 hexes instead of ~400.
 */

/* global WS */

const HEX_FLOWER_SIZE = 92;
const HEX_FLOWER_WIDTH = 2 * HEX_FLOWER_SIZE;
const HEX_FLOWER_HEIGHT = Math.sqrt(3) * HEX_FLOWER_SIZE;
const HEX_FLOWER_MARGIN = HEX_FLOWER_SIZE;
const FLOWER_CANVAS_SCALE = 2;

/* ------------------------------------------------------------------ */
/* Coordinate projection (flat-top axial, same as hex_map.js)         */
/* ------------------------------------------------------------------ */

let _flowerOriginX = 0;
let _flowerOriginY = 0;

function _flowerAxialToPixel(q, r) {
  const x = HEX_FLOWER_SIZE * 1.5 * q
    - _flowerOriginX + HEX_FLOWER_MARGIN + HEX_FLOWER_SIZE;
  const y = HEX_FLOWER_SIZE
    * (Math.sqrt(3) / 2 * q + Math.sqrt(3) * r)
    - _flowerOriginY + HEX_FLOWER_MARGIN + HEX_FLOWER_SIZE;
  return { x, y };
}

/* ------------------------------------------------------------------ */
/* HexFlower singleton                                                */
/* ------------------------------------------------------------------ */

const HexFlower = {
  _staticDrawn: false,
  _drawnSheet: null,
  _arrows: null,
  _playerPx: null,
  _arrowsVisible: false,
  _lastArrowCoord: null,
  // Macro hex of the flower currently painted on the static
  // canvases. When render() receives a state_flower for a
  // different macro, the base / fog layers are from
  // the WRONG flower and must be repainted -- otherwise the
  // @ glyph moves but the tiles below it stay stale, which is
  // the "always returns to the initial hexflower" bug.
  _lastMacro: null,

  /* ---- canvas management ---- */

  resize(pw, ph) {
    const lx = Math.ceil(pw + 2 * HEX_FLOWER_SIZE + 2 * HEX_FLOWER_MARGIN);
    const ly = Math.ceil(ph + 2 * HEX_FLOWER_SIZE + 2 * HEX_FLOWER_MARGIN);
    const cx = Math.ceil(lx * FLOWER_CANVAS_SCALE);
    const cy = Math.ceil(ly * FLOWER_CANVAS_SCALE);
    const container = document.getElementById("flower-container");
    const ids = [
      "flower-base-canvas", "flower-fog-canvas",
      "flower-entity-canvas", "flower-debug-canvas",
    ];
    container.style.width = `${lx}px`;
    container.style.height = `${ly}px`;
    for (const id of ids) {
      const c = document.getElementById(id);
      if (!c) continue;
      c.width = cx;
      c.height = cy;
      c.style.width = `${lx}px`;
      c.style.height = `${ly}px`;
    }
  },

  resetStatic() {
    this._staticDrawn = false;
    this._zoomApplied = false;
  },

  /* ---- hex drawing helpers ---- */

  _fillHex(ctx, cx, cy, size, color) {
    ctx.save();
    ctx.fillStyle = color;
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = Math.PI / 180 * (60 * i);
      const px = cx + size * Math.cos(a);
      const py = cy + size * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  },

  _punchHex(ctx, cx, cy) {
    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = Math.PI / 180 * (60 * i);
      const px = cx + HEX_FLOWER_SIZE * Math.cos(a);
      const py = cy + HEX_FLOWER_SIZE * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  },

  _drawPlayerAvatar(ctx, cx, cy) {
    ctx.save();
    ctx.font = `bold ${Math.round(HEX_FLOWER_SIZE * 0.6)}px monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#1a3a6b";
    ctx.lineJoin = "round";
    ctx.strokeText("@", cx, cy);
    ctx.fillStyle = "#999999";
    ctx.fillText("@", cx, cy);
    ctx.restore();
  },

  /** The flower without the renderer: colours and letters. */
  _drawPlain(state, baseCtx, fogCtx) {
    baseCtx.save();
    baseCtx.scale(FLOWER_CANVAS_SCALE, FLOWER_CANVAS_SCALE);
    baseCtx.font = `bold ${Math.round(HEX_FLOWER_SIZE * 0.5)}px monospace`;
    baseCtx.textAlign = "center";
    baseCtx.textBaseline = "middle";
    for (const cell of state.cells) {
      const g = BIOME_GLYPH[cell.biome] || BIOME_GLYPH.greenlands;
      const { x, y } = _flowerAxialToPixel(cell.q, cell.r);
      this._fillHex(baseCtx, x, y, HEX_FLOWER_SIZE, g.bg);
      baseCtx.fillStyle = g.fg;
      baseCtx.fillText(g.c, x, y);
    }
    baseCtx.restore();
    fogCtx.fillStyle = "#d9cfb9";
    fogCtx.fillRect(0, 0, fogCtx.canvas.width, fogCtx.canvas.height);
  },

  /* ---- direction arrows ---- */

  _ensureArrows() {
    if (this._arrows) return this._arrows;
    const hud = document.getElementById("flower-hud");
    if (!hud) return [];
    const dirs = [
      { dq: 0, dr: -1, rot: 0, key: "8" },
      { dq: 1, dr: -1, rot: 60, key: "9" },
      { dq: 1, dr: 0, rot: 120, key: "3" },
      { dq: 0, dr: 1, rot: 180, key: "2" },
      { dq: -1, dr: 1, rot: 240, key: "1" },
      { dq: -1, dr: 0, rot: 300, key: "7" },
    ];
    const arrows = dirs.map(d => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hex-arrow";
      btn.innerHTML = `<svg viewBox="0 0 64 64" width="64" height="64">
        <g transform="rotate(${d.rot} 32 32)">
          <path d="M 32 4 L 58 58 L 32 44 L 6 58 Z"
                fill="rgba(200,180,120,0.7)"
                stroke="rgba(60,40,10,0.8)" stroke-width="2"/>
        </g>
        <text x="32" y="36" text-anchor="middle"
              dominant-baseline="central"
              fill="rgba(60,40,10,0.9)"
              font-size="16" font-weight="bold">${d.key}</text>
      </svg>`;
      btn.dataset.dq = String(d.dq);
      btn.dataset.dr = String(d.dr);
      btn.style.display = "none";
      btn.addEventListener("click", () => {
        if (typeof WS !== "undefined") {
          WS.send({
            type: "action",
            intent: "flower_step",
            data: [d.dq, d.dr],
          });
        }
      });
      hud.appendChild(btn);
      return btn;
    });
    const container = document.getElementById("flower-container");
    if (container) {
      container.addEventListener("mousemove", (ev) => {
        if (!this._playerPx) return;
        const rect = container.getBoundingClientRect();
        // Convert screen coords to canvas coords by dividing
        // out the CSS zoom scale.
        const scale = (typeof GameMap !== "undefined")
          ? (GameMap._zoomSteps[GameMap._zoomLevel] || 1) : 1;
        const mx = (ev.clientX - rect.left) / scale;
        const my = (ev.clientY - rect.top) / scale;
        const dx = mx - this._playerPx.x;
        const dy = my - this._playerPx.y;
        const near = (dx * dx + dy * dy)
          <= (HEX_FLOWER_SIZE * 4) * (HEX_FLOWER_SIZE * 4);
        for (const a of arrows) {
          a.style.display = near ? "" : "none";
        }
      });
      // Click on the player glyph → enter feature (hex_enter).
      container.addEventListener("click", (ev) => {
        if (!this._playerPx) return;
        const rect = container.getBoundingClientRect();
        const scale = (typeof GameMap !== "undefined")
          ? (GameMap._zoomSteps[GameMap._zoomLevel] || 1) : 1;
        const mx = (ev.clientX - rect.left) / scale;
        const my = (ev.clientY - rect.top) / scale;
        const dx = mx - this._playerPx.x;
        const dy = my - this._playerPx.y;
        if (dx * dx + dy * dy
            <= HEX_FLOWER_SIZE * HEX_FLOWER_SIZE) {
          WS.send({
            type: "action", intent: "hex_enter", data: null,
          });
        }
      });
      container.addEventListener("mouseleave", () => {
        for (const a of arrows) a.style.display = "none";
      });
    }
    this._arrows = arrows;
    return arrows;
  },

  _positionArrows(playerCoord, playerPx) {
    const arrows = this._ensureArrows();
    for (const btn of arrows) {
      const dq = parseInt(btn.dataset.dq, 10);
      const dr = parseInt(btn.dataset.dr, 10);
      const ox = HEX_FLOWER_SIZE * 1.5 * dq;
      const oy = HEX_FLOWER_SIZE
        * (Math.sqrt(3) / 2 * dq + Math.sqrt(3) * dr);
      btn.style.left = `${playerPx.x + 1.5 * ox}px`;
      btn.style.top = `${playerPx.y + 1.5 * oy}px`;
    }
    this._lastArrowCoord = { q: playerCoord.q, r: playerCoord.r };
  },

  /* ---- centering & auto-fit zoom ---- */

  _centerOnPlayer() {
    if (!this._playerPx) return;
    const zone = document.getElementById("map-zone");
    const container = document.getElementById("flower-container");
    if (!zone || !container) return;
    const scale = (typeof GameMap !== "undefined")
      ? (GameMap._zoomSteps[GameMap._zoomLevel] || 1) : 1;
    const px = this._playerPx.x * scale;
    const py = this._playerPx.y * scale;
    const z = zone.getBoundingClientRect();
    const c = container.getBoundingClientRect();
    const offsetX = (c.left - z.left) + zone.scrollLeft;
    const offsetY = (c.top - z.top) + zone.scrollTop;
    zone.scrollTo({
      left: Math.max(0, offsetX + px - zone.clientWidth / 2),
      top: Math.max(0, offsetY + py - zone.clientHeight / 2),
      behavior: "auto",
    });
  },

  _autoFitZoom() {
    const zone = document.getElementById("map-zone");
    const container = document.getElementById("flower-container");
    if (!zone || !container || typeof GameMap === "undefined") return;
    // User already has a remembered zoom for this view -- apply
    // it and skip the fit (setActiveView will have done this
    // before we got here in the happy path; keep this here for
    // callers that hit _autoFitZoom directly).
    if ("flower" in GameMap._zoomByView) {
      GameMap._applyScaleToContainer(
        "flower", GameMap._zoomByView.flower,
      );
      if (typeof Input !== "undefined") Input._updateZoomLabel();
      return;
    }
    // Use the actual hex content extent (pixel_width/height from
    // the state + one hex diameter for edge radii) instead of the
    // full padded container size — maximises the fit.
    const contentW = (this._contentW || 400) + HEX_FLOWER_WIDTH;
    const contentH = (this._contentH || 400) + HEX_FLOWER_HEIGHT;
    const zw = zone.clientWidth;
    const zh = zone.clientHeight;
    const fitScale = Math.min(zw / contentW, zh / contentH, 2.0);
    // Pick the largest zoom step that fits
    const steps = GameMap._zoomSteps;
    let best = 0;
    for (let i = 0; i < steps.length; i++) {
      if (steps[i] <= fitScale + 0.01) best = i;
    }
    GameMap._recordAutoFit("flower", best);
    GameMap._applyScaleToContainer("flower", best);
    if (typeof Input !== "undefined") Input._updateZoomLabel();
  },

  /* ---- main render ---- */

  async render(state) {
    // Nothing is awaited after this, so that two calls never mix.
    const draw = await hexSheetDrawer();
    const base = document.getElementById("flower-base-canvas");
    const fog = document.getElementById("flower-fog-canvas");
    const ent = document.getElementById("flower-entity-canvas");
    if (!base || !fog || !ent) return;
    const baseCtx = base.getContext("2d");
    const fogCtx = fog.getContext("2d");
    const entCtx = ent.getContext("2d");

    // Flower switch invalidates the static canvases. Detect it
    // here rather than piggybacking on state_hex transitions,
    // because the state_hex handler order was fragile: hex_map.js
    // hid the container before hex_flower.js could observe it and
    // reset. Keying off the payload's macro_hex is order-
    // independent and also handles flower -> flower hops that
    // never pass through state_hex (first-visit auto-enter).
    const newMacro = state.macro_hex;
    if (newMacro
        && this._lastMacro
        && (this._lastMacro.q !== newMacro.q
            || this._lastMacro.r !== newMacro.r)) {
      this.resetStatic();
    }
    if (newMacro) this._lastMacro = newMacro;

    _flowerOriginX = state.pixel_origin_x || 0;
    _flowerOriginY = state.pixel_origin_y || 0;
    const pw = state.pixel_width || 0;
    const ph = state.pixel_height || 0;
    this._contentW = pw;
    this._contentH = ph;

    // The sheet changes, too, when a search uncovers something.
    if (!this._staticDrawn || this._drawnSheet !== state.sheet) {
      this.resize(pw, ph);
      try {
        if (!draw) throw new Error("no renderer");
        draw(state.sheet, base, FLOWER_CANVAS_SCALE, "land");
        draw(state.sheet, fog, FLOWER_CANVAS_SCALE, "fog");
      } catch (err) {
        if (draw) console.warn("[hexmap]", err);
        this._drawPlain(state, baseCtx, fogCtx);
      }
      this._staticDrawn = true;
      this._drawnSheet = state.sheet;
    }

    /* -- fog punch: every revealed cell, each time (<= 19) -- */
    fogCtx.save();
    fogCtx.scale(FLOWER_CANVAS_SCALE, FLOWER_CANVAS_SCALE);
    for (const cell of state.cells) {
      if (!cell.revealed) continue;
      const { x, y } = _flowerAxialToPixel(cell.q, cell.r);
      this._punchHex(fogCtx, x, y);
    }
    fogCtx.restore();

    if (state.player) {
      Sky.overHexes(document.getElementById("flower-sky-layer"), state.sky,
                    _flowerAxialToPixel, HEX_FLOWER_SIZE,
                    base.offsetWidth, base.offsetHeight,
                    _flowerAxialToPixel(state.player.q, state.player.r));
    }

    /* -- entity layer -- */
    entCtx.save();
    entCtx.clearRect(0, 0, ent.width, ent.height);
    entCtx.scale(FLOWER_CANVAS_SCALE, FLOWER_CANVAS_SCALE);
    if (state.player) {
      const { x, y } = _flowerAxialToPixel(
        state.player.q, state.player.r,
      );
      this._playerPx = { x, y };
      this._drawPlayerAvatar(entCtx, x, y);
      this._positionArrows(state.player, this._playerPx);
    }
    entCtx.restore();

    // Auto-fit zoom on first render; center on every render.
    if (!this._zoomApplied) {
      this._autoFitZoom();
      this._zoomApplied = true;
    }
    this._centerOnPlayer();
  },
};

/* ---- WebSocket integration ---- */
if (typeof WS !== "undefined") {
  WS.on("state_flower", (msg) => {
    const hexC = document.getElementById("hex-container");
    const flowerC = document.getElementById("flower-container");
    const mapC = document.getElementById("map-container");
    const loginScreen = document.getElementById("login-screen");
    if (hexC) hexC.classList.add("hidden");
    if (mapC) mapC.classList.add("hidden");
    if (loginScreen) loginScreen.classList.add("hidden");
    if (flowerC) flowerC.classList.remove("hidden");
    /* eslint-disable no-undef */
    if (typeof FlowerInputActive !== "undefined") {
      FlowerInputActive = true;
      HexInputActive = false;
    }
    if (typeof HexGameActive !== "undefined") {
      HexGameActive = true;
    }
    /* eslint-enable no-undef */
    // Restore the flower view's remembered zoom (no-op on first
    // entry -- auto-fit in render() will stamp the initial value).
    if (typeof GameMap !== "undefined") GameMap.setActiveView("flower");
    HexFlower.render(msg);
    // Switch to flower toolbar.
    if (typeof Input !== "undefined") Input.setToolbarMode("flower");
    // Dismiss the loading spinner (same as state_hex handler)
    if (typeof NHC !== "undefined") {
      NHC.waitingForFloor = false;
      NHC.hideLoading();
    }
  });

  WS.on("state_hex", () => {
    // Disable flower input when the server reports the player
    // is back on the overland. Hiding the container, resetting
    // HexMap._scrolledOnce, and invalidating the flower's static
    // canvases are handled elsewhere (hex_map.js's state_hex
    // handler for the first two; HexFlower.render's macro-change
    // check for the third). The older visibility-gated
    // resetStatic() lived here but silently dropped every time
    // hex_map.js's listener ran first and hid the container --
    // which is the default, since index.html loads hex_map.js
    // before hex_flower.js.
    /* eslint-disable no-undef */
    if (typeof FlowerInputActive !== "undefined") {
      FlowerInputActive = false;
    }
    /* eslint-enable no-undef */
  });
}
