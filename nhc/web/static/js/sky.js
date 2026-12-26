/**
 * The sky over a place out of doors: rain, snow, fog, dust and the dark
 * of the night, on a layer between the map and whoever walks on it.
 *
 * Each weather is one tile, drawn once, on a sheet larger than the map
 * by a tile; only the sheet moves, so the browser does not paint again.
 */
const Sky = {
  SIZE: 512,
  _tiles: {},

  /** Strokes that lean, all the same way: rain. */
  _strokes(ctx, roll, count, long, lean, tone) {
    ctx.lineCap = "round";
    for (let i = 0; i < count; i++) {
      const [x, y] = [roll() * this.SIZE, roll() * this.SIZE];
      const far = long * (0.6 + roll() * 0.8);
      ctx.strokeStyle = `rgba(${tone}, ${0.35 + roll() * 0.35})`;
      ctx.lineWidth = 1 + roll();
      this._around(ctx, x, y, far, () => {
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(far * lean, far);
        ctx.stroke();
      });
    }
  },

  /** Specks with an edge of ink: snow, or ash. */
  _flakes(ctx, roll, count, small, large, fill, edge) {
    for (let i = 0; i < count; i++) {
      const [x, y] = [roll() * this.SIZE, roll() * this.SIZE];
      const r = small + (large - small) * roll() * roll();
      this._around(ctx, x, y, r + 2, () => {
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.strokeStyle = edge;
        ctx.lineWidth = 0.8;
        ctx.stroke();
      });
    }
  },

  /** Banks one over another: fog, or a wall of dust. */
  _banks(ctx, roll, count, tone, thick) {
    const between = (a, b) => a + (b - a) * roll();
    ctx.fillStyle = `rgba(${tone}, ${thick})`;
    ctx.fillRect(0, 0, this.SIZE, this.SIZE);
    for (let i = 0; i < count; i++) {
      const [x, y] = [roll() * this.SIZE, roll() * this.SIZE];
      const large = between(50, 130);
      const bank = FogTexture._blot(large, between);
      this._around(ctx, x, y, large * 1.5, () => {
        ctx.fillStyle = `rgba(${tone}, 0.16)`;
        ctx.fill(bank);
        ctx.strokeStyle = `rgba(${tone}, 0.30)`;
        ctx.lineWidth = 1.2;
        ctx.stroke(bank);
      });
    }
  },

  /** Long waving lines of what the wind carries. */
  _gusts(ctx, roll, count, tone) {
    ctx.lineCap = "round";
    for (let i = 0; i < count; i++) {
      const [x, y] = [roll() * this.SIZE, roll() * this.SIZE];
      const far = 60 + roll() * 120;
      const high = 4 + roll() * 9;
      ctx.strokeStyle = `rgba(${tone}, ${0.25 + roll() * 0.3})`;
      ctx.lineWidth = 1 + roll();
      this._around(ctx, x, y, far, () => {
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.bezierCurveTo(far / 3, -high, far * 2 / 3, high, far, 0);
        ctx.stroke();
      });
    }
  },

  /** Draw at each place where the tile meets itself. */
  _around(ctx, x, y, reach, draw) {
    const s = this.SIZE;
    for (const dx of [-s, 0, s]) {
      for (const dy of [-s, 0, s]) {
        const [cx, cy] = [x + dx, y + dy];
        if (cx < -reach || cy < -reach || cx > s + reach || cy > s + reach) {
          continue;
        }
        ctx.save();
        ctx.translate(cx, cy);
        draw();
        ctx.restore();
      }
    }
  },

  _DRAW: {
    rain(sky, ctx, roll) {
      sky._strokes(ctx, roll, 130, 20, -0.06, "70, 96, 132");
    },
    storm(sky, ctx, roll) {
      ctx.fillStyle = "rgba(52, 62, 88, 0.22)";
      ctx.fillRect(0, 0, sky.SIZE, sky.SIZE);
      sky._strokes(ctx, roll, 260, 30, -0.92, "58, 80, 118");
    },
    fog(sky, ctx, roll) {
      sky._banks(ctx, roll, 16, "236, 236, 232", 0.22);
    },
    snow(sky, ctx, roll) {
      sky._flakes(ctx, roll, 110, 1.4, 4, "rgba(255, 255, 255, 0.95)",
                  "rgba(110, 130, 160, 0.55)");
    },
    blizzard(sky, ctx, roll) {
      sky._banks(ctx, roll, 10, "240, 244, 250", 0.24);
      sky._gusts(ctx, roll, 40, "140, 158, 186");
      sky._flakes(ctx, roll, 230, 1.4, 4.5, "rgba(255, 255, 255, 0.95)",
                  "rgba(110, 130, 160, 0.55)");
    },
    dust(sky, ctx, roll) {
      sky._banks(ctx, roll, 12, "216, 178, 120", 0.20);
      sky._gusts(ctx, roll, 60, "150, 108, 62");
    },
    fireflies(sky, ctx, roll) {
      for (let i = 0; i < 26; i++) {
        const [x, y] = [roll() * sky.SIZE, roll() * sky.SIZE];
        const far = 5 + roll() * 6;
        sky._around(ctx, x, y, far, () => {
          const shine = ctx.createRadialGradient(0, 0, 0, 0, 0, far);
          shine.addColorStop(0, "rgba(246, 255, 170, 1)");
          shine.addColorStop(0.3, "rgba(214, 240, 96, 0.6)");
          shine.addColorStop(1, "rgba(190, 224, 80, 0)");
          ctx.fillStyle = shine;
          ctx.fillRect(-far, -far, far * 2, far * 2);
        });
      }
    },
    ash(sky, ctx, roll) {
      sky._flakes(ctx, roll, 130, 1, 3.2, "rgba(96, 90, 90, 0.75)",
                  "rgba(50, 46, 48, 0.55)");
    },
  },

  /** The picture of a weather, drawn the first time it is wanted. */
  _picture(weather) {
    if (!this._tiles[weather]) {
      const tile = document.createElement("canvas");
      tile.width = tile.height = this.SIZE;
      this._DRAW[weather](this, tile.getContext("2d"), FogTexture._dice(11));
      this._tiles[weather] = tile;
    }
    return this._tiles[weather];
  },

  _tile(weather) {
    return `url(${this._picture(weather).toDataURL()})`;
  },

  /** The dark of the night, open round the hero and round each lamp.
   * It is drawn small and stretched, which softens the edges. */
  _night(canvas, map, dark, lights, wisp, x, y) {
    const [w, h] = [map.mapW, map.mapH].map(n => Math.ceil(n / 4));
    const now = JSON.stringify([w, h, dark, lights, wisp, dark && [x, y]]);
    if (now === canvas._now) return;
    canvas._now = now;
    canvas.width = w;
    canvas.height = h;
    canvas.style.width = `${map.mapW}px`;
    canvas.style.height = `${map.mapH}px`;
    const ctx = canvas.getContext("2d");
    ctx.scale(0.25, 0.25);
    const glow = (cx, cy, far, stops) => {
      const shade = ctx.createRadialGradient(cx, cy, 0, cx, cy, far);
      for (const [at, tone] of stops) shade.addColorStop(at, tone);
      ctx.fillStyle = shade;
      ctx.fillRect(cx - far, cy - far, far * 2, far * 2);
    };
    if (dark) {
      ctx.fillStyle = "rgba(24, 30, 70, 0.56)";
      ctx.fillRect(0, 0, map.mapW, map.mapH);
    }
    const cs = map.cellSize;
    const spots = lights.map(([lx, ly, reach]) => [
      map.padding + (lx + 0.5) * cs, map.padding + (ly + 0.5) * cs,
      (reach + 1) * cs]);
    ctx.globalCompositeOperation = "destination-out";
    const hero = x === undefined ? [] : [[x, y, cs * 8]];
    for (const [cx, cy, far] of [...hero, ...spots]) {
      glow(cx, cy, far, [[0, "rgba(0, 0, 0, 0.9)"],
                         [0.35, "rgba(0, 0, 0, 0.7)"],
                         [1, "rgba(0, 0, 0, 0)"]]);
    }
    ctx.globalCompositeOperation = "source-over";
    for (const [cx, cy, far] of spots) {
      glow(cx, cy, far, [[0, "rgba(255, 196, 92, 0.42)"],
                         [0.5, "rgba(255, 170, 80, 0.16)"],
                         [1, "rgba(255, 170, 80, 0)"]]);
    }
    if (wisp) {
      // Cold, and smaller than any lamp.
      const [cx, cy] = wisp.map(n => map.padding + (n + 0.5) * cs);
      glow(cx, cy, cs * 2.2, [[0, "rgba(170, 255, 226, 0.75)"],
                              [0.3, "rgba(110, 236, 206, 0.35)"],
                              [1, "rgba(90, 220, 200, 0)"]]);
      glow(cx, cy, cs * 0.4, [[0, "rgba(255, 255, 255, 1)"],
                              [1, "rgba(190, 255, 236, 0)"]]);
    }
  },

  /** What goes on a layer, from the bottom up. */
  PARTS: '<div class="sky-dark"></div><canvas class="sky-night"></canvas>'
    + '<div class="sky-falls"><div class="sky-sheet"></div></div>',

  /** Lay a sky over a map that is so large; the hero may not be there. */
  lay(layer, sky, map, x, y) {
    if (!layer.firstElementChild) layer.innerHTML = this.PARTS;
    const [dark, night, falls] = layer.children;
    if (sky && sky.lights) {
      // Underground the fog of the map is dark enough.
      this._night(night, map, sky.hour === "night", sky.lights, sky.wisp,
                  x, y);
    }
    const weather = sky && sky.fireflies ? "fireflies" : sky && sky.weather;
    const now = sky ? `${weather} ${sky.hour}` : "";
    if (now === layer._now) return;
    layer._now = now;
    layer.classList.toggle("hidden", !sky);
    if (!sky) return;
    dark.className = `sky-dark hour-${sky.hour}`;
    night.classList.toggle("hidden", !sky.lights);
    const sheet = falls.firstElementChild;
    const drawn = weather in this._DRAW;
    sheet.className = drawn ? `sky-sheet sky-${weather}` : "sky-sheet";
    sheet.style.backgroundImage = drawn ? this._tile(weather) : "none";
  },

  /** The sky of a map of hexes. ``at`` tells where one is, ``size`` is
   * from its middle to a corner, and w and h are the whole map's. */
  overHexes(layer, sky, at, size, w, h, hero) {
    if (!layer || !sky) return;
    // The night is drawn by squares: let some of them make up a hex.
    const cs = size * 0.4;
    const told = {...sky};
    if (sky.lights) {
      told.lights = sky.lights.map(([q, r, far]) => {
        const {x, y} = at(q, r);
        return [x / cs - 0.5, y / cs - 0.5, far * size / cs];
      });
    }
    const map = {mapW: w, mapH: h, cellSize: cs, padding: 0};
    this.lay(layer, told, map, hero.x, hero.y);
    this._clouds(layer, sky.clouds, at, size, w, h);
  },

  /** Each weather over the hexes that have it, with soft edges. */
  _clouds(layer, clouds, at, size, w, h) {
    let canvas = layer.querySelector(".sky-clouds");
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvas.className = "sky-clouds";
      layer.append(canvas);
    }
    const now = JSON.stringify([clouds, w, h]);
    if (now === canvas._now) return;
    canvas._now = now;
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    for (const [weather, hexes] of Object.entries(clouds)) {
      if (!(weather in this._DRAW)) continue;
      const patch = document.createElement("canvas");
      patch.width = w;
      patch.height = h;
      const own = patch.getContext("2d");
      for (const [q, r] of hexes) {
        const {x, y} = at(q, r);
        const far = size * 1.25;
        const soft = own.createRadialGradient(x, y, size * 0.7, x, y, far);
        soft.addColorStop(0, "rgba(0, 0, 0, 1)");
        soft.addColorStop(1, "rgba(0, 0, 0, 0)");
        own.fillStyle = soft;
        own.fillRect(x - far, y - far, far * 2, far * 2);
      }
      own.globalCompositeOperation = "source-in";
      // Smaller than over a place, since all is farther off.
      const fill = own.createPattern(this._picture(weather), "repeat");
      fill.setTransform(new DOMMatrix().scale(0.6));
      own.fillStyle = fill;
      own.fillRect(0, 0, w, h);
      ctx.drawImage(patch, 0, 0);
    }
  },

  /** Show what the server tells of the sky; nothing of it, indoors. */
  show(sky, x, y) {
    const layer = document.getElementById("sky-layer");
    if (layer) this.lay(layer, sky, GameMap, x, y);
  },
};
