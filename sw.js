// Overline web: this worker shows notifications, including the ones the alerts server pushes while the
// app is closed. It doesn't cache anything, so a new version of the page is picked up on the next load.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

// The bet that's going has one alert of its own, "live": every leg is on it, and it's changed where it is, with no
// sound, each time a leg moves. "liveoff" takes it down when there's nothing left going. (An iPhone can't change an
// alert once it's up, so it's only sent one at a break in the game.)
const LIVE = "live";
async function takeDown(){
  for (const n of await self.registration.getNotifications({tag: LIVE})) n.close();
}

async function show(m){
  if (m.kind === "liveoff") return takeDown();
  // the live one brings its legs in pieces, for the card, where an alert has its game
  const live = m.kind === LIVE, tag = m.tag || "", card = m.game && typeof m.game === "object" ? m.game : null;
  // a slip that has landed or lost says so itself, with every leg on it
  if (tag.startsWith("slip|") && (m.kind === "hit" || m.kind === "bust")) await takeDown();
  const o = {body: m.body || "", tag: tag || undefined, renotify: !!tag && !live, icon: "icon-192.png", badge: "badge-96.png", data: {game: card ? null : m.game || null, live}};
  if (live) { o.silent = true; o.actions = [{action: "off", title: "Switch off"}]; }
  // On Android an alert can have a picture, so the bet is a card there, as it is in the app. A computer gets the words
  if (live && card && card.rows && card.rows.length && /Android/.test(navigator.userAgent)) {
    const pic = await Promise.race([picture(card).catch(() => ""), new Promise(r => setTimeout(r, 9000, ""))]);
    if (pic) { o.image = pic; o.body = card.x || card.s || o.body; }
  }
  return self.registration.showNotification(m.title || "Overline", o);
}

self.addEventListener("push", e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (x) { m = {title: "Overline", body: e.data ? e.data.text() : ""}; }
  e.waitUntil(show(m));
});

self.addEventListener("notificationclick", e => {
  const d = e.notification.data || {}, off = e.action === "off";
  // the live one stays up when it's tapped: the bet's still going
  if (!d.live || off) e.notification.close();
  const say = off ? {live_off: true} : d.live ? {open_tab: "picks"} : d.game ? {open_game: d.game} : null;
  const at = off ? "./#live=off" : d.live ? "./#tab=picks" : d.game ? "./#game=" + encodeURIComponent(d.game) : "./";
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(list => {
    for (const c of list) {
      if ("focus" in c) {
        if (say) c.postMessage(say);
        return c.focus();
      }
    }
    return self.clients.openWindow(at);
  }));
});

/* ---------- the bet as a card ---------- */
// The same card the app draws for its own note (Notifications.drawCard): a change to one goes in both. A bar for each leg that goes from red
// to orange to gold to green as it fills, and over the line when it lands. Sizes are in points of a card 312 wide.
// Android leaves a picture 188 of those down before it cuts the bottom off.
const CDN = "https://a.espncdn.com/combiner/i?img=/i/";
function legPic(r){ const f = r.f || ""; return !f || f.startsWith("https://") ? f : r.g ? CDN + "teamlogos/" + f + "&w=96&h=96" : CDN + "headshots/" + f.replace("/", "/players/full/") + ".png&w=160&h=116"; }
let fontsIn = null;   // (not called fonts: a worker has its own by that name)
function cardFonts(){
  if (!fontsIn) fontsIn = Promise.all([["Big Shoulders", "fonts/big-shoulders-display-latin-800-normal.woff2", "800"], ["Figtree", "fonts/figtree-latin-wght-normal.woff2", "300 900"]].map(async ([n, u, w]) => {
    const f = new FontFace(n, "url(" + u + ")", {weight: w}); self.fonts.add(await f.load());
  })).catch(() => {});
  return fontsIn;
}
async function picture(d){
  if (typeof OffscreenCanvas === "undefined") return "";
  const soon = (p, ms) => Promise.race([p, new Promise(r => setTimeout(r, ms, null))]), pics = {};
  await soon(Promise.all([cardFonts()].concat(d.rows.slice(0, 12).map(async (r, i) => {
    const u = legPic(r); if (!u) return;
    try{ const g = await fetch(u, {mode: "cors"}); if (g.ok) pics[i] = await createImageBitmap(await g.blob()); }catch(e){}
  }))), 5000);
  const cv = new OffscreenCanvas(1, 1); drawCard(cv, d, {w: 312, most: 188, k: 3, head: false, pics});
  let b = await cv.convertToBlob({type: "image/webp", quality: .92}); if (b.type !== "image/webp") b = await cv.convertToBlob({type: "image/png"});
  const a = new Uint8Array(await b.arrayBuffer()); let s = ""; for (let i = 0; i < a.length; i += 8192) s += String.fromCharCode.apply(null, a.subarray(i, i + 8192));
  return "data:" + b.type + ";base64," + btoa(s);
}
const CARD = {
  NUM: '"Big Shoulders","Roboto Condensed","Arial Narrow",sans-serif', UI: 'Figtree,Roboto,system-ui,sans-serif',
  SHIRT: "M14 6 9 8 3.5 14 8 19 11 16.8V35h18V16.8L32 19 36.5 14 31 8 26 6c-1 2.6-3.2 4-6 4s-5-1.4-6-4Z", SINGLET: "M13.5 5H16c.6 3.4 2 5 4 5s3.4-1.6 4-5h2.5c.2 4.5 1.8 7.5 4.5 9v21.5H9V14c2.7-1.5 4.3-4.5 4.5-9Z",
  // red, orange, gold, lime, green: how far along a leg is
  STOPS: [[0, 255, 68, 72], [.3, 255, 106, 32], [.55, 255, 146, 30], [.78, 255, 200, 48], [.93, 176, 224, 66], [1, 47, 224, 138]]
};
function hue(v){
  const s = CARD.STOPS; v = Math.max(0, Math.min(1, v));
  for (let i = 1; i < s.length; i++) if (v <= s[i][0]) { const a = s[i - 1], b = s[i], t = (v - a[0]) / (b[0] - a[0]); return [1, 2, 3].map(k => Math.round(a[k] + (b[k] - a[k]) * t)); }
  return s[s.length - 1].slice(1);
}
const ink = (c, a) => "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + (a == null ? 1 : a) + ")";
const DONE = [47, 224, 138];
function pill(x, X, Y, w, h, r){ r = Math.min(r, w / 2, h / 2); x.beginPath(); x.moveTo(X + r, Y); x.arcTo(X + w, Y, X + w, Y + h, r); x.arcTo(X + w, Y + h, X, Y + h, r); x.arcTo(X, Y + h, X, Y, r); x.arcTo(X, Y, X + w, Y, r); x.closePath(); }
function fitTo(x, t, w){ t = String(t || ""); if (x.measureText(t).width <= w) return t; while (t.length > 1 && x.measureText(t + "\u2026").width > w) t = t.slice(0, -1); return t.trimEnd() + "\u2026"; }
function kitOf(hex){
  if (!/^[0-9a-f]{6}$/i.test(hex || "")) return {fill: "#3a4d78", ink: "#fff"};
  const c = [0, 2, 4].map(i => parseInt(hex.substr(i, 2), 16)), lum = (.2126 * c[0] + .7152 * c[1] + .0722 * c[2]) / 255, lift = lum < .12 ? .3 : 0;
  return {fill: "rgb(" + c.map(v => Math.round(v + (255 - v) * lift)).join(",") + ")", ink: lum > .62 ? "#0b1220" : "#fff"};
}
function backing(x, W, H, r){
  pill(x, 0, 0, W, H, r); x.save(); x.clip();
  let g = x.createLinearGradient(0, 0, W * .6, H); g.addColorStop(0, "#1a2749"); g.addColorStop(.6, "#10192e"); g.addColorStop(1, "#0a111e"); x.fillStyle = g; x.fillRect(0, 0, W, H);
  // the line over the top, which is the name
  x.shadowColor = "rgba(255,122,26,.9)"; x.shadowBlur = 16 * x.k; x.fillStyle = "#ff7a1a"; pill(x, 14, -2.2, W * .3, 4.4, 2.2); x.fill(); x.shadowBlur = 0;
  x.restore();
  pill(x, .5, .5, W - 1, H - 1, r - .5); x.strokeStyle = "rgba(148,170,210,.2)"; x.lineWidth = 1; x.stroke();
  x.save(); pill(x, 0, 0, W, H, r); x.clip(); g = x.createLinearGradient(14, 0, 14 + W * .3, 0); g.addColorStop(0, "#ff7a1a"); g.addColorStop(1, "#ffb067"); x.fillStyle = g; pill(x, 14, -2.2, W * .3, 4.4, 2.2); x.fill(); x.restore();
}
// it fills to the line (the white mark) and goes over it when the leg lands
function legBar(x, X, Y, w, h, row){
  const live = row.s === "live", won = row.s === "won", at = live ? Math.max(row.a > 0 ? .045 : 0, Math.min(.985, row.a / 100)) : won ? 1 : 0, L = w * .9;
  pill(x, X, Y, w, h, h / 2); x.fillStyle = "rgba(148,170,210,.17)"; x.fill();
  if (at > 0){
    const c = won ? DONE : hue(at), len = won ? w : Math.max(h, L * at), from = won ? [22, 163, 98] : hue(Math.max(0, at - .42)), g = x.createLinearGradient(X, 0, X + len, 0);
    g.addColorStop(0, ink(from, .95)); g.addColorStop(1, ink(c));
    x.save(); x.shadowColor = ink(c, .75); x.shadowBlur = 7 * x.k; pill(x, X, Y, len, h, h / 2); x.fillStyle = g; x.fill(); x.restore();
    pill(x, X + 1.5, Y + 1, Math.max(1, len - 3), Math.max(1, h * .3), h * .15); x.fillStyle = "rgba(255,255,255,.28)"; x.fill();
  }
  pill(x, X + L - 1, Y - 2.5, 2, h + 5, 1); x.fillStyle = won ? "#fff" : "rgba(238,243,250,.8)"; x.fill();
}
function legFace(x, cx, cy, r, row, pic){
  const c = row.s === "won" ? DONE : row.s === "live" ? hue(row.a / 100) : [110, 126, 158], k = kitOf(row.k);
  x.save(); x.beginPath(); x.arc(cx, cy, r, 0, 7); x.closePath();
  const g = x.createRadialGradient(cx, cy - r * .5, 0, cx, cy, r * 1.3); g.addColorStop(0, "#2a3a63"); g.addColorStop(1, "#131d36"); x.fillStyle = g; x.fill(); x.clip();
  if (pic) { const w = pic.width, h = pic.height, s = row.g ? 1.5 * r / Math.max(w, h) : Math.max(2 * r / w, 2 * r / h); x.drawImage(pic, cx - w * s / 2, row.g ? cy - h * s / 2 : cy + r - h * s, w * s, h * s); }
  else {
    const s = 2 * r / 40; x.translate(cx - r, cy - r + s); x.scale(s, s);
    const p = new Path2D(/basket|aussie/.test(row.sp || "") ? CARD.SINGLET : CARD.SHIRT); x.fillStyle = k.fill; x.fill(p); x.strokeStyle = "rgba(255,255,255,.3)"; x.lineWidth = 1; x.stroke(p);
    x.fillStyle = k.ink; x.font = "800 " + (String(row.m || "").length > 2 ? 10.5 : 14) + "px " + CARD.NUM; x.textAlign = "center"; x.fillText(row.m || "", 20, 27.5); x.textAlign = "left";
  }
  x.restore();
  x.beginPath(); x.arc(cx, cy, r + .4, 0, 7); x.strokeStyle = ink(c, row.s === "wait" ? .5 : 1); x.lineWidth = r > 20 ? 2.2 : 1.6; x.stroke();
}
function ticked(x, cx, cy, r){
  x.beginPath(); x.arc(cx, cy, r, 0, 7); x.fillStyle = "#2fe08a"; x.fill();
  x.beginPath(); x.moveTo(cx - r * .45, cy + r * .02); x.lineTo(cx - r * .1, cy + r * .38); x.lineTo(cx + r * .48, cy - r * .34); x.strokeStyle = "#062415"; x.lineWidth = r * .3; x.lineCap = "round"; x.lineJoin = "round"; x.stroke(); x.lineCap = "butt";
}
// how much room what they have takes at the right: the same for each leg, so the lines sit one under another
function sideWidth(x, rows, small){
  let w = small ? 21 : 34;
  for (const r of rows){
    x.font = "800 " + (small ? 14.5 : 19) + "px " + CARD.NUM; if (r.s === "live") w = Math.max(w, x.measureText(r.c || r.p + "%").width);
    x.font = "800 " + (small ? 12.5 : 14.5) + "px " + CARD.NUM; if (r.s === "wait") w = Math.max(w, x.measureText(r.t || "").width);
  }
  return w + (small ? 7 : 9);
}
function legRow(x, X, Y, W, H, row, pic, small, side){
  const r = small ? Math.min(12, H / 2 - 3) : Math.min(15, H / 2 - 3.5), cy = Y + H / 2, tx = X + 2 * r + (small ? 8 : 10), right = X + W, won = row.s === "won", wait = row.s === "wait", mid = right - side / 2 + (small ? 3 : 4);
  legFace(x, X + r + 1, cy, r, row, pic);
  const pc = row.p != null ? row.p + "%" : "", UIB = "700 " + (small ? 9.5 : 10.5) + "px " + CARD.UI;
  x.textAlign = "right";
  if (won) ticked(x, small ? mid : right - 8.5, cy, small ? 7.5 : 8.5);
  else if (wait) { x.font = "800 " + (small ? 12.5 : 14.5) + "px " + CARD.NUM; x.fillStyle = "#9aa7c0"; x.fillText(row.t || "", right, cy + (small ? 10.5 : 5)); }
  else {
    // (two across: his chance is up beside his name, so the name has the room)
    x.font = "800 " + (small ? 14.5 : 19) + "px " + CARD.NUM;
    if (row.c) { x.fillStyle = "#fff"; x.fillText(row.c, right, cy + (small ? 12 : pc ? 1 : 6)); }
    if (pc) { if (row.c || small) x.font = UIB; x.fillStyle = ink(hue(row.p / 100)); x.fillText(pc, right, cy + (small ? -3 : row.c ? 13.5 : 6.5)); }
  }
  x.textAlign = "left";
  const bw = right - side - tx, ty = cy - 3, nf = "700 " + (small ? 11 : 13) + "px " + CARD.UI, bf = "500 " + (small ? 9.5 : 11.5) + "px " + CARD.UI, bet = small ? row.v || "" : row.b || "";
  x.font = UIB; const nameW = !small ? bw : won ? bw : right - tx - (pc ? x.measureText(pc).width + 5 : 0);
  x.font = bf; const need = bet ? Math.min(nameW * .55, x.measureText(bet).width) + (small ? 3 : 4) : 0;
  x.font = nf; x.fillStyle = wait ? "#c3cde0" : "#fff"; const n = fitTo(x, small && row.w || row.n || "", nameW - need); x.fillText(n, tx, ty); const nw = x.measureText(n).width + (small ? 3 : 4);
  if (bet && nameW - nw > 12) { x.font = bf; x.fillStyle = "#9aa7c0"; x.fillText(fitTo(x, bet, nameW - nw), tx + nw, ty); }
  legBar(x, tx, cy + (small ? 4 : 5.5), bw, small ? 6 : 7.5, row);
}
// one bet on its own gets the whole card
function oneLeg(x, X, Y, W, row, pic){
  const r = 23, tx = X + 2 * r + 13, right = X + W; legFace(x, X + r + 1, Y + r + 2, r, row, pic);
  x.textAlign = "right"; let side = 0;
  if (row.s === "won") { ticked(x, right - 14, Y + 19, 14); side = 34; }
  else if (row.c) { x.font = "800 34px " + CARD.NUM; x.fillStyle = "#fff"; x.fillText(row.c, right, Y + 32); side = x.measureText(row.c).width + 10; }
  else if (row.t) { x.font = "800 20px " + CARD.NUM; x.fillStyle = "#9aa7c0"; x.fillText(row.t, right, Y + 28); side = x.measureText(row.t).width + 10; }
  else if (row.p != null) { x.font = "800 34px " + CARD.NUM; x.fillStyle = ink(hue(row.p / 100)); x.fillText(row.p + "%", right, Y + 32); side = x.measureText(row.p + "%").width + 10; }
  x.textAlign = "left"; x.font = "700 17px " + CARD.UI; x.fillStyle = "#fff"; x.fillText(fitTo(x, row.n, right - side - tx), tx, Y + 18);
  x.font = "500 12.5px " + CARD.UI; x.fillStyle = "#9aa7c0"; x.fillText(fitTo(x, row.b, right - side - tx), tx, Y + 35);
  legBar(x, X, Y + 58, W, 11, row);
  if (row.s === "live" && row.c && row.p != null) { x.font = "700 12.5px " + CARD.UI; x.fillStyle = ink(hue(row.p / 100)); x.fillText(row.p + "% to land", X + 1, Y + 89); }
  if (row.d) { x.textAlign = "right"; x.font = "500 12px " + CARD.UI; x.fillStyle = "#9aa7c0"; x.fillText(fitTo(x, row.d, W * .62), right, Y + 89); x.textAlign = "left"; }
  return 97;
}
// a piece for each leg, the landed ones first
function legPieces(x, X, Y, w, h, rows){
  const n = rows.length, gap = n > 8 ? 2.5 : 4, pw = (w - gap * (n - 1)) / n, at = {won: 0, live: 1, wait: 2};
  rows.slice().sort((a, b) => at[a.s] - at[b.s] || b.a - a.a).forEach((r, i) => {
    const px = X + i * (pw + gap), v = r.s === "won" ? 1 : r.s === "live" ? Math.max(.06, r.a / 100) : 0;
    pill(x, px, Y, pw, h, h / 2); x.fillStyle = "rgba(148,170,210,.2)"; x.fill();
    if (v) { const c = r.s === "won" ? DONE : hue(v); x.save(); x.shadowColor = ink(c, .7); x.shadowBlur = 5 * x.k; pill(x, px, Y, Math.max(h, pw * v), h, h / 2); x.fillStyle = ink(c); x.fill(); x.restore(); }
  });
}
function cardHead(x, X, Y, W, d, s){
  x.font = "800 " + s + "px " + CARD.NUM; x.textAlign = "right"; let rw = 0;
  if (d.r) { x.fillStyle = "#ffb067"; x.fillText(d.r, X + W, Y + s * .78); rw = x.measureText(d.r).width + 10; }
  x.textAlign = "left"; x.fillStyle = "#fff"; x.fillText(fitTo(x, d.t, W - rw), X, Y + s * .78);
}
// d: the card's words and rows; o: {w: its width, most: the tallest it can be, head: false for just the legs, k: pixels to a point, pics: photos by leg}
function drawCard(cv, d, o){
  const W = o.w || 312, k = o.k || 3.5, most = o.most || 246, pad = 11, all = d.rows, one = all.length === 1, bare = o.head === false;
  const top = one ? 14 : bare ? 7 : d.s ? 56 : 43, foot = d.m ? 17 : 6;
  // one under another while there's 34 points for each, or two across
  const two = !one && (most - top - foot) / all.length < 34, lines = two ? Math.ceil(all.length / 2) : all.length;
  const fit = two ? Math.max(1, Math.min(lines, Math.floor((most - top - foot) / 30))) : lines, rh = Math.min(two ? 34 : 40, (most - top - foot) / fit);
  const rows = all.slice(0, two ? fit * 2 : fit), H = one ? top + 97 : top + fit * rh + foot;
  cv.width = Math.round(W * k); cv.height = Math.round(H * k); const x = cv.getContext("2d"); x.k = k; x.scale(k, k);
  backing(x, W, H, 16);
  if (one) { oneLeg(x, pad + 2, top, W - 2 * pad - 4, all[0], (o.pics || {})[0]); return H; }
  if (!bare){ cardHead(x, pad + 1, 9, W - 2 * pad - 2, d, 23); if (d.s) { x.font = "500 11px " + CARD.UI; x.fillStyle = "#9aa7c0"; x.fillText(fitTo(x, d.s, W - 2 * pad), pad + 1, 39.5); } legPieces(x, pad, d.s ? 46 : 33.5, W - 2 * pad, 5, all); }
  const cw = two ? (W - 2 * pad - 12) / 2 : W - 2 * pad, side = sideWidth(x, rows, two);
  rows.forEach((r, i) => legRow(x, pad + (two ? i % 2 : 0) * (cw + 12), top + (two ? Math.floor(i / 2) : i) * rh, cw, rh, r, (o.pics || {})[i], two, side));
  if (d.m) { x.font = "600 10.5px " + CARD.UI; x.fillStyle = "#8d9ab2"; x.fillText(fitTo(x, d.m, W - 2 * pad), pad + 1, H - 7.5); }
  return H;
}
