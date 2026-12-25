#!/usr/bin/env node
// Keeps accuracy.json: how close the projections land, a day at a time, for the app's accuracy page.
//
//   node run.js SITE-FOLDER STORE-FOLDER          adds the finished days (the job runs this once a day)
//   node run.js build days.json accuracy.json     makes the file from a season worked out beforehand
//
// The site's own engine does the sums (/api/accuracy/day), so a projection is marked by the code that made it. It runs here
// in Node with a stand-in for the browser. Only GETs to ESPN and to overlinestats.com go out, each under its own name; anything
// else the engine might ask for is refused. The engine's saved games stay in STORE-FOLDER between runs, so a day is read once.
//
// accuracy.json: {v, to, lg: {league: {from, to, g, base, days: {yyyymmdd: {g, r}}}}}. r is {stat: twelve sums} (the engine's
// Proj.accAdd says what each is), with "~" for Overline's chance (ten bands of {how many, said, landed}, Proj.accChance) and "~b"
// for the lines where it was three points or more off the bookies' ({how many, theirs, ours, landed}, over theirs then under). Days more than 35 old are added into base, so the file stays small. A league that hasn't
// played for two months starts again with its new season; the internationals go by the calendar year.
'use strict';
const fs = require('fs');
const path = require('path');

const KEEP = 35, GAP = 60;
// how many days back each league is asked for again (a result can come in late, and Cricsheet's take a few days)
const LEAGUES = { nba: 2, wnba: 2, nbl: 2, nfl: 2, nhl: 2, 'eng.1': 2, 'esp.1': 2, 'ita.1': 2, 'ger.1': 2, 'fra.1': 2, 'aus.1': 2,
  afl: 3, nrl: 3, nrlw: 3, rlint: 3, rugby: 3, superrugby: 3, bbl: 10, test: 12, odi: 10, t20i: 10 };
// the months a league is off, so its empty days aren't asked for all winter
const OFF = { wnba: [11, 12, 1, 2, 3, 4], nfl: [3, 4, 5, 6, 7, 8], superrugby: [1, 8, 9, 10, 11, 12] };
const BY_YEAR = ['rugby', 'rlint', 'test', 'odi', 't20i'];

const at = (d) => Date.UTC(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6));
const key = (t) => new Date(t).toISOString().slice(0, 10).replace(/-/g, '');
const plus = (d, n) => key(at(d) + n * 864e5);
const round = (x) => Math.round(x * 100) / 100;

// one finished day into a league
function put(L, league, day, one) {
  const fresh = L.to && (BY_YEAR.includes(league) ? day.slice(0, 4) > L.to.slice(0, 4) : at(day) - at(L.to) > GAP * 864e5);
  if (!L.to || fresh) Object.assign(L, { from: day, to: day, g: 0, base: {}, days: {} });
  L.days[day] = one;
  if (day < L.from) L.from = day;
  if (day > L.to) L.to = day;
}
// the old days into the base, as of the file's last day
function fold(L, last) {
  for (const day of Object.keys(L.days).sort()) {
    if (at(last) - at(day) <= KEEP * 864e5) continue;
    L.g += L.days[day].g;
    for (const [stat, v] of Object.entries(L.days[day].r)) {
      const b = L.base[stat] || (L.base[stat] = new Array(v.length).fill(0));
      v.forEach((x, i) => { b[i] = round(b[i] + x); });
    }
    delete L.days[day];
  }
}
function save(file, F) {
  const lg = {};
  for (const league of Object.keys(LEAGUES)) {
    const L = F.lg[league];
    if (!L || !L.to) continue;
    fold(L, F.to);
    const days = {};
    Object.keys(L.days).sort().forEach((d) => { days[d] = L.days[d]; });
    lg[league] = { from: L.from, to: L.to, g: L.g, base: L.base, days };
  }
  fs.writeFileSync(file, JSON.stringify({ v: 1, to: F.to, lg }));
}
const blank = () => ({ from: '', to: '', g: 0, base: {}, days: {} });

if (process.argv[2] === 'build') {
  const D = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')), F = { to: '', lg: {} };
  for (const [league, days] of Object.entries(D)) {
    const L = F.lg[league] = blank();
    for (const day of Object.keys(days).sort()) { put(L, league, day, days[day]); if (day > F.to) F.to = day; }
  }
  save(process.argv[4], F);
  console.log(process.argv[4], fs.statSync(process.argv[4]).size, 'bytes, to', F.to);
  process.exit(0);
}

const SITE = path.resolve(process.argv[2]), STORE = path.resolve(process.argv[3]), FILE = path.join(SITE, 'accuracy.json');
const F = JSON.parse(fs.readFileSync(FILE, 'utf8'));
const VERSION = JSON.parse(fs.readFileSync(path.join(SITE, 'version.json'), 'utf8')).version || '8';

// ---- the browser's part
fs.mkdirSync(STORE, { recursive: true });
const kept = path.join(STORE, 'store.json');
let store = new Map();
try { store = new Map(Object.entries(JSON.parse(fs.readFileSync(kept, 'utf8')))); } catch (e) { /* the first run */ }
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => { store.set(k, String(v)); }, removeItem: (k) => { store.delete(k); },
  key: (i) => Array.from(store.keys())[i] ?? null, get length() { return store.size; }, clear: () => store.clear(),
};
globalThis.window = globalThis;
let asked = 0, failed = 0, busy = 0;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function answer(method, url) {
  let host = '';
  try { host = new URL(url).hostname; } catch (e) { return { status: 0 }; }
  const espn = /(^|\.)espn\.com$/.test(host);
  if (method !== 'GET' || !(espn || host === 'overlinestats.com')) return { status: 0 };
  // the site's own files are the ones here
  if (host === 'overlinestats.com') {
    const f = path.join(SITE, path.normalize(new URL(url).pathname));
    if (f.startsWith(SITE + path.sep) && fs.existsSync(f)) return { status: 200, body: fs.readFileSync(f, 'utf8') };
    return { status: 404, body: '' };
  }
  while (busy >= 4) await wait(40);
  busy++;
  try {
    asked++;
    const r = await fetch(url, { headers: { 'User-Agent': 'LivePropTracker/4.2.1 (personal use)', Accept: 'application/json' }, signal: AbortSignal.timeout(20000) });
    if (r.status === 429) { console.log('ESPN said to slow down: stopping here'); finish(1); }
    return { status: r.status, body: await r.text() };
  } catch (e) {
    failed++;
    return { status: 0 };
  } finally { busy--; }
}
globalThis.XMLHttpRequest = class {
  constructor() { this.status = 0; this.responseText = ''; }
  open(method, url) { this.m = method; this.u = url; }
  setRequestHeader() {}
  getAllResponseHeaders() { return ''; }
  send() {
    answer(this.m, this.u).then((r) => setTimeout(() => {
      this.status = r.status;
      if (!r.status) { if (this.onerror) this.onerror(); return; }
      this.responseText = r.body || '';
      if (this.onload) this.onload();
    }, 0));
  }
};
const pending = new Map();
let n = 0, ready;
const up = new Promise((r) => { ready = r; });
window.__engineReady = () => ready();
window.__bridgeDone = (id, json) => { const p = pending.get(id); if (p) { pending.delete(id); p(json); } };
window.__ptAlert = () => {};
const ask = (p) => Promise.race([new Promise((r) => { const id = 'c' + n++; pending.set(id, r); window.__engineCall(id, 'GET', p, null); }), wait(180000).then(() => null)]);

// The matchup copies (dvp/LEAGUE.json, what a first visit and a new phone start from) are the same thing as the engine's saved games, so they're kept up from
// here: they were only made again with a release, and everybody read the days since for themselves, eight box scores of 430 KB for each NBA night. Only a
// copy with a newer game in it replaces the site's.
function copies(mine) {
  const newest = (d) => (d.games || []).reduce((m, g) => (String(g.d || '') > m ? String(g.d) : m), '');
  for (const [k, v] of Object.entries(mine)) {
    const lg = (k.match(/\.dvp\.([a-z0-9.]+?)(\.json)?$/) || [])[1], f = path.join(SITE, 'dvp', lg + '.json');
    if (!lg || !fs.existsSync(f)) continue;
    let now, was;
    try { now = JSON.parse(v); was = JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) { continue; }
    if (now.v !== was.v || now.cols !== was.cols || !(now.games || []).length || newest(now) <= newest(was) || now.games.length < was.games.length * 0.6) continue;
    fs.writeFileSync(f, v);
    console.log('dvp/' + lg + '.json: ' + was.games.length + ' games to ' + newest(was) + ', now ' + now.games.length + ' to ' + newest(now));
  }
}

function finish(code) {
  save(FILE, F);
  // (only the games the matchups go by: nothing else the engine keeps is wanted here)
  const mine = {};
  for (const [k, v] of store) if (k.includes('.dvp.')) mine[k] = v;
  fs.writeFileSync(kept, JSON.stringify(mine));
  copies(mine);
  console.log(asked + ' read from ESPN, ' + failed + ' failed. ' + FILE + ' ' + fs.statSync(FILE).size + ' bytes, to ' + F.to);
  process.exit(code);
}

(async () => {
  require(path.join(SITE, 'engine.js')).main([]);
  await Promise.race([up, wait(20000).then(() => { throw new Error('the engine never started'); })]);
  // the last day that's over everywhere: yesterday in New York (the engine's days are five hours behind UTC's)
  const last = plus(key(Date.now() - 5 * 36e5), -1);
  for (const [league, back] of Object.entries(LEAGUES)) {
    if ((OFF[league] || []).includes(+last.slice(4, 6))) continue;
    const L = F.lg[league] || (F.lg[league] = blank());
    const from = L.to && at(last) - at(L.to) < KEEP * 864e5 ? plus(L.to, 1 - back) : plus(last, L.to ? 1 - KEEP : -back);
    let games = 0, days = 0, why = '';
    const t0 = Date.now(), n0 = asked, until = t0 + 6 * 60e3;
    for (let day = from; day <= last; day = plus(day, 1)) {
      let r = null;
      for (;;) {
        try { r = JSON.parse(await ask('/api/accuracy/day?league=' + league + '&day=' + day)); } catch (e) { r = null; }
        if (!r || !r.reading || Date.now() > until) break;
        await wait(1500);
      }
      // (a league with too few games to go by, or one that couldn't be read: nothing's changed)
      if (!r || !r.ok || r.reading) { why = ' (stopped at ' + day + ': ' + (!r ? 'no answer' : r.reading ? r.done + ' of ' + r.total + ' read' : 'not a league it does') + ')'; break; }
      // (a day it already has is only done again when there are more games in it now: a result that came in late. The engine
      // lets go of the oldest games as the days pass, so the first time a day is asked for is the truest)
      const had = L.days[day];
      if (r.games && Object.keys(r.r).length && !(had && had.g >= r.games)) { put(L, league, day, { g: r.games, r: r.r }); games += r.games; days++; }
    }
    console.log(league + ': ' + days + ' days, ' + games + ' games, ' + (asked - n0) + ' read, ' + Math.round((Date.now() - t0) / 1000) + ' s' + why);
  }
  if (last > F.to) F.to = last;
  finish(0);
})().catch((e) => { console.error(e); process.exit(1); });
