// The on-screen face (installer/Face.cs) drawn on a canvas for the phone page.
// Same logical size, coordinates, colors and timings; keep the two in step when the face changes.
// Left out: the jungle scenes of "microphone cut" (a call hangs up instead) and the mouse-only
// reactions (hover, drag). A tap pats her.
"use strict";
(function () {
  const W = 160, H = 192;                                    // logical size of the canvas
  const STATES = ["dormindo", "acordando", "ouvindo", "pensando", "trabalhando", "falando", "erro", "pausada", "mudo"];
  const NAVY = [16, 22, 36], PANEL = [24, 32, 51], ORANGE = [242, 140, 40], CREAM = [240, 243, 250], WHITE = [255, 255, 255];
  const TINTS = [[104, 120, 176], [255, 200, 80], [110, 214, 140], [120, 180, 255], [242, 140, 40],
                 [255, 238, 214], [235, 105, 105], [150, 160, 182], [186, 150, 230]];
  const MIX = [0.18, 0.30, 0.26, 0.26, 0.26, 0.10, 0.26, 0.08, 0.12];
  const LIFE = [0.25, 1, 0.7, 0.85, 1, 0.9, 0.6, 0.12, 0.3];
  const TRAILS = [
    [[8, 40], [30, 40], [44, 54], [44, 72]], [[152, 34], [130, 34], [116, 48], [116, 62]],
    [[8, 108], [26, 108], [38, 120], [38, 136]], [[152, 98], [136, 98], [124, 110], [124, 128]],
    [[152, 146], [134, 146], [122, 158], [122, 172]], [[8, 158], [24, 158], [36, 170], [36, 184]]];
  const FONT = '"Segoe UI", system-ui, sans-serif';

  const rgba = (c, a = 255) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${Math.max(0, Math.min(255, a)) / 255})`;
  const ease = (dt, speed) => 1 - Math.exp(-dt * speed);

  function create(canvas, eyeStyle) {
    const g = canvas.getContext("2d");
    const layer = document.createElement("canvas"), c = layer.getContext("2d");
    let state = 0, activity = "", shown = "", label = "";
    let t = 0, since = 0, icon = 0, wanted = false, holdUntil = 0, iconAlpha = 1;
    const tint = TINTS[0].slice(), weight = [1, 0, 0, 0, 0, 0, 0, 0, 0];
    let life = 0.25, voice = 0, open = 0, lookX = 0, lookY = 0, aimX = 0, aimY = 0;
    let nextBlink = 2.5, nextLook = 1.5, blinkSince = -1, patSince = -10;
    let aiming = false, pointX = 0, pointY = 0;

    const asleep = () => state === 0 || state === 7;
    const tone = a => rgba(tint, a);

    // ---- drawing primitives (the GDI+ calls of Face.cs) ----
    function path(ctx, pts, close) {
      ctx.beginPath();
      pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
      if (close) ctx.closePath();
    }
    function polygon(color, pts) { path(c, pts, true); c.fillStyle = color; c.fill(); }
    function stroke(color, width, cap = "round", join = "round") {
      c.strokeStyle = color; c.lineWidth = width; c.lineCap = cap; c.lineJoin = join; c.stroke();
    }
    function lines(color, width, pts, close, cap, join) { path(c, pts, close); stroke(color, width, cap, join); }
    function line(color, width, x1, y1, x2, y2, cap) { lines(color, width, [[x1, y1], [x2, y2]], false, cap); }
    function ellipsePath(x, y, w, h) {                       // GDI+ rectangle: left, top, width, height
      c.beginPath();
      c.ellipse(x + w / 2, y + h / 2, Math.max(0, w / 2), Math.max(0, h / 2), 0, 0, Math.PI * 2);
    }
    function oval(color, x, y, w, h) { ellipsePath(x, y, w, h); c.fillStyle = color; c.fill(); }
    function ring(color, width, x, y, w, h) { ellipsePath(x, y, w, h); stroke(color, width); }
    const disc = (color, x, y, r) => oval(color, x - r, y - r, r * 2, r * 2);
    function arc(color, width, x, y, w, h, start, sweep) {   // GDI+ angles are those of the ray, not of the ellipse
      const rx = w / 2, ry = h / 2;
      const param = d => { const a = d * Math.PI / 180; return Math.atan2(Math.sin(a) / ry, Math.cos(a) / rx); };
      let from = param(start), to = param(start + sweep);
      if (to <= from) to += Math.PI * 2;
      c.beginPath(); c.ellipse(x + rx, y + ry, rx, ry, 0, from, to); stroke(color, width);
    }
    function roundPath(ctx, x, y, w, h, r) {
      r = Math.max(0, Math.min(r, w / 2, h / 2));
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }
    function block(color, x, y, w, h, r) { roundPath(c, x, y, w, h, r); c.fillStyle = color; c.fill(); }
    function text(s, points, weightName, color, x, y) {      // x, y = top left, as DrawString
      const px = points * 4 / 3;
      c.font = `${weightName} ${px}px ${FONT}`; c.textAlign = "left"; c.textBaseline = "top";
      c.fillStyle = color; c.fillText(s, x + px / 6, y + px * 0.08);
    }
    const mirrored = (cx, cy, side, v) => {
      const pts = [];
      for (let i = 0; i < v.length; i += 2) pts.push([cx + side * v[i], cy + v[i + 1]]);
      return pts;
    };

    // ---- animation ----
    function advance(dt) {
      t += dt; since += dt;
      const k = ease(dt, 7);
      for (let i = 0; i < 3; i++) tint[i] += (TINTS[state][i] - tint[i]) * k;
      for (let i = 0; i < weight.length; i++) weight[i] += ((i === state ? 1 : 0) - weight[i]) * k;
      life += (LIFE[state] - life) * k;
      const want = activity !== "" && (state === 3 || state === 4 || state === 5);
      if (want && !wanted) holdUntil = t + 1.6;              // quick tools still get seen
      wanted = want;
      const iconTarget = want || t < holdUntil ? 1 : 0;
      icon += (iconTarget - icon) * ease(dt, iconTarget > icon ? 11 : 5);
      const eyes = asleep() ? 0 : (state === 4 ? 0.6 : 1);
      open += (eyes - open) * ease(dt, eyes > open ? 14 : 7);
      const talk = state === 5 ? Math.abs(Math.sin(t * 11) * Math.sin(t * 4.7 + 1)) : 0;
      voice += (talk - voice) * ease(dt, 20);
      if (aiming && (state === 1 || state === 2 || state === 5)) { aimX = pointX; aimY = pointY; }
      else if (state === 3) { aimX = 0.9; aimY = -0.9; }
      else if (state === 4) { aimX = 0; aimY = 0.9; }
      else if (asleep() || state === 6) { aimX = 0; aimY = 0; }
      else if (t > nextLook) {
        aimX = (Math.random() * 2 - 1) * 0.8; aimY = (Math.random() * 2 - 1) * 0.4;
        nextLook = t + 1.2 + Math.random() * 2.5;
      }
      lookX += (aimX - lookX) * ease(dt, 10); lookY += (aimY - lookY) * ease(dt, 10);
      if (!asleep() && blinkSince < 0 && t > nextBlink) blinkSince = t;
      if (blinkSince >= 0 && t - blinkSince > 0.18) { blinkSince = -1; nextBlink = t + 2 + Math.random() * 3.5; }
    }

    function alongTrail(pts, p) {
      const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
      let total = 0;
      for (let i = 1; i < pts.length; i++) total += dist(pts[i - 1], pts[i]);
      let target = p * total;
      for (let i = 1; i < pts.length; i++) {
        const d = dist(pts[i - 1], pts[i]);
        if (target <= d) {
          const q = d === 0 ? 0 : target / d;
          return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * q, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * q];
        }
        target -= d;
      }
      return pts[pts.length - 1];
    }

    // Navy sky tinted by the state, circuit traces with pulses, and the weather of the state.
    function scenery() {
      let mix = 0;
      for (let i = 0; i < weight.length; i++) mix += weight[i] * MIX[i];
      const sky = c.createLinearGradient(0, 8, 0, 184);
      sky.addColorStop(0, rgba(NAVY));
      sky.addColorStop(1, rgba([0, 1, 2].map(i => PANEL[i] + (tint[i] - PANEL[i]) * mix)));
      c.fillStyle = sky; c.fillRect(0, 0, W, H);
      const cx = 80, cy = 84;
      const polar = (r, a) => [cx + Math.cos(a) * r, cy + Math.sin(a) * r];

      if (weight[1] > 0.01)                                   // dawn rays
        for (let i = 0; i < 16; i++) {
          const a = t * 0.3 + i * Math.PI * 2 / 16;
          polygon(rgba(TINTS[1], 58 * weight[1]), [polar(40, a - 0.07), polar(120, a - 0.025), polar(120, a + 0.025), polar(40, a + 0.07)]);
        }
      if (weight[2] > 0.01)                                   // listening ripples
        for (let k = 0; k < 3; k++) {
          const q = (t * 0.55 + k / 3) % 1, r = 48 + q * 66;
          ring(rgba(TINTS[2], (1 - q) * 130 * weight[2]), 2.4, cx - r, cy - r, r * 2, r * 2);
        }
      if (weight[5] > 0.01)                                   // talking wave
        for (let j = 0; j < 2; j++) {
          const amp = (3 + 9 * voice) * (1 - 0.4 * j), base = 122 + j * 7, pts = [];
          for (let i = 0; i < 36; i++) {
            const x = 8 + i * 4.2;
            pts.push([x, base + Math.sin(x * 0.07 + t * (3 + 2 * j) + j * 2) * amp]);
          }
          polygon(rgba(TINTS[5], (24 - j * 8) * weight[5]), pts.concat([[152, 184], [8, 184]]));
          lines(rgba(TINTS[5], (150 - j * 60) * weight[5]), 1.6, pts);
        }
      if (weight[4] > 0.01)                                   // embers
        for (let i = 0; i < 9; i++) {
          const q = (t * 0.4 + i * 0.111) % 1;
          const x = 18 + (i * 41) % 124 + Math.sin(t * 2 + i) * 4;
          oval(rgba(TINTS[4], Math.sin(q * Math.PI) * 230 * weight[4]), x, 150 - q * 130, 2.6, 2.6);
        }
      if (weight[3] > 0.01)                                   // sparks
        for (let i = 0; i < 10; i++) {
          const v = Math.sin(t * 2.6 + i * 1.9) * 0.5 + 0.5;
          oval(rgba(TINTS[3], 220 * v * weight[3]), 18 + (i * 37) % 124, 18 + (i * 53) % 110, 2.2, 2.2);
        }

      const pace = 0.12 + 0.9 * life + voice * 0.8, glow = 0.35 + 0.65 * life;
      TRAILS.forEach((trail, i) => {
        lines(tone(110 * glow), 1.5, trail);
        const end = trail[trail.length - 1];
        ring(tone(150 * glow), 1.5, end[0] - 3.2, end[1] - 3.2, 6.4, 6.4);
        if (state === 6 && Math.floor(t * 9 + i) % 3 === 0) return;        // flicker on error
        const p = alongTrail(trail, (t * pace + i * 0.37) % 1);
        disc(tone(46 * glow), p[0], p[1], 5);
        disc(tone(255 * glow), p[0], p[1], 2);
      });

      if (weight[6] > 0.01) {                                 // scanlines and glitch bars
        for (let y = 9; y < 184; y += 4) line(rgba([0, 0, 0], 40 * weight[6]), 1, 8, y, 152, y, "butt");
        const seed = Math.floor(t * 7);
        let x = seed * 9301 + 49297;
        const random = n => { x = (x * 9301 + 49297) % 233280; return Math.floor(x / 233280 * n); };
        if (seed % 3 !== 0)
          for (let i = 0; i < 3; i++) {
            c.fillStyle = rgba(TINTS[6], (30 + random(40)) * weight[6]);
            c.fillRect(8, 14 + random(150), 144, 2 + random(7));
          }
      }
    }

    // Waking up: how far the coffee cup is lifted to the mouth (0 resting, 1 sipping).
    function sip() {
      if (state !== 1 || since < 0.5) return 0;
      const k = (since - 0.5) % 3.2, smooth = v => v * v * (3 - 2 * v);
      if (k < 0.45) return smooth(k / 0.45);
      if (k < 1.4) return 1;
      if (k < 1.85) return 1 - smooth((k - 1.4) / 0.45);
      return 0;
    }

    function heart(x, y, s, color) {
      oval(color, x - s, y - s * 0.9, s, s);
      oval(color, x, y - s * 0.9, s, s);
      polygon(color, [[x - s * 0.96, y - s * 0.25], [x + s * 0.96, y - s * 0.25], [x, y + s * 1.05]]);
    }

    // The six eye styles of face.ini (olho=1..6). x, y = center, h = how open.
    function eye(x, y, h, ink) {
      const white = a => rgba(WHITE, a);
      switch (eyeStyle) {
        case 2:
          oval(ink, x - 9, y - h / 2, 18, h);
          oval(rgba([255, 196, 72]), x - 6.6, y - h * 0.33, 13.2, h * 0.66);
          oval(rgba(NAVY), x - 3.6, y - h * 0.2, 7.2, h * 0.4);
          if (h > 12) oval(white(240), x + 1, y - h * 0.3, 4.2, 4.2);
          break;
        case 3:
          oval(ink, x - 5.2, y - Math.min(h, 13) / 2, 10.4, Math.min(h, 13));
          if (h > 9) oval(white(230), x - 0.5, y - 4, 3, 3);
          break;
        case 4:
          oval(rgba(CREAM), x - 10, y - h / 2, 20, h);
          ring(rgba([70, 34, 16], 150), 1.6, x - 10, y - h / 2, 20, h);
          oval(rgba([120, 62, 30]), x - 6, y - Math.min(h, 17) / 2, 12, Math.min(h, 17));
          oval(rgba(NAVY), x - 3.2, y - Math.min(h, 8.5) / 2, 6.4, Math.min(h, 8.5));
          if (h > 12) oval(white(240), x + 0.5, y - h * 0.22, 3.2, 3.2);
          break;
        case 5:
          oval(ink, x - 10, y - h / 2 - 1, 20, h + 3);
          oval(rgba([70, 94, 150]), x - 7.5, y + h * 0.05, 15, h * 0.42);
          if (h > 12) { oval(white(250), x - 6.4, y - h * 0.42, 8.6, 8.6); oval(white(220), x + 3.4, y + h * 0.12, 3.6, 3.6); }
          break;
        case 6:
          block(tone(50), x - 11, y - h / 2 - 3, 22, h + 6, 10);
          block(tone(255), x - 7, y - Math.max(h, 6) / 2, 14, Math.max(h, 6), 6.5);
          oval(white(120), x - 3.5, y - h * 0.38, 5, 4);
          break;
        default:
          oval(ink, x - 8.5, y - h / 2, 17, h);
          if (h > 12) { oval(white(245), x + 0.5, y - h * 0.38, 6, 6); oval(white(245), x - 5.5, y + h * 0.12, 2.8, 2.8); }
      }
    }

    function mouth(cx, cy, ink) {
      const patted = t - patSince < 1.8;
      if (patted && asleep()) return oval(ink, cx - 5, cy + 22, 10, 13);
      if (patted && state !== 5 && state !== 6) {
        line(ink, 2.8, cx, cy + 18, cx, cy + 22);
        return arc(ink, 2.8, cx - 14, cy + 17, 28, 18, 10, 160);
      }
      switch (state) {
        case 1: {
          const s = 1 + 0.25 * Math.exp(-since * 4);
          oval(ink, cx - 5 * s, cy + 22, 10 * s, 12 * s);
          break;
        }
        case 3: {
          const pts = [];
          for (let i = 0; i < 13; i++) pts.push([cx - 11 + i * 1.84, cy + 29 + Math.sin(i * 0.9 + t * 4) * 2]);
          lines(ink, 2.8, pts);
          break;
        }
        case 4: line(ink, 2.8, cx - 9, cy + 28, cx + 9, cy + 28); break;
        case 5: {
          const wide = 3 + 16 * voice;
          oval(ink, cx - 11, cy + 21, 22, wide);
          if (wide > 11) oval(rgba([242, 112, 120], 240), cx - 6, cy + 21 + wide * 0.5, 12, wide * 0.42);
          break;
        }
        case 6: arc(ink, 2.8, cx - 12, cy + 25, 24, 14, 200, 140); break;
        default:                                              // the cat smile
          line(ink, 2.8, cx, cy + 18, cx, cy + 23);
          arc(ink, 2.8, cx - 13, cy + 18, 13, 11, 0, 140);
          arc(ink, 2.8, cx, cy + 18, 13, 11, 40, 140);
      }
    }

    // The leopard, floating, with a glow behind it and a shadow on the ground.
    function jaguar() {
      const cq = t - patSince, patted = cq < 1.8, sleeping = asleep();
      const float = Math.sin(t * (sleeping ? 0.9 : 1.5)) * (sleeping ? 1.6 : 2.6);
      let jump = 0;
      if (state === 1) jump = Math.abs(Math.sin(since * 9)) * 12 * Math.exp(-since * 2.2);
      if (patted && !sleeping) jump += Math.abs(Math.sin(cq * 10)) * 7 * Math.exp(-cq * 1.6);
      let shake = state === 6 ? Math.sin(t * 40) * 2 : 0;
      if (patted && sleeping) shake += Math.sin(cq * 55) * 2.2 * Math.exp(-cq * 3);
      const breathe = Math.sin(t * (sleeping ? 1.8 : 3.2)) * (sleeping ? 0.035 : 0.018);
      const cx = 80 + shake, cy = 86 + float - jump, ink = rgba(PANEL);

      const light = c.createRadialGradient(cx, cy, 0, cx, cy, 78);
      light.addColorStop(0, tone(96)); light.addColorStop(1, tone(0));
      oval(light, cx - 78, cy - 78, 156, 156);
      const ground = 1 - (float + 4) / 14;
      oval(rgba([0, 0, 0], 80), 80 - 28 * ground, 138, 56 * ground, 7);

      c.save();
      const scale = 0.8 * (1 + breathe);
      const turn = patted && !sleeping ? Math.sin(cq * 9) * 5 * Math.exp(-cq * 2) : 0;
      c.translate(cx, cy); c.rotate(turn * Math.PI / 180); c.scale(scale, scale); c.translate(-cx, -cy);

      const names = "T TL TR L1 R1 L2 R2 L3 R3 L4 R4 B C EL ER M ML MR MB".split(" ");
      const xy = [0, -56, -24, -52, 24, -52, -50, -34, 50, -34, -60, -4, 60, -4, -52, 22, 52, 22,
                  -30, 44, 30, 44, 0, 54, 0, -28, -26, -6, 26, -6, 0, 4, -20, 22, 20, 22, 0, 42];
      const point = {};
      names.forEach((n, i) => point[n] = [cx + xy[2 * i], cy + xy[2 * i + 1]]);
      for (let side = -1; side <= 1; side += 2) {             // ears
        polygon(side < 0 ? rgba([250, 160, 56]) : rgba([214, 106, 26]), mirrored(cx, cy, side, [52, -30, 50, -64, 20, -50]));
        polygon(rgba([44, 58, 94]), mirrored(cx, cy, side, [45, -40, 45, -56, 28, -49]));
      }
      const facets = [
        "T TL C", [255, 180, 82], "T TR C", [240, 144, 42], "TL L1 C", [248, 160, 56], "TR R1 C", [222, 114, 28],
        "L1 EL C", [238, 140, 40], "R1 ER C", [208, 102, 24], "C EL M", [252, 170, 66], "C ER M", [230, 128, 36],
        "L1 L2 EL", [228, 126, 34], "R1 R2 ER", [198, 94, 22], "L2 L3 EL", [240, 148, 48], "R2 R3 ER", [212, 106, 26],
        "L3 ML EL", [216, 112, 30], "R3 MR ER", [190, 90, 22], "L3 L4 ML", [202, 100, 26], "R3 R4 MR", [178, 82, 20],
        "EL M ML", [250, 238, 218], "ER M MR", [226, 212, 192], "M ML MR", [244, 232, 212], "ML MR MB", [236, 222, 200],
        "L4 ML MB", [230, 214, 192], "L4 B MB", [214, 198, 178], "R4 MR MB", [208, 192, 170], "R4 B MB", [196, 180, 160]];
      for (let i = 0; i < facets.length; i += 2) {
        const corners = facets[i].split(" ").map(n => point[n]);
        polygon(rgba(facets[i + 1]), corners);
        lines(rgba(NAVY, 55), 0.9, corners, true);
      }
      lines(rgba([255, 214, 150], 150), 1.6, "T TR R1 R2 R3 R4 B L4 L3 L2 L1 TL".split(" ").map(n => point[n]), true);
      [[-16, -40], [0, -46], [16, -40], [-48, 4], [-42, 20], [48, 4], [42, 20]].forEach(m =>     // rosettes
        lines(rgba([60, 28, 12], 215), 2, mirrored(cx + m[0], cy + m[1], 1, [0, -4.6, 4.2, 0, 0, 4.6, -4.2, 0]), true, "butt", "miter"));
      for (let side = -1; side <= 1; side += 2) {             // forehead circuits
        lines(tone(190), 1.3, mirrored(cx, cy, side, [7, -55, 7, -48, 12, -43]), false, "butt");
        disc(tone(230), cx + side * 12, cy - 43, 1.8);
      }

      const blink = blinkSince >= 0 ? 1 - Math.sin((t - blinkSince) / 0.18 * Math.PI) : 1;
      const opened = open * blink;
      for (let side = -1; side <= 1; side += 2) {
        const ex = cx + side * 23, ey = cy - 10;
        const height = 23 * opened + (state === 1 ? 4 * Math.exp(-since * 3) : 0);
        const happy = (patted && !sleeping && state !== 6) || sip() > 0.6;
        const peek = patted && sleeping && side < 0 && cq < 1.3;
        if (state === 6) { line(ink, 4.4, ex - 7, ey - 7, ex + 7, ey + 7); line(ink, 4.4, ex - 7, ey + 7, ex + 7, ey - 7); }
        else if (happy) arc(ink, 4.4, ex - 9, ey - 3, 18, 13, 200, 140);
        else if (peek) eye(ex, ey, 11, ink);
        else if (opened < 0.18) arc(ink, 4.4, ex - 10, ey - 6, 20, 12, 15, 150);
        else eye(ex + lookX * 4, ey + lookY * 3, height, ink);
        let brow = ey - Math.max(height, 8) / 2 - 7 - (state === 1 ? 4 : 0);
        const inner = state === 4 ? 3 : (state === 6 ? -3 : 0), outer = state === 4 ? -1.5 : (state === 6 ? 1.5 : -1);
        if (state === 3 && side > 0) brow -= 3;
        if (!sleeping || peek) line(rgba([70, 34, 16], 150), 3, ex - side * 9, brow + inner, ex + side * 8, brow + outer);
      }

      const nose = [[cx - 8, cy + 9], [cx + 8, cy + 9], [cx, cy + 18]];
      polygon(ink, nose);
      lines(ink, 3, nose, true);
      mouth(cx, cy, ink);
      c.restore();
    }

    // Small signs around the face: z z z, coffee, jumping dots, spinner, sound bars.
    function extras() {
      const cx = 80, cy = 86, cq = t - patSince;
      if (cq < 1.8 && !asleep())
        for (let i = 0; i < 4; i++) {
          const p = (cq - i * 0.12) / 1.3;
          if (p < 0 || p > 1) continue;
          heart(cx + (i - 1.5) * 15 + Math.sin(p * 6 + i) * 4, cy - 36 - p * 34, 4.2 + (i % 2) * 1.4,
                rgba([255, 126, 130], 255 * (1 - p * p)));
        }
      if (cq < 1.5 && asleep()) text("?", 15, "bold", rgba(CREAM, 255 * (1 - cq / 1.5)), cx + 18, cy - 62 - cq * 6);
      switch (state) {
        case 7: case 8:                                       // microphone crossed out
          block(rgba(CREAM, 225), cx - 4.5, 12, 9, 15, 4.5);
          arc(rgba(CREAM, 225), 2.4, cx - 8, 15, 16, 15, 10, 160);
          line(rgba(CREAM, 225), 2.4, cx, 30, cx, 34);
          line(rgba(ORANGE, 245), 3.2, cx - 11, 11, cx + 11, 36);
          break;
        case 0:
          for (let i = 0; i < 3; i++) {
            const p = (t * 0.35 + i / 3) % 1;
            text(i === 0 ? "z" : "Z", 11, "bold", rgba(CREAM, Math.sin(p * Math.PI) * 240), cx + 30 + p * 24, cy - 30 - p * 36);
          }
          break;
        case 1: {                                             // sips from a cup of coffee
          const gulp = sip(), x = 118 + (93 - 118) * gulp, y = 132 + (113 - 132) * gulp;
          c.save();
          c.translate(x, y); c.rotate(-30 * gulp * Math.PI / 180);
          arc(rgba([214, 220, 234]), 3.2, 7, -6, 10, 11, -90, 180);
          const body = [[-12, -11], [12, -11], [9, 11], [-9, 11]];
          polygon(rgba(CREAM), [[-12, -11], [0, -11], [0, 11], [-9, 11]]);
          polygon(rgba([190, 198, 218]), [[0, -11], [12, -11], [9, 11], [0, 11]]);
          polygon(rgba(ORANGE), [[-11.3, -3], [11.3, -3], [10.7, 2], [-10.7, 2]]);
          polygon(rgba([0, 0, 0], 70), [[0, -3], [11.3, -3], [10.7, 2], [0, 2]]);
          oval(rgba([96, 56, 30]), -12, -13.5, 24, 5);
          lines(rgba(NAVY, 150), 1.1, body, true);
          ring(rgba(NAVY, 150), 1.1, -12, -13.5, 24, 5);
          c.restore();
          if (gulp < 0.5)                                     // steam
            for (let i = 0; i < 3; i++) {
              const p = (t * 0.55 + i / 3) % 1, wisp = [];
              for (let k = 0; k < 7; k++)
                wisp.push([x - 6 + i * 6 + Math.sin(k * 0.9 + t * 3 + i) * 1.8, y - 16 - p * 14 - k * 1.6]);
              lines(rgba(CREAM, Math.sin(p * Math.PI) * 190 * (1 - gulp * 2)), 1.6, wisp);
            }
          break;
        }
        case 3:
          for (let i = 0; i < 3; i++)
            oval(rgba(CREAM, 235), cx - 19 + i * 14, 17 - Math.abs(Math.sin(t * 5 - i * 0.8)) * 5, 8, 8);
          break;
        case 4:
          if (activity === "") {
            const a = t * 330 % 360;
            arc(rgba(CREAM, 240), 3.6, cx - 9, 14, 18, 18, a, 110);
            arc(rgba(CREAM, 240), 3.6, cx - 9, 14, 18, 18, a + 180, 50);
          }
          break;
        case 5:
          for (let side = -1; side <= 1; side += 2)
            for (let i = 0; i < 3; i++) {
              const h = 6 + 12 * Math.abs(Math.sin(t * 9 + i * 1.7 + side));
              block(tone(235 - i * 60), side < 0 ? 24 - i * 8 : 131 + i * 8, cy - h / 2, 5, h, 2.5);
            }
          break;
      }
      if (icon > 0.02) activityIcon();
    }

    // ---- what she is doing: an animated icon above the face while she works ----
    const col = (color, a) => rgba(color, a * iconAlpha);

    function activityIcon() {
      const e = icon, s = e >= 1 ? 1 : 0.45 + 0.55 * e + 0.2 * Math.sin(e * Math.PI);
      iconAlpha = Math.min(1, e * 1.6);
      c.save();
      c.translate(80, 31); c.scale(s * 1.15, s * 1.15);
      block(col(NAVY, 240), -21, -17, 42, 34, 9);
      roundPath(c, -21, -17, 42, 34, 9); stroke(col(tint, 210), 1.4);
      polygon(col(NAVY, 240), [[-4, 16], [4, 16], [0, 21.5]]);
      const draw = {
        navegador: iconBrowser, web: iconWeb, whatsapp: iconWhatsapp, teams: iconTeams, facebook: iconMessenger,
        email: iconEmail, celular: iconPhone, steam: iconGame, jogo: iconGame, terminal: iconTerminal,
        arquivos: () => iconFile(false), busca: () => iconFile(true) };
      (draw[shown] || iconGear)();
      c.restore();
    }

    function iconBrowser() {
      block(col(CREAM, 245), -14, -11, 28, 22, 3.5);
      block(col(ORANGE, 255), -14, -11, 28, 6, 3);
      c.fillStyle = col(ORANGE, 255); c.fillRect(-14, -8, 28, 3);
      for (let i = 0; i < 3; i++) disc(col(CREAM, 235), -10.5 + i * 2.6, -8, 0.9);
      block(col(CREAM, 235), -2, -9.3, 13, 2.6, 1.3);
      block(col(NAVY, 50), -11, -2.6, 22, 1.8, 0.9);
      block(col(ORANGE, 255), -11, -2.6, 22 * ((t * 0.7) % 1), 1.8, 0.9);
      block(col(NAVY, 70), -11, 1, 9, 7, 1.5);
      block(col(NAVY, 55), 0, 1, 11, 2.2, 1.1);
      block(col(NAVY, 55), 0, 4.6, 8, 2.2, 1.1);
      const x = Math.sin(t * 1.7) * 7, y = 3 + Math.cos(t * 2.3) * 3, k = (t * 0.85) % 1;
      if (k > 0.05 && k < 0.4) ring(col(ORANGE, 230 * (1 - k / 0.4)), 1.2, x - k * 18, y - k * 18, k * 36, k * 36);
      const pointer = [[x, y], [x, y + 8], [x + 2, y + 6.2], [x + 3.6, y + 9.4], [x + 5, y + 8.6], [x + 3.4, y + 5.4], [x + 6, y + 5.2]];
      polygon(col(NAVY, 255), pointer);
      lines(col(CREAM, 255), 0.8, pointer, true);
    }

    function iconWeb() {
      const r = 10;
      c.save();
      c.translate(-3, -1);
      disc(col([52, 104, 190], 255), 0, 0, r);
      const ink = col(CREAM, 215);
      ring(ink, 1.1, -r, -r, r * 2, r * 2);
      line(ink, 1.1, -r, 0, r, 0); line(ink, 1.1, -8.4, -5.4, 8.4, -5.4); line(ink, 1.1, -8.4, 5.4, 8.4, 5.4);
      for (let k = 0; k < 2; k++) {
        const w = r * Math.abs(Math.cos(t * 1.2 + k * Math.PI / 2));
        ring(ink, 1.1, -w, -r, w * 2, r * 2);
      }
      c.restore();
      const x = 9 + Math.sin(t * 2) * 1.6, y = 6 + Math.cos(t * 2) * 1.6;
      line(col(ORANGE, 255), 2.6, x + 3.4, y + 3.4, x + 7.2, y + 7.2);
      disc(col(CREAM, 70), x, y, 4.8);
      ring(col(ORANGE, 255), 2, x - 4.8, y - 4.8, 9.6, 9.6);
    }

    function messageBars(color) {
      for (let i = 0; i < 3; i++) {
        const v = Math.max(0, Math.sin(t * 3 - i * 1.15));
        block(col(color, 60 + 195 * v), 9, -8 + i * 6.2, i === 1 ? 7 : 10, 3.6, 1.8);
      }
    }

    function bubble(color, glyph) {
      const p = (t * 0.9) % 1;
      ring(col(color, 150 * (1 - p)), 1.4, -16 - p * 5, -11 - p * 5, 22 + p * 10, 22 + p * 10);
      c.save();
      c.translate(-5, 0);
      disc(col(color, 255), 0, 0, 11.3);
      polygon(col(color, 255), [[-9, 5], [-12.5, 13], [-3, 10]]);
      glyph();
      c.restore();
      messageBars(color);
    }

    function iconWhatsapp() {
      bubble([37, 211, 102], () => {
        c.beginPath(); c.moveTo(-4.6, -5.4); c.bezierCurveTo(-5.6, 0.8, 0.6, 5.8, 5.6, 4.8); stroke(col(WHITE, 255), 3);
        disc(col(WHITE, 255), -4.8, -5.8, 1.7);
        disc(col(WHITE, 255), 5.8, 5, 1.7);
      });
    }

    function iconMessenger() {
      bubble([0, 132, 255], () =>
        polygon(col(WHITE, 255), [[-6.5, 3.4], [-1, -3.2], [1.4, -0.4], [6.5, -3.4], [1, 3.2], [-1.4, 0.4]]));
    }

    function iconTeams() {
      c.save();
      c.translate(-5, 0);
      disc(col([124, 131, 235], 255), 6, -8, 3.6);
      block(col([98, 100, 167], 255), -11, -9, 22, 22, 5);
      c.font = `bold 16px ${FONT}`; c.textAlign = "center"; c.textBaseline = "middle";
      c.fillStyle = col(WHITE, 255); c.fillText("T", 0, 2);
      c.restore();
      messageBars([150, 156, 255]);
    }

    function iconEmail() {
      const k = 0.5 + 0.5 * Math.sin(t * 3), tip = 3.5 - 16 * k, pale = [214, 221, 240];
      const body = [[-13, -5], [13, -5], [13, 11], [-13, 11]], flap = [[-13, -5], [13, -5], [0, tip]];
      if (k > 0.5) polygon(col(pale, 255), flap);
      const y = 5 - 15 * k;
      block(col(WHITE, 255), -8, y, 16, 12, 1.5);
      block(col(ORANGE, 255), -5.5, y + 3, 11, 1.7, 0.8);
      block(col(ORANGE, 200), -5.5, y + 6.4, 7, 1.7, 0.8);
      polygon(col(CREAM, 255), body);
      line(col(ORANGE, 255), 1.3, -13, 11, -2.5, 3);
      line(col(ORANGE, 255), 1.3, 13, 11, 2.5, 3);
      lines(col(ORANGE, 255), 1.3, body, true);
      if (k <= 0.5) { polygon(col(pale, 255), flap); lines(col(ORANGE, 255), 1.3, flap, true); }
    }

    function iconPhone() {
      c.save();
      c.translate(-5, 0);
      block(col(CREAM, 255), -7.5, -13, 15, 26, 3.5);
      block(col(NAVY, 255), -6, -10.5, 12, 19, 1.8);
      block(col(tint, 110 + 40 * Math.sin(t * 4)), -6, -10.5, 12, 19, 1.8);
      disc(col(CREAM, 255), 0, 11, 1);
      const p = (t * 1.2) % 1;
      if (p > 0.05) ring(col(CREAM, 230 * (1 - p)), 1.4, -p * 7, -p * 7, p * 14, p * 14);
      disc(col(CREAM, 255), 0, 0, 1.6);
      c.restore();
      for (let i = 0; i < 3; i++) {
        const v = Math.max(0, Math.sin(t * 4 - i * 0.9)), r = 6 + i * 4.2;
        arc(col(ORANGE, 70 + 185 * v), 1.6, 2 - r, -r, r * 2, r * 2, -38, 76);
      }
    }

    function iconGame() {
      c.save();
      c.translate(0, Math.sin(t * 6) * 0.8); c.rotate(Math.sin(t * 3.2) * 4 * Math.PI / 180);
      const body = col(CREAM, 255), dark = col(NAVY, 235);
      block(body, -14, -7.5, 28, 15, 7);
      disc(body, -9.5, 5.5, 6); disc(body, 9.5, 5.5, 6);
      block(dark, -12.6, -1.2, 7.2, 2.4, 1.1);
      block(dark, -10.2, -3.6, 2.4, 7.2, 1.1);
      const turn = Math.floor(t * 5) % 4;
      const spots = [[8, -3.4], [11.4, 0], [8, 3.4], [4.6, 0]];
      const colors = [[120, 214, 140], [235, 105, 105], [120, 180, 255], ORANGE];
      spots.forEach((p, i) => disc(i === turn ? col(colors[i], 255) : col(NAVY, 150), p[0], p[1], 1.7));
      disc(col(NAVY, 120), -3, 3.4, 1.9); disc(col(NAVY, 120), 3, 3.4, 1.9);
      c.restore();
    }

    function iconTerminal() {
      block(col([10, 14, 24], 255), -15, -11, 30, 22, 3.5);
      roundPath(c, -15, -11, 30, 22, 3.5); stroke(col(CREAM, 210), 1.2);
      disc(col([235, 105, 105], 255), -12, -8, 0.95);
      disc(col([255, 200, 80], 255), -9.4, -8, 0.95);
      disc(col([110, 214, 140], 255), -6.8, -8, 0.95);
      const cycle = (t * 1.5) % 4.6, current = Math.floor(cycle), part = cycle - current, widths = [12, 8, 14, 9];
      for (let i = 0; i < 4 && i <= current; i++) {
        const y = -3.2 + i * 5.2;
        lines(col(ORANGE, 255), 1.2, [[-12, y - 1.7], [-10, y], [-12, y + 1.7]]);
        const w = widths[i] * (i < current ? 1 : Math.min(1, part * 1.25));
        block(col(CREAM, 230), -8, y - 0.9, w, 1.8, 0.9);
        if (i === current && Math.floor(t * 4) % 2 === 0) block(col(ORANGE, 255), -8 + w + 1, y - 2, 2.2, 4, 0.6);
      }
    }

    function iconFile(search) {
      polygon(col(CREAM, 255), [[-9, -12], [3, -12], [9, -6], [9, 12], [-9, 12]]);
      polygon(col([188, 198, 224], 255), [[3, -12], [3, -6], [9, -6]]);
      const widths = [11, 11, 11, 7], total = search ? 4 : (t * 0.6) % 1 * 4.4;
      for (let i = 0; i < 4; i++) {
        const f = Math.max(0, Math.min(1, total - i));
        if (f > 0) block(col(NAVY, 150), -5.5, -3.4 + i * 4.6, Math.max(1.8, widths[i] * f), 1.8, 0.9);
      }
      if (search) {
        const x = 3 + Math.sin(t * 1.8) * 5, y = 2 + Math.cos(t * 1.3) * 5;
        line(col(ORANGE, 255), 2.6, x + 3.4, y + 3.4, x + 7, y + 7);
        disc(col(WHITE, 90), x, y, 4.8);
        ring(col(ORANGE, 255), 2, x - 4.8, y - 4.8, 9.6, 9.6);
      } else {
        const i = Math.min(3, Math.floor(total)), f = Math.min(1, total - i);
        const x = -5.5 + widths[i] * f, y = -2.5 + i * 4.6;
        line(col(ORANGE, 255), 3.4, x + 2.4, y - 2.4, x + 8.4, y - 8.4);
        line(col(NAVY, 255), 1.6, x, y, x + 2.2, y - 2.2);
      }
    }

    function iconGear() {
      c.save();
      c.rotate((t * 70 % 360) * Math.PI / 180);
      const body = col(CREAM, 255);
      disc(body, 0, 0, 8.2);
      for (let i = 0; i < 8; i++) { c.rotate(Math.PI / 4); c.fillStyle = body; c.fillRect(-2.1, -11.6, 4.2, 5); }
      disc(col(NAVY, 255), 0, 0, 3.3);
      c.restore();
    }

    // The wordmark (NY orange, X cream) and the name of the state.
    function tag() {
      text("NY", 8.5, "bold", rgba(ORANGE, 235), 21, 15);
      c.font = `bold ${8.5 * 4 / 3}px ${FONT}`;
      const ny = c.measureText("NY").width;
      text("X", 8.5, "bold", rgba(CREAM, 235), 21 + ny, 15);
      if (!label) return;
      c.font = `600 ${9.5 * 4 / 3}px ${FONT}`;
      const width = c.measureText(label).width + 4;
      const x = 80 - width / 2 - 14, w = width + 28;
      block(rgba([12, 17, 28], 214), x, 152, w, 22, 11);
      roundPath(c, x, 152, w, 22, 11); stroke(rgba(ORANGE, 70), 1);
      disc(tone(255), x + 11, 163, 3.4 + 0.9 * Math.sin(t * 4));
      c.textAlign = "center"; c.textBaseline = "middle"; c.fillStyle = rgba(CREAM);
      c.fillText(label, x + 14 + (w - 14) / 2, 163.5);
    }

    function draw() {
      const box = canvas.getBoundingClientRect(), ratio = window.devicePixelRatio || 1;
      const width = Math.max(1, Math.round(box.width * ratio)), height = Math.max(1, Math.round(box.width * H / W * ratio));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = layer.width = width;
        canvas.height = layer.height = height;
      }
      const f = width / W;
      c.setTransform(f, 0, 0, f, 0, 0);
      c.clearRect(0, 0, W, H);
      scenery(); jaguar(); extras(); tag();
      g.setTransform(f, 0, 0, f, 0, 0);
      g.clearRect(0, 0, W, H);
      for (let i = 0; i < 5; i++) {                           // soft shadow
        roundPath(g, 8 - i * 1.4, 8 - i * 1.4 + 3 + i * 0.6, 144 + i * 2.8, 176 + i * 2.8, 30 + i * 1.4);
        g.fillStyle = rgba([0, 0, 0], 17); g.fill();
      }
      g.save();                                               // the scene, clipped to the rounded panel
      roundPath(g, 8, 8, 144, 176, 30); g.clip();
      g.drawImage(layer, 0, 0, W, H);
      g.restore();
      roundPath(g, 8, 8, 144, 176, 30);                       // the logo's orange outline, dim when asleep
      g.strokeStyle = rgba(ORANGE, 235 - 110 * (weight[0] + weight[7])); g.lineWidth = 2.2; g.stroke();
    }

    let last = 0;
    function frame(now) {
      const dt = last ? Math.min(0.1, (now - last) / 1000) : 1 / 30;
      if (!last || dt >= 1 / 40) { last = now; advance(dt); draw(); }
      requestAnimationFrame(frame);
    }

    function aim(event) {
      const box = canvas.getBoundingClientRect();
      pointX = Math.max(-1, Math.min(1, (event.clientX - box.left - box.width / 2) / (box.width / 3)));
      pointY = Math.max(-1, Math.min(1, (event.clientY - box.top - box.height * 0.4) / (box.height / 3)));
      aiming = true;
    }
    canvas.addEventListener("pointerdown", event => { patSince = t; aim(event); });
    canvas.addEventListener("pointermove", aim);
    for (const type of ["pointerup", "pointercancel", "pointerleave"])
      canvas.addEventListener(type, () => aiming = false);

    return {
      // name: one of STATES; doing: activity while working; shownName: text of the label.
      set(name, doing, shownName) {
        label = shownName || "";
        const i = STATES.indexOf(name);
        if (i < 0) return;
        activity = doing || "";
        if (activity !== "") shown = activity;
        if (i === state) return;
        state = i;
        since = 0;
      },
      start() { requestAnimationFrame(frame); },
      // Tests: move time forward and draw one frame, as `Nyx-Face.exe --capturar` does.
      render(seconds) {
        for (let q = 0; q < Math.round(seconds * 30); q++) advance(1 / 30);
        draw();
      },
      pat() { patSince = t; }
    };
  }

  window.NyxFace = { create, states: STATES };
})();
