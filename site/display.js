// The moving background of both dashboards. Every shape is drawn from real figures supplied by ukge.status.display.
// It sits faintly behind the page. After a minute without input, or from the button, it fills the window with labels.
// Any input brings the page back. Violet, pink and lime are used because no party has them. Party colours mark party data only.
(function () {
  if (window.sfDisplay) return;
  const VIOLET = '#a970ff', PINK = '#ff4fd8', LIME = '#c6f432', TEXT = '#ece8f5', DARK = '#0c0716', IDLE = 60e3, TAU = Math.PI * 2;
  const PARTY = {Con: '#3d8fe0', Lab: '#f0385f', LD: '#f29100', Ref: '#22bfd6', Grn: '#1fa866', SNP: '#e3c62b', PC: '#4f9d93', RB: '#8a8fdc',
    Oth: '#8b9197', Spk: '#d0d5d8', SF: '#5a9a90', DUP: '#d46a4c', APNI: '#e2b322', SDLP: '#2aa82c', UUP: '#48a5ee', TUV: '#7ba3cf', NIoth: '#8b9197'};
  const still = matchMedia('(prefers-reduced-motion:reduce)');
  let D, cv, c, W, H, moving = true, open = false, byButton = false, k = 0, t = 0, last = 0, drawn = 0, input = performance.now(), opened = 0, from = null, box = null;

  const alpha = a => { c.globalAlpha = a * (dim() + (1 - dim()) * k); };
  const dim = () => box ? .2 : .13;                          // fainter on narrow screens, where text covers everything
  const party = p => k > .3 ? PARTY[p] || VIOLET : VIOLET;   // behind the page nothing is labelled, so no party colours
  const name = p => D.names[p] || p;
  const pct = x => x >= .995 ? 'over 99%' : Math.round(x * 100) + '%';
  const long = s => new Date(s + 'T12:00').toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'});
  function text(s, x, y, size, colour, align, a) {
    if (k < .05) return;
    c.globalAlpha = k * (a || 1); c.fillStyle = colour || TEXT; c.textAlign = align || 'left';
    c.font = `${size > 20 ? 700 : 500} ${size}px ui-monospace,Menlo,Consolas,monospace`; c.fillText(s, x, y);
  }
  function line(points, colour, width, a) {
    c.beginPath(); points.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]));
    c.strokeStyle = colour; c.lineJoin = 'round';
    alpha(a * .22); c.lineWidth = width * 4; c.stroke(); alpha(a); c.lineWidth = width; c.stroke();
  }
  function dot(x, y, r, colour, a) { c.beginPath(); c.arc(x, y, r, 0, TAU); c.fillStyle = colour; alpha(a); c.fill(); }
  function rect(x, y, w, h, colour, a) { c.fillStyle = colour; alpha(a); c.fillRect(x, y, w, h); }
  function panel(title, x, y, w, h, draw) {
    c.strokeStyle = VIOLET; c.lineWidth = 1.5; alpha(.55);
    for (const [px, py, sx, sy] of [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]]) {
      c.beginPath(); c.moveTo(px + 14 * sx, py); c.lineTo(px, py); c.lineTo(px, py + 14 * sy); c.stroke();
    }
    text(title.toUpperCase(), x + 12, y + 20, 12, VIOLET);
    draw(x + 14, y + 34, w - 28, h - 48);
  }

  function polls(x, y, w, h) {
    const P = Object.keys(D.trend), n = D.trend[P[0]].length, top = Math.max(...P.flatMap(p => D.trend[p])) * 1.05, right = k > .3 ? 118 : 0;
    const head = Math.min(n - 1, t / 14 % 1.25 * (n - 1)), at = i => [x + (w - right) * i / (n - 1), i];
    const ends = P.map(p => {
      const pts = D.trend[p].map((v, i) => [at(i)[0], y + h - h * v / top]);
      line(pts, party(p), 1.3, .3); line(pts.slice(0, Math.floor(head) + 1), party(p), 2, 1);
      const e = pts[Math.floor(head)]; dot(e[0], e[1], 4, party(p), 1);
      return {p, y: e[1], v: D.trend[p][Math.floor(head)]};
    }).sort((a, b) => a.y - b.y);
    ends.forEach((e, i) => { if (i) e.y = Math.max(e.y, ends[i - 1].y + 16); });
    ends.forEach(e => text(`${D.short[e.p]} ${e.v.toFixed(1)}`, x + w - right + 12, e.y + 4, 13, PARTY[e.p]));
    text(long(D.dates[Math.floor(head)]), x + w, y - 14, 12, TEXT, 'right', .8);
  }
  function trace(values, unit, dates) {
    return (x, y, w, h) => {
      const top = Math.max(...values) * 1.1, head = Math.min(values.length - 1, Math.floor(t / 9 % 1.2 * values.length));
      const pts = values.map((v, i) => [x + w * i / (values.length - 1), y + h - h * v / top]);
      line(pts, VIOLET, 1.2, .35); line(pts.slice(0, head + 1), PINK, 2, 1);
      dot(pts[head][0], pts[head][1], 4 + 2 * Math.sin(t * 5), PINK, 1);
      text(`${values[head].toFixed(1)} ${unit}, ${long(dates[head])}`, x + w, y - 14, 12, TEXT, 'right', .85);
    };
  }
  function pollsters(x, y, w, h) {
    const f = D.house[Math.floor(t / 3.5) % D.house.length], P = Object.keys(f.gaps), top = Math.max(...D.house.flatMap(q => Object.values(q.gaps).map(Math.abs)));
    const grow = Math.min(1, t % 3.5 * 2), row = h / P.length, mid = x + w * .56;
    text(f.name, x + w, y - 14, 12, TEXT, 'right');
    P.forEach((p, i) => {
      const v = f.gaps[p], s = w * .3 * v / top * grow, yy = y + row * i + row * .2;
      rect(Math.min(mid, mid + s), yy, Math.abs(s), row * .6, party(p), .9);
      text(D.short[p], x, yy + row * .45, 12); text((v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1), x + w, yy + row * .45, 12, TEXT, 'right');
    });
    rect(mid, y, 1, h, TEXT, .5);
  }
  let GEO = null, geoFrom;                                   // Path2D shapes, built once per map
  function shapes() {
    if (D.geo !== geoFrom) { geoFrom = D.geo; GEO = D.geo ? D.geo.shapes.map(s => ({path: new Path2D(s[0]), x: s[1], y: s[2]})) : null; }
    return GEO;
  }
  function scan(x, y, w, h) {
    const G = shapes();
    if (!G) return dots(x, y, w, h);
    // The geographic radar: every constituency in its 2024 shape (British National Grid, north up), lit as the beam passes.
    const S = D.seats, [vx, vy, vw, vh] = D.geo.view, card = k > .3 ? 74 : 0, z = Math.min(w / vw, (h - card) / vh);
    const ox = x + (w - z * vw) / 2 - z * vx, oy = y + (h - card - z * vh) / 2 - z * vy;
    const mx = ox + z * (vx + vw / 2), my = oy + z * (vy + vh / 2), R = Math.hypot(z * vw, z * vh) / 2, beam = t * TAU / 9 % TAU;
    c.save(); c.beginPath(); c.rect(x - 14, y - 14, w + 28, h + 14); c.clip();             // keep the rings inside the panel
    c.strokeStyle = VIOLET; c.lineWidth = 1;
    for (const q of [.33, .66, 1]) { c.beginPath(); c.arc(mx, my, R * q, 0, TAU); alpha(.28); c.stroke(); }
    for (let i = 0; i < 26; i++) {
      c.beginPath(); c.moveTo(mx, my); c.arc(mx, my, R, beam - (i + 1) * .025, beam - i * .025); c.closePath();
      c.fillStyle = VIOLET; alpha(.22 * (1 - i / 26)); c.fill();
    }
    c.translate(ox, oy); c.scale(z, z);
    const edge = .7 / z;                                     // hairline borders at any size
    S.forEach((s, i) => {
      const g = G[i], since = ((beam - Math.atan2(oy + z * g.y - my, ox + z * g.x - mx)) % TAU + TAU) % TAU, glow = Math.exp(-since * 1.1);
      const close = s[4] < D.close, base = close ? .4 + .25 * Math.sin(t * 2 + i) : .34, colour = k > .3 ? party(s[3]) : close ? PINK : VIOLET;
      c.fillStyle = colour; alpha(Math.min(1, base + glow * .66)); c.fill(g.path);
      if (k > .05) { c.strokeStyle = DARK; c.lineWidth = edge; alpha(.9); c.stroke(g.path); }
      if (glow > .45) { c.strokeStyle = colour; c.lineWidth = 2.2 / z; alpha(glow * .5); c.stroke(g.path); }
    });
    c.restore();
    if (k < .3) return;
    const n = Math.floor(t / 1.6) * 97 % S.length, s = S[n], g = G[n], a = ox + z * g.x, b = oy + z * g.y, q = 7 + 12 * Math.max(0, 1 - t % 1.6 * 3);
    c.save(); c.translate(ox, oy); c.scale(z, z); c.strokeStyle = LIME; c.lineWidth = 2.5 / z; alpha(1); c.stroke(g.path); c.restore();
    c.strokeStyle = LIME; c.lineWidth = 1.5; alpha(.8); c.strokeRect(a - q, b - q, 2 * q, 2 * q);
    label(s, x, y, w, h);
  }
  function label(s, x, y, w, h) {
    const yy = y + h - 46;
    text(s[0], x + w / 2, yy, w < 420 ? 15 : 20, LIME, 'center');
    text(`${name(s[3])} ${s[3] == 'Spk' ? 'assumed' : pct(s[4]) + ' to win'}`, x + w / 2, yy + 20, 13, TEXT, 'center');
    rect(x + w / 2 - 110, yy + 32, 220, 5, VIOLET, .3); rect(x + w / 2 - 110, yy + 32, 220 * s[4] * Math.min(1, t % 1.6 * 2.5), 5, party(s[3]), 1);
  }
  function dots(x, y, w, h) {                               // the equal-seats radar, if no map shapes were supplied
    const S = D.seats, xs = S.map(s => s[1]), ys = S.map(s => s[2]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const card = k > .3 ? 74 : 0, z = Math.min(w / (x1 - x0 + 2), (h - card) / (y1 - y0 + 2)), ox = x + (w - z * (x1 - x0)) / 2, oy = y + z, r = Math.max(z * .62, 1.4);
    const px = s => ox + z * (s[1] - x0), py = s => oy + z * (y1 - s[2]), mx = ox + z * (x1 - x0) / 2, my = oy + z * (y1 - y0) / 2, R = Math.min(z * (y1 - y0) / 2 + z, w / 2);
    const beam = t * TAU / 9 % TAU;
    c.strokeStyle = VIOLET; c.lineWidth = 1;
    for (const q of [.33, .66, 1]) { c.beginPath(); c.arc(mx, my, R * q, 0, TAU); alpha(.28); c.stroke(); }
    for (let i = 0; i < 26; i++) {
      c.beginPath(); c.moveTo(mx, my); c.arc(mx, my, R, beam - (i + 1) * .025, beam - i * .025); c.closePath();
      c.fillStyle = VIOLET; alpha(.22 * (1 - i / 26)); c.fill();
    }
    S.forEach((s, i) => {
      const a = px(s), b = py(s), since = ((beam - Math.atan2(b - my, a - mx)) % TAU + TAU) % TAU, glow = Math.exp(-since * 1.1), close = s[4] < D.close;
      const base = close ? .45 + .3 * Math.sin(t * 2 + i) : .4, colour = k > .3 ? party(s[3]) : close ? PINK : VIOLET;
      if (glow > .5) dot(a, b, r * 2.1, colour, glow * .3);
      dot(a, b, r, colour, Math.min(1, base + glow * .7));
    });
    if (k < .3) return;
    const s = S[Math.floor(t / 1.6) * 97 % S.length], a = px(s), b = py(s), q = 7 + 12 * Math.max(0, 1 - t % 1.6 * 3);
    c.strokeStyle = LIME; c.lineWidth = 2; alpha(1); c.strokeRect(a - q, b - q, 2 * q, 2 * q);
    label(s, x, y, w, h);
  }
  function hung(x, y, w, h) {
    const r = Math.min(w * .22, h / 2) - 5, mx = x + r + 6, my = y + h / 2, n = 60;
    for (let i = 0; i < n; i++) {
      const on = i < D.hung * n, a = i / n * TAU - TAU / 4, lit = on ? .65 + .35 * Math.cos((t * 1.2 - i / n) * TAU / 4) : .22;
      c.strokeStyle = on ? PINK : VIOLET; c.lineWidth = Math.max(2, r * .07); alpha(lit);
      c.beginPath(); c.moveTo(mx + Math.cos(a) * r * .78, my + Math.sin(a) * r * .78); c.lineTo(mx + Math.cos(a) * r, my + Math.sin(a) * r); c.stroke();
    }
    text(pct(D.hung), mx + r + 20, my + 4, 30); text('no party reaches 326', mx + r + 20, my + 24, 12, TEXT, 'left', .85);
  }
  function simulations(x, y, w, h) {
    const P = Object.keys(D.hist), p = P[Math.floor(t / 5) % P.length], v = D.hist[p], top = Math.max(...v), grow = Math.min(1, t % 5 / 1.2), b = w / 61;
    v.forEach((n, i) => { if (n) rect(x + b * i, y + h - h * n / top * grow, Math.max(1, b - 1.5), h * n / top * grow, party(p), .9); });
    rect(x, y + h, w, 1, TEXT, .4); rect(x + w * 326 / 610, y, 1.5, h, TEXT, .7);
    text(name(p), x + w, y - 14, 12, PARTY[p], 'right'); text('326', x + w * 326 / 610 + 5, y + 10, 11);
    text('0', x, y + h + 12, 11); text('600 seats', x + w, y + h + 12, 11, TEXT, 'right');
  }
  function calibration(x, y, w, h) {
    line([[x, y + h], [x + w, y]], VIOLET, 1, .5);
    const head = t / 8 % 1.2;
    D.cal.forEach(([p, won]) => { const on = p <= head, near = Math.max(0, 1 - Math.abs(head - p) * 8); dot(x + w * p, y + h - h * won, 4 + 5 * near, LIME, on ? 1 : .3); });
    text('chance given', x + w, y + h - 6, 11, TEXT, 'right', .8); text('how often it happened', x + 4, y + 10, 11, TEXT, 'left', .8);
  }
  function record(x, y, w, h) {
    const n = D.cover.length, cw = w / n, most = Math.max(...D.cover.map(r => r[2])), rh = (h - 16) / most, lit = Math.floor(t / 1.2) % n;
    D.cover.forEach(([year, inside, of], i) => {
      for (let j = 0; j < of; j++) rect(x + cw * i + 2, y + h - 16 - rh * (j + 1) + 2, cw - 5, rh - 3, j < inside ? LIME : PINK, i == lit ? 1 : .42);
      text(year, x + cw * (i + .5) - 1, y + h, 11, TEXT, 'center', i == lit ? 1 : .7);
    });
    text(`${D.cover[lit][1]} of ${D.cover[lit][2]} inside`, x + w, y - 14, 12, TEXT, 'right');
  }
  function ticker(y) {
    if (k < .05) return;
    c.font = '500 14px ui-monospace,Menlo,Consolas,monospace';
    const items = D.seats.filter(s => s[3] != 'Spk').sort((a, b) => a[4] - b[4]).slice(0, 30).map(s => [`${s[0]}  `, `${D.short[s[3]] || s[3]} ${pct(s[4])}     `, s[3]]);
    const wide = items.map(i => [c.measureText(i[0]).width, c.measureText(i[1]).width]), all = wide.reduce((a, b) => a + b[0] + b[1], 0);
    rect(0, y - 22, W, 1, VIOLET, .5);
    let x = -(t * 45 % all);
    while (x < W) items.forEach((i, j) => { if (x > -500 && x < W) { text(i[0], x, y, 14); text(i[1], x + wide[j][0], y, 14, PARTY[i[2]]); } x += wide[j][0] + wide[j][1]; });
  }

  function draw() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    if (W != innerWidth || H != innerHeight || cv.width != Math.round(innerWidth * dpr)) { W = innerWidth; H = innerHeight; cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
    if (k) { c.globalAlpha = k; c.fillStyle = DARK; c.fillRect(0, 0, W, H); }
    box = W >= 900;
    const g = 16, top = 62, bottom = H - 44, h = bottom - top;
    if (box) {
      const s = Math.min(W * .29, 480), m = W - 2 * s - 4 * g, r = W - s - g, a = (h - 2 * g) / 3;
      panel('Poll average, per cent', g, top, s, a * 1.25, polls);
      panel('Poll movement', g, top + a * 1.25 + g, s, a * .85, trace(D.move, 'pts', D.moveDates));
      panel('Pollster against average', g, top + a * 2.1 + 2 * g, s, a * .9, pollsters);
      panel(`Scanning 650 seats`, s + 2 * g, top, m, h, scan);
      const q = (h - 3 * g) / 4;
      panel('Hung parliament', r, top, s, q * .8, hung);
      panel('Simulated seats', r, top + q * .8 + g, s, q * 1.2, simulations);
      panel('Calibration, backtest', r, top + q * 2 + 2 * g, s, q, calibration);
      panel('Seat ranges, backtest', r, top + q * 3 + 3 * g, s, q, record);
    } else {
      panel('Scanning 650 seats', g, top, W - 2 * g, h * .54, scan);
      panel('Poll average, per cent', g, top + h * .54 + g, W - 2 * g, h * .23, polls);
      panel('Simulated seats', g, top + h * .77 + 2 * g, W - 2 * g, h * .23 - 2 * g, simulations);
    }
    const now = new Date();
    text('SIX FIFTY', g, 36, 24, LIME);
    if (box) text(D.label, 170, 35, 14, TEXT);
    text(box ? `${now.toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'})}  ${now.toLocaleTimeString('en-GB')}` : now.toLocaleTimeString('en-GB'), W - g, 35, 14, TEXT, 'right');
    if (box && performance.now() - opened < 6e3) text(byButton ? 'Click or press a key to return' : 'Move or press a key to return', W / 2, 35, 13, PINK, 'center');
    ticker(H - 16);
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (!D) return;
    const run = moving && !still.matches;
    if (!open && run && now - input > IDLE && !document.hidden) show(false);
    const step = Math.min(now - last, 100); last = now;
    k = open ? Math.min(1, k + step / 900) : Math.max(0, k - step / 350);
    if (!open && !k && cv.style.zIndex != -1) { cv.style.zIndex = -1; cv.style.pointerEvents = 'none'; }
    if (!run && !k && drawn && W == innerWidth && H == innerHeight) return;     // paused, so one still frame is enough
    if (now - drawn < (k ? 30 : 45)) return;                                    // about 20 frames a second behind the page, 30 in full
    t = run ? t + Math.min(now - drawn, 100) / 1000 : 11.5; drawn = now; draw();
  }
  function show(button) { open = true; byButton = button; opened = performance.now(); from = null; cv.style.zIndex = 99999; cv.style.pointerEvents = 'auto'; }
  function wake(e) {
    input = performance.now();
    if (!open || input - opened < 500) return;
    if (e.type == 'pointermove') {                       // ignore the small jitter of a mouse at rest
      from = from || [e.clientX, e.clientY];
      if (byButton || Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 12) return;
    }
    if (byButton && e.type == 'wheel') return;
    if (e.type == 'keydown') { e.preventDefault(); e.stopPropagation(); }
    open = false;
  }

  window.sfDisplay = function (data, options) {
    // An update without map shapes keeps the ones already loaded, so a page only has to send them once.
    if (data) D = data.geo || !D || !D.geo ? data : Object.assign({}, data, {geo: D.geo});
    moving = options.moving; drawn = 0;
    if (!cv) {
      cv = document.createElement('canvas'); cv.id = 'st-display'; cv.setAttribute('aria-hidden', 'true');
      cv.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;z-index:-1;pointer-events:none';
      c = cv.getContext('2d');
      for (const e of ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll']) addEventListener(e, wake, {capture: true, passive: e != 'keydown'});
      document.addEventListener('click', e => { if (e.target.closest && e.target.closest('[data-st-show]') && cv.style.zIndex == -1) show(true); });
      requestAnimationFrame(frame);
    }
    const host = document.querySelector('[data-testid="stApp"]') || document.body;
    if (cv.parentNode != host) host.appendChild(cv);
  };
})();
