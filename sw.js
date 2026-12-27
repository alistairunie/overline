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

// 8.6.44: two things the page leaves here for this worker, and one this worker leaves for the page. His quiet hours: an Elite pick that comes in them makes no sound (the
// alerts function that's out doesn't know about them; the one that does doesn't send it at all). And which "Tell me when" bets he's been told about while the page was shut.
const kept = async k => { try{ const c = await caches.open("overline-set"), r = await c.match("/" + k); return r ? await r.json() : null; }catch(e){ return null; } };
const keep = async (k, v) => { try{ const c = await caches.open("overline-set"); await c.put("/" + k, new Response(JSON.stringify(v))); }catch(e){} };
function inside(q, d){
  const mins = s => { const x = /^(\d{1,2}):(\d{2})$/.exec(String(s || "")); return x ? +x[1] * 60 + +x[2] : -1; };
  const a = q && q.on ? mins(q.from || "23:00") : -1, b = q && q.on ? mins(q.to || "06:00") : -1, n = d.getHours() * 60 + d.getMinutes();
  return a >= 0 && b >= 0 && a !== b && (a < b ? n >= a && n < b : n >= a || n < b);
}

async function show(m){
  if (m.kind === "liveoff") return takeDown();
  // the live one brings its legs in pieces, for the card, where an alert has its game
  const live = m.kind === LIVE, tag = m.tag || "", card = m.game && typeof m.game === "object" ? m.game : null;
  // a slip that has landed or lost says so itself, with every leg on it
  if (tag.startsWith("slip|") && (m.kind === "hit" || m.kind === "bust")) await takeDown();
  const o = {body: m.body || "", tag: tag || undefined, renotify: !!tag && !live, icon: "icon-192.png", badge: "badge-96.png", data: {game: card ? null : m.game || null, live}};
  if (m.kind === "elite" && inside(await kept("quiet"), new Date())) { o.silent = true; o.renotify = false; }
  if (tag.startsWith("watch|")) {
    const t = {id: tag.slice(6), at: Date.now(), hp: +((/ is \$(\d+(?:\.\d+)?)$/.exec(m.title || "") || [])[1] || 0) || null};
    await keep("told", ((await kept("told")) || []).filter(x => x.id !== t.id && t.at - x.at < 6048e5).concat(t));
    for (const c of await self.clients.matchAll({type: "window", includeUncontrolled: true})) c.postMessage({told: true});
  }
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

/* ---------- the bet's legs, drawn ---------- */
// An alert from a website can hold words and one picture, so on Android this is the picture: what the app's own note has on it (Notifications.open and one, android/res/layout/note_*.xml),
// the same way round and in the same plain style. A leg to a line: the ones going have a thin bar that goes from orange to gold to green as it fills, the landed ones a tick.
// A change to one goes in both. Sizes are in points of a picture 312 wide, and Android leaves 188 of those down before it cuts the bottom off.
async function picture(d){
  if (typeof OffscreenCanvas === "undefined") return "";
  const cv = new OffscreenCanvas(1, 1); drawLegs(cv, d, 312, 188, 3);
  let b = await cv.convertToBlob({type: "image/webp", quality: .95}); if (b.type !== "image/webp") b = await cv.convertToBlob({type: "image/png"});
  const a = new Uint8Array(await b.arrayBuffer()); let s = ""; for (let i = 0; i < a.length; i += 8192) s += String.fromCharCode.apply(null, a.subarray(i, i + 8192));
  return "data:" + b.type + ";base64," + btoa(s);
}
// the phone's own type, white and a fainter white
const UI = "system-ui,Roboto,sans-serif", INK = "rgba(255,255,255,.93)", FAINT = "rgba(255,255,255,.62)", BACK = "#161b24", TRACK = "rgba(135,146,168,.26)", GREEN = "rgb(54,179,126)";
// orange, gold, green: how far along a leg is
const HUES = [[0, 232, 98, 58], [.45, 240, 146, 58], [.8, 232, 182, 80], [1, 54, 179, 126]];
function hue(v){
  v = Math.max(0, Math.min(1, v));
  for (let i = 1; i < HUES.length; i++) if (v <= HUES[i][0]) { const a = HUES[i - 1], b = HUES[i], t = (v - a[0]) / (b[0] - a[0]); return "rgb(" + [1, 2, 3].map(k => Math.round(a[k] + (b[k] - a[k]) * t)).join(",") + ")"; }
  return GREEN;
}
function pill(x, X, Y, w, h){ const r = Math.min(h, w) / 2; x.beginPath(); x.moveTo(X + r, Y); x.arcTo(X + w, Y, X + w, Y + h, r); x.arcTo(X + w, Y + h, X, Y + h, r); x.arcTo(X, Y + h, X, Y, r); x.arcTo(X, Y, X + w, Y, r); x.closePath(); x.fill(); }
function bar(x, X, Y, w, h, at){ x.fillStyle = TRACK; pill(x, X, Y, w, h); if (at > 0) { x.fillStyle = hue(at); pill(x, X, Y, Math.max(h, w * Math.min(1, at)), h); } }
function tick(x, X, Y, s){ x.beginPath(); x.moveTo(X + .2 * s, Y + .54 * s); x.lineTo(X + .41 * s, Y + .74 * s); x.lineTo(X + .81 * s, Y + .29 * s); x.strokeStyle = GREEN; x.lineWidth = .12 * s; x.lineCap = x.lineJoin = "round"; x.stroke(); }
function fitTo(x, t, w){ t = String(t || ""); if (x.measureText(t).width <= w) return t; while (t.length > 1 && x.measureText(t + "\u2026").width > w) t = t.slice(0, -1); return t.trimEnd() + "\u2026"; }
// a leg in as few words as say it (Notifications.brief and few): "Tatum 3/10 reb", "Harper 12+ reb"; count: with what he has so far
function few(r, count){
  const c = count ? r.c || "" : "", b = r.b || "", v = (r.v || "").toLowerCase(), i = b.indexOf("+ ");
  return !v ? "" : c.includes("/") ? c + " " + v : i > 0 && i < 6 ? b.slice(0, i + 1) + " " + v : /^under \S/.test(b) ? "under " + b.split(" ")[1] + " " + v : b;
}
const brief = r => ((r.w || r.n || "") + " " + few(r, r.s === "live")).trim();
// the bet beside his name: all of it where there's room, or "35+ pra"
const beside = (x, r, w) => { const f = few(r, false); return fitTo(x, f && x.measureText(r.b || "").width > w ? f : r.b, w); };
function drawLegs(cv, d, W, most, k){
  const x = cv.getContext("2d"), P = 14, w = W - 2 * P, R = W - P, type = (px, weight) => { x.font = weight + " " + px + "px " + UI; }, all = d.rows;
  const say = (t, X, Y, colour, end) => { x.fillStyle = colour; x.textAlign = end ? "right" : "left"; x.fillText(t, X, Y); };
  const start = H => { cv.width = Math.round(W * k); cv.height = Math.round(H * k); x.scale(k, k); x.fillStyle = BACK; x.fillRect(0, 0, W, H); };
  if (all.length === 1) {
    const r = all[0], won = r.s === "won", pc = r.p != null ? r.p + "%" : "", big = won ? "" : r.c || r.t || pc;
    const to = won ? "Landed" : r.c && pc ? pc + " to land" : "", foot = to || r.d ? 22 : 0;
    start(85 + foot + (d.m ? 21 : 0)); type(r.c ? 25 : 16, 600); const side = won ? 30 : big ? x.measureText(big).width + 12 : 0;
    if (won) tick(x, R - 24, P + 4, 24); else if (big) say(big, R, P + (r.c ? 28 : 25), INK, true);
    type(16, 600); say(fitTo(x, r.n, w - side), P, P + 15, INK); type(13, 400); say(fitTo(x, r.b, w - side), P, P + 34, FAINT);
    bar(x, P, P + 47, w, 4, won ? 1 : (r.a || 0) / 100);
    type(13, 600); say(to, P, P + 71, INK); const tw = to ? x.measureText(to).width + 12 : 0;
    type(13, 400); if (r.d) say(fitTo(x, r.d, w - tw), to ? R : P, P + 71, FAINT, !!to);
    if (d.m) { type(12.5, 400); say(fitTo(x, d.m, w), P, P + 71 + foot, FAINT); }
    return;
  }
  // too many for a line each: the landed ones share one, then the ones to come, then what else is going isn't said, and only then do some of the ones going share one too
  const live = all.filter(r => r.s === "live"), won = all.filter(r => r.s === "won"), wait = all.filter(r => r.s === "wait"), GOING = 35, LINE = 25, ROW = 15;
  const lines = t => { type(12.5, 400); const out = []; let l = ""; for (const p of t.split(/(?<=,) /)) { const n = l ? l + " " + p : p; if (l && x.measureText(n).width > w) { out.push(l); l = p; } else l = n; } out.push(l); return out.length > 2 ? [out[0], fitTo(x, out.slice(1).join(" "), w)] : out; };
  const share = (what, rows) => rows.length ? lines(what + rows.map(brief).join(", ")) : [], tall = l => l.length ? 10 + ROW * l.length : 0;
  let up = live.length, wonIn = false, waitIn = false, more = d.m || "", parts, H;
  for (;;) {
    parts = [share("Also going: ", live.slice(up)), waitIn ? share("To come: ", wait) : [], wonIn ? share("Landed: ", won) : [], more ? lines(more).slice(0, 1) : []];
    H = 2 * P - 11 + up * GOING + (wonIn ? 0 : won.length * LINE) + (waitIn ? 0 : wait.length * LINE) + parts.reduce((n, l) => n + tall(l), 0);
    if (H <= most) break;
    if (!wonIn && won.length > 1) wonIn = true; else if (!waitIn && wait.length > 1) waitIn = true; else if (more) more = ""; else if (up > 1) up--; else break;
  }
  start(H); let y = P - 11;
  for (const r of all) {
    const i = live.indexOf(r), going = i >= 0; if (going ? i >= up : r.s === "won" ? wonIn : waitIn) continue;
    const ty = y + 22, pc = r.p != null ? r.p + "%" : ""; let end = R;
    if (r.s === "won") { tick(x, R - 15, y + 9, 16); end = R - 24; }
    else if (going) {
      type(13.5, 600); const c = r.c || pc; say(c, R, ty, INK, true); end = R - Math.max(44, x.measureText(c).width) - 6;
      if (r.c && pc) { type(12.5, 400); say(pc, end, ty, FAINT, true); end -= x.measureText(pc).width + 8; }
    } else if (r.t) { type(12.5, 400); say(r.t, R, ty, FAINT, true); end = R - x.measureText(r.t).width - 8; }
    type(13.5, going ? 600 : 500); const n = fitTo(x, r.n, end - P), nw = x.measureText(n).width + 6; say(n, P, ty, going ? INK : "rgba(255,255,255,.7)");
    type(12.5, 400); if (r.b && end - P - nw > 14) say(beside(x, r, end - P - nw), P + nw, ty, FAINT);
    if (going) bar(x, P, y + 29, w, 3, (r.a || 0) / 100);
    y += going ? GOING : LINE;
  }
  type(12.5, 400);
  for (const l of parts) if (l.length) { l.forEach((t, i) => say(t, P, y + 20 + i * ROW, FAINT)); y += tall(l); }
}
