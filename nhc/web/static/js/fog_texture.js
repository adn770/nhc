/**
 * The smoke in the fog of a floor: blots and curls of thin ink, on a
 * tile that joins with itself. It is the same on every floor, so it
 * tells nothing of what the fog hides.
 */
const FogTexture = {
  SIZE: 768,
  _tile: null,

  /** Numbers in 0..1, always the same ones. */
  _dice(seed) {
    let a = seed;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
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

  /** The outline of a blot, wider than high and never round. */
  _blot(r, between) {
    const waves = [2, 3, 5, 7].map(
      n => [n, between(0.04, 0.32 / Math.sqrt(n)), between(0, 6.28)]);
    const blot = new Path2D();
    for (let i = 0; i < 64; i++) {
      const a = i / 64 * Math.PI * 2;
      const far = waves.reduce(
        (sum, [n, high, at]) => sum + high * Math.sin(n * a + at), 1) * r;
      blot.lineTo(Math.cos(a) * far, Math.sin(a) * far * 0.62);
    }
    blot.closePath();
    return blot;
  },

  /** A wisp that trails off from a curl. */
  _wisp(ctx, r, turns, tail) {
    ctx.beginPath();
    const steps = 26;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const a = t * turns * Math.PI * 2;
      const x = Math.cos(a) * r * t;
      const y = Math.sin(a) * r * t * 0.7;
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    const end = turns * Math.PI * 2;
    const [x, y] = [Math.cos(end) * r, Math.sin(end) * r * 0.7];
    ctx.bezierCurveTo(
      x - Math.sin(end) * r * 0.8, y + Math.cos(end) * r * 0.6,
      x + tail * 0.5, y - r * 0.5, x + tail, y + r * 0.2);
    ctx.stroke();
  },

  tile() {
    if (this._tile) return this._tile;
    const s = this.SIZE;
    const tile = document.createElement("canvas");
    tile.width = tile.height = s;
    const ctx = tile.getContext("2d");
    const roll = this._dice(7);
    const between = (a, b) => a + (b - a) * roll();
    // One to a cell, off its middle: even, but in no rows.
    const spots = (cells, draw) => {
      const mesh = s / cells;
      for (let i = 0; i < cells * cells; i++) {
        draw((i % cells + roll()) * mesh,
             (Math.floor(i / cells) + roll()) * mesh);
      }
    };
    for (const [cells, small, large] of [[5, 70, 130], [9, 24, 60]]) {
      spots(cells, (x, y) => {
        const blot = this._blot(between(small, large), between);
        const tone = roll() < 0.65 ? "116, 124, 146" : "146, 126, 104";
        this._around(ctx, x, y, large * 1.4, () => {
          ctx.fillStyle = `rgba(${tone}, 0.085)`;
          ctx.fill(blot);
          // Thin ink dries darker at its edge: here, on black, paler.
          ctx.strokeStyle = `rgba(${tone}, 0.10)`;
          ctx.lineWidth = 1.5;
          ctx.stroke(blot);
        });
      });
    }
    ctx.lineCap = "round";
    spots(6, (x, y) => {
      if (roll() < 0.3) return;
      const r = between(7, 20);
      const [turns, tail] = [between(0.9, 1.7), between(30, 90)];
      const [alpha, lean] = [between(0.10, 0.22), between(-0.3, 0.3)];
      const flip = roll() < 0.5 ? -1 : 1;
      this._around(ctx, x, y, r * 2 + tail, () => {
        ctx.rotate(lean);
        ctx.scale(flip, 1);
        ctx.lineWidth = 1.3;
        ctx.strokeStyle = `rgba(186, 180, 172, ${alpha})`;
        this._wisp(ctx, r, turns, tail);
      });
    });
    this._tile = tile;
    return tile;
  },

  /** Lay the smoke on a canvas, before anything is cut out of it. */
  lay(ctx, width, height) {
    ctx.save();
    ctx.fillStyle = ctx.createPattern(this.tile(), "repeat");
    ctx.fillRect(0, 0, width, height);
    ctx.restore();
  },
};
