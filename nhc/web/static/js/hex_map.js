/**
 * Overland hexcrawl renderer.
 *
 * Consumes ``state_hex`` WebSocket payloads and paints a canvas
 * stack (base → fog → entities → debug) above the same map-container
 * used by the dungeon view. The land and the fog are drawn by the
 * Rust renderer from ``state.sheet`` (crates/nhc-render/src/hexmap);
 * without the WASM bundle, by solid colour cells with a glyph.
 *
 * Conventions:
 * - Flat-top axial coords; q steps SE, r steps S.
 * - Pixel projection matches nhc/hexcrawl/coords.py:to_pixel:
 *     x = size * 1.5 * q
 *     y = size * (sqrt(3)/2 * q + sqrt(3) * r)
 */

const HEX_SIZE = 36;            // hex radius (centre → corner), logical px
const HEX_WIDTH = 2 * HEX_SIZE;                 // corner-to-corner
const HEX_MARGIN = HEX_SIZE;    // padding on all four sides

// Canvas pixels to a logical one, so that the map stays sharp when
// it is zoomed in.
const CANVAS_SCALE = 3;

let _hexDrawer = null;

/** What draws the hex sheets, for this map and the flower's: null if
 * the WASM bundle does not load. */
function hexSheetDrawer() {
  if (_hexDrawer === null) {
    const version = document
      .querySelector('meta[name="static-version"]')
      ?.getAttribute("content") || "0";
    _hexDrawer = import(`/static/js/floor_ir_renderer.js?v=${version}`)
      .then(mod => mod.hexSheetDrawer())
      .catch(err => {
        console.warn("[hexmap] no renderer, drawing plain hexes", err);
        return null;
      });
  }
  return _hexDrawer;
}

/** Plain hexes, for when the renderer can't be loaded. */
const BIOME_GLYPH = {
  greenlands: {fg: "#5a8a4e", bg: "#2a3a1e", c: "."},
  drylands:   {fg: "#a08840", bg: "#3a3220", c: "."},
  sandlands:  {fg: "#c0a868", bg: "#4a3e22", c: "."},
  icelands:   {fg: "#a8c0d0", bg: "#283038", c: "~"},
  deadlands:  {fg: "#6a6858", bg: "#2a2824", c: "x"},
  forest:     {fg: "#3a7844", bg: "#1a2e22", c: "T"},
  mountain:   {fg: "#8a8480", bg: "#2a2826", c: "^"},
  hills:      {fg: "#8a9a5a", bg: "#2a3020", c: "n"},
  marsh:      {fg: "#5a7a52", bg: "#1a2a1e", c: "~"},
  swamp:      {fg: "#3a4a34", bg: "#141e14", c: "="},
  water:      {fg: "#3c64a0", bg: "#102040", c: "≈"},
};

/** Raw axial → pixel without any canvas offset. */
function _rawAxialToPixel(q, r, size = HEX_SIZE) {
  return {
    x: size * 1.5 * q,
    y: size * (Math.sqrt(3) / 2 * q + Math.sqrt(3) * r),
  };
}

/** Pixel origin offset from the server (min_x, min_y of all hex
 * centres). Set on each render so axialToPixel produces canvas-
 * relative coords with uniform HEX_MARGIN padding. */
let _pixelOriginX = 0;
let _pixelOriginY = 0;

/** Current CSS zoom scale on the hex container. */
function _hexZoomScale() {
  if (typeof GameMap !== "undefined") {
    return GameMap._zoomSteps[GameMap._zoomLevel] || 1;
  }
  return 1;
}

/** Convert screen-relative mouse coords (from getBoundingClientRect)
 * to canvas-relative coords, accounting for CSS zoom scale. */
function _screenToCanvas(mx, my) {
  const s = _hexZoomScale();
  return {x: mx / s, y: my / s};
}

/** Axial (q, r) → pixel (x, y) for the centre of the hex,
 * offset so the top-left hex sits at (HEX_MARGIN, HEX_MARGIN). */
function axialToPixel(q, r, size = HEX_SIZE) {
  const raw = _rawAxialToPixel(q, r, size);
  return {
    x: raw.x - _pixelOriginX + HEX_MARGIN + HEX_SIZE,
    y: raw.y - _pixelOriginY + HEX_MARGIN + HEX_SIZE,
  };
}

const HexMap = {
  /** The sheet that is on the canvases. */
  _drawnSheet: null,

  /** Cached DOM references for the 6 direction arrow buttons. */
  _arrows: null,

  /** Last known player pixel + show state for the arrow ring. */
  _playerPx: null,
  _arrowsVisible: false,

  /** True while the pointer is over one of the arrow buttons.
   * Prevents the container's mouseleave from hiding the ring
   * mid-hover (the button captures pointer events so the
   * container thinks the cursor left it). */
  _pointerOnArrow: false,

  /** Scroll the player into view exactly once per hex-mode
   * session so the overland doesn't open with the player off to
   * one corner. Re-armed when the view leaves and returns. */
  _scrolledOnce: false,
  _lastState: null,

  /** True after the static layers (the land and the fog)
   * have been drawn for this world. Reset on
   * game restart / dungeon re-entry. */
  _staticDrawn: false,

  /** Set of "(q,r)" keys for hexes already punched through
   * the fog canvas. Lets us punch incrementally instead of
   * redrawing the entire fog layer each turn. */
  _punchedHexes: new Set(),

  /** Hover threshold: arrows appear when the pointer lies inside
   * this many px of the player hex centre. The arrow centres sit
   * at 1.5 * neighbour_offset (i.e. the far edge of the next hex)
   * which is ~2.6 hex-radii away, so bump this a little to keep
   * them visible while the cursor is on them. */
  _HOVER_RADIUS: HEX_SIZE * 4.0,

  /** Last player coord the arrow ring was positioned for. Lets
   * us skip reposition work when the player hasn't moved. */
  _lastArrowCoord: null,




  /** Lazily build the six arrow button DOM nodes and attach the
   * mouse handlers once. Subsequent renders only update positions. */
  _ensureArrows() {
    if (this._arrows) return this._arrows;
    const hud = document.getElementById("hex-hud");
    const container = document.getElementById("hex-container");
    if (!hud || !container) return null;
    // Directions match NEIGHBOR_OFFSETS order in coords.py:
    //   N, NE, SE, S, SW, NW. rot is the CSS rotation applied
    //   inside the SVG so the base "up" shape points the right
    //   way. Rotation is 0 / 60 / 120 / 180 / 240 / 300 degrees
    //   for a flat-top hex grid.
    const dirs = [
      {dq: 0,  dr: -1, rot: 0,   key: "8", title: "North (8/k)"},
      {dq: 1,  dr: -1, rot: 60,  key: "9", title: "North-east (9/u)"},
      {dq: 1,  dr: 0,  rot: 120, key: "3", title: "South-east (3/n)"},
      {dq: 0,  dr: 1,  rot: 180, key: "2", title: "South (2/j)"},
      {dq: -1, dr: 1,  rot: 240, key: "1", title: "South-west (1/b)"},
      {dq: -1, dr: 0,  rot: 300, key: "7", title: "North-west (7/y)"},
    ];
    const svgMarkup = (rot, key) => (
      '<svg viewBox="0 0 64 64" width="64" height="64"' +
      ' xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      `<g transform="rotate(${rot} 32 32)">` +
      '<path d="M 32 4 L 58 58 L 32 44 L 6 58 Z"' +
      ' fill="#5c9cff" fill-opacity="0.28"' +
      ' stroke="#1b2f5c" stroke-width="2.5"' +
      ' stroke-linejoin="round"/>' +
      '<path d="M 32 4 L 32 44"' +
      ' stroke="#1b2f5c" stroke-width="2" stroke-linecap="round"/>' +
      "</g>" +
      // Number label: counter-rotate so it stays upright
      // regardless of arrow direction. Positioned near the
      // centre of the delta shape.
      `<text x="32" y="36" text-anchor="middle"` +
      ` dominant-baseline="central"` +
      ` font-size="14" font-weight="bold" font-family="monospace"` +
      ` fill="#a0c4ff" fill-opacity="0.9"` +
      ` stroke="#0a1428" stroke-width="2" paint-order="stroke">` +
      `${key}</text></svg>`
    );
    const arrows = dirs.map(d => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "hex-arrow";
      btn.innerHTML = svgMarkup(d.rot, d.key);
      btn.title = d.title;
      btn.dataset.dq = String(d.dq);
      btn.dataset.dr = String(d.dr);
      btn.style.display = "none";
      btn.addEventListener("click", ev => {
        ev.preventDefault();
        ev.stopPropagation();
        WS.send({
          type: "action", intent: "hex_step",
          data: [d.dq, d.dr],
        });
      });
      // While the pointer is on an arrow the button itself is
      // the target and the container's mousemove/mouseleave no
      // longer fire. Force the ring to stay visible through the
      // click.
      btn.addEventListener("mouseenter", () => {
        this._pointerOnArrow = true;
        this._setArrowsVisible(true);
      });
      btn.addEventListener("mouseleave", () => {
        this._pointerOnArrow = false;
        // Re-evaluate on the next container mousemove; if the
        // cursor lands back in the canvas area the proximity
        // check will decide. If it goes outside the container
        // entirely, the container's mouseleave below hides.
      });
      hud.appendChild(btn);
      return btn;
    });
    // Track pointer over the WHOLE container (canvas stack). The
    // hud overlay has pointer-events: none so it doesn't swallow
    // the mousemove; the buttons themselves re-enable pointer
    // events so their clicks still land.
    container.addEventListener("mousemove", ev => {
      if (!this._playerPx) return;
      const rect = container.getBoundingClientRect();
      const {x: mx, y: my} = _screenToCanvas(
        ev.clientX - rect.left, ev.clientY - rect.top);
      const dx = mx - this._playerPx.x;
      const dy = my - this._playerPx.y;
      const near = (dx * dx + dy * dy)
        <= (this._HOVER_RADIUS * this._HOVER_RADIUS);
      this._setArrowsVisible(near);
    });
    container.addEventListener("mouseleave", () => {
      // Keep the ring up while the cursor is hovering one of
      // the arrow buttons -- that counts as "near".
      if (this._pointerOnArrow) return;
      this._setArrowsVisible(false);
    });
    this._arrows = arrows;
    return arrows;
  },

  /** Scroll #map-zone so the player pixel lands in the middle of
   * the viewport. Called once on game start / reload. */
  _centerOnPlayer() {
    if (!this._playerPx) return;
    const zone = document.getElementById("map-zone");
    const container = document.getElementById("hex-container");
    if (!zone || !container) return;
    const scale = _hexZoomScale();
    // Player canvas coords → scaled screen coords.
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
    const container = document.getElementById("hex-container");
    if (!zone || !container || typeof GameMap === "undefined") return;
    // User already has a remembered zoom for the hex view -- use
    // that instead of re-fitting (setActiveView will typically
    // have applied it already; keep this branch for direct
    // callers).
    if ("hex" in GameMap._zoomByView) {
      GameMap._applyScaleToContainer("hex", GameMap._zoomByView.hex);
      if (typeof Input !== "undefined") Input._updateZoomLabel();
      return;
    }
    // Zoom to 2.5x and center on the player so the current tile
    // is visible when switching from flower to hex map view.
    const steps = GameMap._zoomSteps;
    const targetScale = 2.5;
    let best = steps.length - 1;
    for (let i = 0; i < steps.length; i++) {
      if (steps[i] >= targetScale - 0.01) { best = i; break; }
    }
    GameMap._recordAutoFit("hex", best);
    GameMap._applyScaleToContainer("hex", best);
    if (typeof Input !== "undefined") Input._updateZoomLabel();
  },

  _setArrowsVisible(on) {
    if (!this._arrows) return;
    if (this._arrowsVisible === on) return;
    this._arrowsVisible = on;
    for (const btn of this._arrows) {
      btn.style.display = on ? "flex" : "none";
    }
  },

  _positionArrows(playerCoord, playerPx) {
    // Skip the style writes when the player hasn't moved; the
    // arrows stay anchored to their HUD-relative pixel offsets
    // across canvas repaints.
    if (this._lastArrowCoord
        && this._lastArrowCoord.q === playerCoord.q
        && this._lastArrowCoord.r === playerCoord.r) {
      return;
    }
    const arrows = this._ensureArrows();
    if (!arrows) return;
    for (const btn of arrows) {
      const dq = parseInt(btn.dataset.dq, 10);
      const dr = parseInt(btn.dataset.dr, 10);
      // Place the arrow centre at the neighbour's far edge (the
      // edge of the next hex that is farther from the player).
      // 1.5x the per-axis pixel offset to the neighbour centre.
      const ox = HEX_SIZE * 1.5 * dq;
      const oy = HEX_SIZE * (Math.sqrt(3) / 2 * dq + Math.sqrt(3) * dr);
      btn.style.left = `${playerPx.x + 1.5 * ox}px`;
      btn.style.top = `${playerPx.y + 1.5 * oy}px`;
    }
    this._lastArrowCoord = {q: playerCoord.q, r: playerCoord.r};
  },

  /** Cached output of the last resize(); avoids assigning width/
   * height (a canvas reset that flashes the view) when the map
   * dimensions haven't changed. */
  _sizedTo: null,

  /** Resize all five hex canvases to ``pixelW × pixelH`` plus
   * hex-margin padding. No-op when the pixel box would be the
   * same as the last call -- assigning canvas.width even to the
   * same value clears the canvas. */
  resize(pixelW, pixelH) {
    // Logical dimensions (used for CSS container size).
    const lx = Math.ceil(pixelW + 2 * HEX_SIZE + 2 * HEX_MARGIN);
    const ly = Math.ceil(pixelH + 2 * HEX_SIZE + 2 * HEX_MARGIN);
    if (this._sizedTo
        && this._sizedTo.lx === lx
        && this._sizedTo.ly === ly) {
      return;
    }
    this._sizedTo = {lx, ly};
    // Canvas internal resolution: logical * CANVAS_SCALE.
    const cx = Math.ceil(lx * CANVAS_SCALE);
    const cy = Math.ceil(ly * CANVAS_SCALE);
    const container = document.getElementById("hex-container");
    if (container) {
      container.style.width = `${lx}px`;
      container.style.height = `${ly}px`;
    }
    const canvases = [
      "hex-base-canvas", "hex-fog-canvas", "hex-entity-canvas",
      "hex-debug-canvas",
    ];
    canvases.forEach(id => {
      const c = document.getElementById(id);
      if (!c) return;
      c.width = cx;
      c.height = cy;
      // CSS size matches logical size; the extra canvas pixels
      // give us higher resolution within the same visual area.
      c.style.width = `${lx}px`;
      c.style.height = `${ly}px`;
    });
  },

  /** Main entry point, called on every state_hex payload.
   *
   * The land and the fog are drawn when the sheet is another.
   * Other calls just punch newly-revealed hexes through the fog
   * and reposition the player glyph — no full redraw. */
  async render(state) {
    this._lastState = state;
    // Nothing is awaited after this, so that two calls never mix.
    const draw = await hexSheetDrawer();

    const base = document.getElementById("hex-base-canvas");
    const fog = document.getElementById("hex-fog-canvas");
    const ent = document.getElementById("hex-entity-canvas");
    if (!base || !fog || !ent) return;
    const baseCtx = base.getContext("2d");
    const fogCtx = fog.getContext("2d");
    const entCtx = ent.getContext("2d");
    if (!baseCtx || !fogCtx || !entCtx) return;

    _pixelOriginX = state.pixel_origin_x || 0;
    _pixelOriginY = state.pixel_origin_y || 0;
    const pw = state.pixel_width || 0;
    const ph = state.pixel_height || 0;
    this._contentW = pw;
    this._contentH = ph;

    if (!this._staticDrawn || this._drawnSheet !== state.sheet) {
      this.resize(pw, ph);
      try {
        if (!draw) throw new Error("no renderer");
        draw(state.sheet, base, CANVAS_SCALE, "land");
        draw(state.sheet, fog, CANVAS_SCALE, "fog");
      } catch (err) {
        if (draw) console.warn("[hexmap]", err);
        this._drawPlain(state, baseCtx, fogCtx);
      }
      this._punchedHexes.clear();
      this._staticDrawn = true;
      this._drawnSheet = state.sheet;
    }

    // ── Incremental fog: punch only newly-revealed hexes ──
    fogCtx.save();
    fogCtx.scale(CANVAS_SCALE, CANVAS_SCALE);
    for (const cell of state.cells) {
      if (!cell.revealed) continue;
      const key = `${cell.q},${cell.r}`;
      if (this._punchedHexes.has(key)) continue;
      const {x, y} = axialToPixel(cell.q, cell.r);
      this._punchHex(fogCtx, x, y);
      this._punchedHexes.add(key);
    }
    fogCtx.restore();

    if (state.player) {
      const {lx, ly} = this._sizedTo;
      Sky.overHexes(document.getElementById("hex-sky-layer"), state.sky,
                    axialToPixel, HEX_SIZE, lx, ly,
                    axialToPixel(state.player.q, state.player.r));
    }

    // ── Entity layer: player glyph (redrawn each turn) ──
    entCtx.save();
    // clearRect needs real canvas pixels (no transform).
    entCtx.clearRect(0, 0, ent.width, ent.height);
    entCtx.scale(CANVAS_SCALE, CANVAS_SCALE);
    if (state.player) {
      const {x, y} = axialToPixel(state.player.q, state.player.r);
      this._playerPx = {x, y};
      this._drawPlayerAvatar(entCtx, x, y);
      this._positionArrows(state.player, this._playerPx);
      if (!this._scrolledOnce) {
        this._autoFitZoom();
        this._scrolledOnce = true;
      }
      this._centerOnPlayer();
    }
    entCtx.restore();
  },

  /** Draw the player "@" glyph on the entity canvas. */
  _drawPlayerAvatar(ctx, cx, cy) {
    ctx.save();
    ctx.font = "bold 32px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    // Outline stroke
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#1a3a6b";
    ctx.lineJoin = "round";
    ctx.strokeText("@", cx, cy);
    // Fill
    ctx.fillStyle = "#999999";
    ctx.fillText("@", cx, cy);
    ctx.restore();
  },

  /** The map without the renderer: colours and letters. */
  _drawPlain(state, baseCtx, fogCtx) {
    baseCtx.save();
    baseCtx.scale(CANVAS_SCALE, CANVAS_SCALE);
    for (const cell of state.cells) {
      const {x, y} = axialToPixel(cell.q, cell.r);
      this._drawGlyphFallback(baseCtx, cell, x, y);
    }
    baseCtx.restore();
    fogCtx.fillStyle = "#d9cfb9";
    fogCtx.fillRect(0, 0, fogCtx.canvas.width, fogCtx.canvas.height);
  },

  _drawGlyphFallback(ctx, cell, x, y) {
    const g = BIOME_GLYPH[cell.biome] || BIOME_GLYPH.greenlands;
    ctx.fillStyle = g.bg;
    this._fillHex(ctx, x, y, g.bg);
    ctx.fillStyle = g.fg;
    ctx.font = "bold 24px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(g.c, x, y);
  },

  _fillHex(ctx, cx, cy, color) {
    ctx.save();
    ctx.fillStyle = color;
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = Math.PI / 180 * (60 * i);
      const px = cx + HEX_SIZE * Math.cos(a);
      const py = cy + HEX_SIZE * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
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
      const px = cx + HEX_SIZE * Math.cos(a);
      const py = cy + HEX_SIZE * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  },
};

// Key bindings (standard hex-roguelike diagonals for flat-top hexes):
//   y = NW    k = N    u = NE
//   b = SW    j = S    n = SE
//   e = enter the feature on the current hex (settlement, dungeon)
//   l = leave the current dungeon back to the overland
//   r = rest (skip a day)
const HEX_KEY_TO_DIR = {
  // Vi keys
  "k": [0, -1],   // N
  "u": [1, -1],   // NE
  "n": [1, 0],    // SE
  "j": [0, 1],    // S
  "b": [-1, 1],   // SW
  "y": [-1, 0],   // NW
  // Numpad layout: 7=NW 8=N 9=NE / 1=SW 2=S 3=SE
  "7": [-1, 0],   // NW
  "8": [0, -1],   // N
  "9": [1, -1],   // NE
  "1": [-1, 1],   // SW
  "2": [0, 1],    // S
  "3": [1, 0],    // SE
};

// Two flags:
// - HexGameActive: true as soon as a state_hex has ever arrived;
//   never cleared until page reload. Gates the Escape-to-exit key.
// - HexInputActive: true only while the overland view is on screen
//   (i.e. the player is not inside a dungeon). Gates the movement
//   keybinds whose letters collide with dungeon bindings.
let HexGameActive = false;
let HexInputActive = false;
let FlowerInputActive = false;

function setHexInputActive(on) {
  HexInputActive = on;
}

function hexKeyHandler(ev) {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const tag = (ev.target?.tagName || "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA") return;
  const key = ev.key;

  // The Shift-L binding now lives in input.js KEY_MAP, gated by
  // Input._allowedOnView so it only fires on views whose toolbar
  // carries flower_exit (flower + site in the current model).
  // A second handler here would double-fire the WS action --
  // that's how pressing L on the site sent both hex_exit AND
  // flower_exit in the same tick until this block was removed.
  //
  // Shift+F panic-flees a dungeon from anywhere at a HP/clock
  // cost. Mirrors the terminal binding in input.py so muscle
  // memory carries between frontends.
  if (HexGameActive && key === "F") {
    WS.send({type: "action", intent: "panic_flee", data: null});
    ev.preventDefault();
    return;
  }

  // Sub-hex flower mode: direction + action keys.
  if (FlowerInputActive) {
    const lkey = (key || "").toLowerCase();
    if (HEX_KEY_TO_DIR[lkey]) {
      const [dq, dr] = HEX_KEY_TO_DIR[lkey];
      WS.send({type: "action", intent: "flower_step", data: [dq, dr]});
      ev.preventDefault();
      return;
    }
    // x = enter feature (explore deeper into dungeon/city)
    if (lkey === "x") {
      WS.send({type: "action", intent: "hex_enter", data: null});
      ev.preventDefault();
      return;
    }
    if (lkey === "s") {
      WS.send({type: "action", intent: "flower_search", data: null});
      ev.preventDefault();
      return;
    }
    if (lkey === "f") {
      WS.send({type: "action", intent: "flower_forage", data: null});
      ev.preventDefault();
      return;
    }
    if (lkey === "r" || lkey === ".") {
      WS.send({type: "action", intent: "flower_rest", data: null});
      ev.preventDefault();
      return;
    }
    // L (leave flower -> hex overland) is handled by the
    // input.js KEY_MAP now; a second dispatch here would
    // double-fire the flower_exit action.
    return;
  }

  // Every other hex bind is overland-only; inside a dungeon let
  // the dungeon keybinds in input.js handle them.
  if (!HexInputActive) return;
  const lkey = (key || "").toLowerCase();
  if (HEX_KEY_TO_DIR[lkey]) {
    const [dq, dr] = HEX_KEY_TO_DIR[lkey];
    WS.send({type: "action", intent: "hex_step", data: [dq, dr]});
    ev.preventDefault();
    return;
  }
  if (lkey === ".") {
    WS.send({type: "action", intent: "hex_rest", data: null});
    ev.preventDefault();
    return;
  }
  // x = explore current hex (enter flower view)
  if (lkey === "x") {
    WS.send({type: "action", intent: "hex_explore", data: null});
    ev.preventDefault();
    return;
  }
}

document.addEventListener("keydown", hexKeyHandler);

function _showHexOverland() {
  const mapContainer = document.getElementById("map-container");
  if (mapContainer) mapContainer.classList.add("hidden");
  // Flower container must also be dismissed -- the flower->hex
  // transition (Shift-L from flower) reaches this helper and
  // without this line the flower stays stacked on top of hex,
  // so the player sees no change and thinks L did nothing.
  const flowerContainer = document.getElementById("flower-container");
  if (flowerContainer) flowerContainer.classList.add("hidden");
  const hexContainer = document.getElementById("hex-container");
  if (hexContainer) hexContainer.classList.remove("hidden");
  if (typeof GameMap !== "undefined") GameMap.setActiveView("hex");
  if (typeof Input !== "undefined") Input.setToolbarMode("hex");
}

/**
 * Show the shared #map-container element and mark it as
 * hosting the given tile-layer view: "site", "structure" or
 * "dungeon". The three views share DOM but remain distinct in
 * GameMap / Input (per-view zoom memory, per-view toolbar). See
 * design/views.md.
 */
function _showMapView(view) {
  const mapContainer = document.getElementById("map-container");
  if (mapContainer) mapContainer.classList.remove("hidden");
  const hexContainer = document.getElementById("hex-container");
  if (hexContainer) hexContainer.classList.add("hidden");
  // Also hide the flower container — entering a site / building
  // / dungeon from flower mode must dismiss the flower view.
  const flowerContainer = document.getElementById("flower-container");
  if (flowerContainer) flowerContainer.classList.add("hidden");
  if (typeof GameMap !== "undefined") GameMap.setActiveView(view);
  // Each tile-layer view has its own toolbar -- site has the
  // Leave (L) button, structure hides dig, dungeon gets the
  // full set. See design/views.md / input.js toolbar tables.
  if (typeof Input !== "undefined") Input.setToolbarMode(view);
}

// Wire the WS handler and toggle visibility of the hex vs dungeon
// containers when a ``state_hex`` arrives.
if (typeof WS !== "undefined") {
  WS.on("state_hex", (msg) => {
    HexGameActive = true;
    // Re-arm zoom + scroll when returning from flower or dungeon
    // view so the hex map auto-zooms and centers on the player.
    const flowerC = document.getElementById("flower-container");
    if (flowerC && !flowerC.classList.contains("hidden")) {
      HexMap._scrolledOnce = false;
    }
    _showHexOverland();
    setHexInputActive(true);
    HexMap.render(msg);
    // Clear the "Generating dungeon…" overlay on the very first
    // hex frame. Hex mode never emits the dungeon "floor" message
    // that the dungeon pipeline uses to drop the overlay.
    if (typeof NHC !== "undefined") {
      NHC.waitingForFloor = false;
      NHC.hideLoading();
    }
  });
  // When a tile-layer state frame arrives the player is inside
  // a site / structure / dungeon; hex-movement keys must NOT
  // fire (their bindings would collide with dungeon keys) and
  // the map-container element must be visible. The three views
  // share this transition so one helper handles all of them,
  // parameterised by the target view name.
  const _showMapAndLockHex = (view) => {
    setHexInputActive(false);
    /* eslint-disable no-undef */
    if (typeof FlowerInputActive !== "undefined") {
      FlowerInputActive = false;
    }
    /* eslint-enable no-undef */
    _showMapView(view);
    // The auto-fit + scale apply happen later, after the floor
    // SVG arrives and GameMap.setFloorSVG learns the map's
    // pixel dimensions (see _autoFitMapView in map.js). Site +
    // structure share a zoom slot via _ZOOM_GROUPS, so the
    // surface fit also pre-stamps the zoom for any building
    // the player walks into.
    // Re-arm the static draw + scroll for the next time the
    // overland view comes back (canvas may have been resized
    // or cleared by the dungeon renderer).
    HexMap._scrolledOnce = false;
    HexMap._staticDrawn = false;
    HexMap._punchedHexes.clear();
  };
  WS.on("state_site",      () => _showMapAndLockHex("site"));
  WS.on("state_structure", () => _showMapAndLockHex("structure"));
  WS.on("state_dungeon",   () => _showMapAndLockHex("dungeon"));

  // Click on the player glyph in hex map → enter exploration.
  const _hexContainer = document.getElementById("hex-container");
  if (_hexContainer) {
    _hexContainer.addEventListener("click", (ev) => {
      if (!HexInputActive || !HexMap._playerPx) return;
      const rect = _hexContainer.getBoundingClientRect();
      const scale = _hexZoomScale();
      const mx = (ev.clientX - rect.left) / scale;
      const my = (ev.clientY - rect.top) / scale;
      const dx = mx - HexMap._playerPx.x;
      const dy = my - HexMap._playerPx.y;
      if (dx * dx + dy * dy <= HEX_SIZE * HEX_SIZE) {
        WS.send({type: "action", intent: "hex_explore", data: null});
      }
    });
  }
}


// ── Hover tooltip for hex features ──────────────────────────────
// Shows a localized tooltip (biome + feature) when the cursor is
// over a revealed hex on the overland canvas. Replaces the old
// permanent feature labels that cluttered the map.

(function _initHexTooltip() {
  const container = document.getElementById("hex-container");
  if (!container) return;
  let tip = document.getElementById("hex-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.id = "hex-tooltip";
    tip.style.cssText =
      "position:absolute; pointer-events:none; display:none; " +
      "background:rgba(8,10,14,0.85); color:#f5dea2; " +
      "font:bold 11px system-ui,sans-serif; padding:3px 8px; " +
      "border-radius:4px; white-space:nowrap; z-index:200;";
    container.appendChild(tip);
  }

  container.addEventListener("mousemove", (ev) => {
    if (!HexMap._lastState) { tip.style.display = "none"; return; }
    const rect = container.getBoundingClientRect();
    const {x: mx, y: my} = _screenToCanvas(
      ev.clientX - rect.left, ev.clientY - rect.top);
    // Pixel → axial: inverse of axialToPixel, accounting for
    // the pixel origin offset + margin.
    const ox = mx - HEX_MARGIN - HEX_SIZE + _pixelOriginX;
    const oy = my - HEX_MARGIN - HEX_SIZE + _pixelOriginY;
    const q = Math.round(ox / (HEX_SIZE * 1.5));
    const r = Math.round(
      (oy - HEX_SIZE * Math.sqrt(3) / 2 * q)
        / (HEX_SIZE * Math.sqrt(3))
    );
    const cell = HexMap._lastState.cells.find(
      c => c.q === q && c.r === r,
    );
    if (!cell) { tip.style.display = "none"; return; }

    const L = NHC.labels || {};
    const biomeKey = `hex_biome_${cell.biome}`;
    const biome = L[biomeKey] || cell.biome;
    let text = biome;
    if (cell.feature && cell.feature !== "none") {
      const featKey = `hex_feature_${cell.feature}`;
      const feat = L[featKey] || cell.feature;
      text = `${feat} — ${biome}`;
    }
    tip.textContent = text;
    tip.style.display = "block";
    tip.style.left = `${mx + 14}px`;
    tip.style.top = `${my - 10}px`;
  });

  container.addEventListener("mouseleave", () => {
    tip.style.display = "none";
  });
})();
