// Mon Roster : relais de notifications (Cloudflare Workers, offre gratuite).
// Reçoit les évènements de l'appli (Salon, demandes d'avis, 7★, rangs, trophées,
// nouvelle version) et envoie des notifications Web Push aux autres joueurs de la famille.
// Installation : voir relais/INSTALLATION.md. Lien nécessaire : un espace KV nommé « KV ».
// Tâche planifiée conseillée : */10 * * * * (envoie ce qui attendait la fin des heures calmes).

const PROJECT = 'mon-roster';                       // projet Firebase de la version famille
const ORIGINS = ['https://y884kzdzdt-byte.github.io'];
const SUBJECT = 'https://y884kzdzdt-byte.github.io/mon-roster/';
const TYPES = ['salon', 'avis', 'ros7', 'rang', 'tro', 'ver'];
const DEF = { salon: 1, avis: 1, ros7: 1, rang: 1, tro: 0, ver: 1, q: 0, qf: 22, qt: 8, qs: 0 };

const te = new TextEncoder();
const b64u = b => { let s = ''; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '') };
const unb64u = s => { s = String(s).replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; const r = atob(s), o = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) o[i] = r.charCodeAt(i); return o };
const cat = (...a) => { const n = a.reduce((s, x) => s + x.length, 0), o = new Uint8Array(n); let i = 0; for (const x of a) { o.set(x, i); i += x.length } return o };
const cut = (s, n) => { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s };
const S = crypto.subtle;

/* ---------- jeton Firebase : qui envoie ? ---------- */
let JWKS = null, JWKS_AT = 0;
async function verifyToken(req) {
  const h = req.headers.get('Authorization') || '', t = h.startsWith('Bearer ') ? h.slice(7) : '';
  const p = t.split('.'); if (p.length !== 3) return null;
  let head, body; try { head = JSON.parse(new TextDecoder().decode(unb64u(p[0]))); body = JSON.parse(new TextDecoder().decode(unb64u(p[1]))) } catch (e) { return null }
  if (head.alg !== 'RS256') return null;
  if (!JWKS || Date.now() - JWKS_AT > 3600e3) {
    const r = await fetch('https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com');
    if (!r.ok) return null; JWKS = (await r.json()).keys || []; JWKS_AT = Date.now();
  }
  const k = JWKS.find(x => x.kid === head.kid); if (!k) { JWKS = null; return null }
  const key = await S.importKey('jwk', k, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  if (!await S.verify('RSASSA-PKCS1-v1_5', key, unb64u(p[2]), te.encode(p[0] + '.' + p[1]))) return null;
  const now = Date.now() / 1000;
  if (body.aud !== PROJECT || body.iss !== 'https://securetoken.google.com/' + PROJECT) return null;
  if (!(body.exp > now) || body.iat > now + 300 || !body.sub) return null;
  return String(body.sub);
}

/* ---------- clés VAPID : créées au premier appel, gardées dans KV ---------- */
async function vapid(env) {
  let v = await env.KV.get('vapid', 'json');
  if (!v) {
    const kp = await S.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    v = { pub: b64u(await S.exportKey('raw', kp.publicKey)), jwk: await S.exportKey('jwk', kp.privateKey) };
    await env.KV.put('vapid', JSON.stringify(v));
  }
  return v;
}
async function vapidHeader(v, endpoint) {
  const aud = new URL(endpoint).origin, enc = o => b64u(te.encode(JSON.stringify(o)));
  const un = enc({ typ: 'JWT', alg: 'ES256' }) + '.' + enc({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: SUBJECT });
  const key = await S.importKey('jwk', v.jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const sig = await S.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, te.encode(un));
  return `vapid t=${un}.${b64u(sig)}, k=${v.pub}`;
}

/* ---------- chiffrement du message (RFC 8291, aes128gcm) ---------- */
async function hmac(key, data) { const k = await S.importKey('raw', key, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']); return new Uint8Array(await S.sign('HMAC', k, data)) }
export async function encrypt(sub, text) {
  const ua = unb64u(sub.keys.p256dh), auth = unb64u(sub.keys.auth);
  const eph = await S.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const as = new Uint8Array(await S.exportKey('raw', eph.publicKey));
  const uaKey = await S.importKey('raw', ua, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const shared = new Uint8Array(await S.deriveBits({ name: 'ECDH', public: uaKey }, eph.privateKey, 256));
  const prkKey = await hmac(auth, shared);
  const ikm = await hmac(prkKey, cat(te.encode('WebPush: info\0'), ua, as, new Uint8Array([1])));
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const prk = await hmac(salt, ikm);
  const cek = (await hmac(prk, cat(te.encode('Content-Encoding: aes128gcm\0'), new Uint8Array([1])))).slice(0, 16);
  const nonce = (await hmac(prk, cat(te.encode('Content-Encoding: nonce\0'), new Uint8Array([1])))).slice(0, 12);
  const k = await S.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await S.encrypt({ name: 'AES-GCM', iv: nonce }, k, cat(te.encode(text), new Uint8Array([2]))));
  return cat(salt, new Uint8Array([0, 0, 16, 0, 65]), as, ct);
}

/* ---------- envoi à un joueur (tous ses appareils) ---------- */
async function sendTo(env, uid, u, msg) {
  const v = await vapid(env), keep = []; let changed = false, sent = 0;
  for (const sub of u.subs || []) {
    try {
      const r = await fetch(sub.endpoint, { method: 'POST', body: await encrypt(sub, JSON.stringify(msg)), headers: {
        'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '172800', Urgency: msg.tag === 'salon' || msg.tag === 'avis' ? 'high' : 'normal',
        Authorization: await vapidHeader(v, sub.endpoint) } });
      if (r.status === 404 || r.status === 410) { changed = true; continue }   // abonnement périmé
      if (r.ok) sent++;
    } catch (e) { }
    keep.push(sub);
  }
  if (changed) { u.subs = keep; await env.KV.put('u:' + uid, JSON.stringify(u)) }
  return sent;
}

/* ---------- heures calmes ---------- */
function localHour(tz) {
  try { const f = new Intl.DateTimeFormat('en-GB', { timeZone: tz || 'Europe/Paris', hour: 'numeric', hourCycle: 'h23' }); return +f.format(new Date()) % 24 } catch (e) { return new Date().getUTCHours() }
}
function quiet(u, hour = localHour(u.tz)) {
  const p = u.prefs || DEF; if (!p.q) return false; const f = +p.qf | 0, t = +p.qt | 0;
  return f === t ? false : f < t ? hour >= f && hour < t : hour >= f || hour < t;
}

/* ---------- textes des notifications ---------- */
const list = (L, n = 3) => L.length <= n ? L.join(', ') : L.slice(0, n).join(', ') + ` et ${L.length - n} autre${L.length - n > 1 ? 's' : ''}`;
function build(ev, name, fromUid) {
  name = cut(name || 'L’autre joueur', 30);
  switch (ev.t) {
    case 'salon': return { tag: 'salon', title: `💬 ${name}`, body: cut(ev.x || 'Nouveau message dans le Salon', 140), url: '?n=salon' };
    case 'avis': return { tag: 'avis', title: `👀 ${name} demande ton avis`, body: ev.n ? `Sur l’équipe « ${cut(ev.n, 40)} »` : 'Sur une de ses équipes', url: '?n=avis' };
    case 'ros7': { const L = (ev.L || []).map(x => cut(x, 40)).filter(Boolean); if (!L.length) return null;
      return { tag: 'ros7', title: L.length === 1 ? `⭐ Nouveau 7★ chez ${name}` : `⭐ ${L.length} nouveaux 7★ chez ${name}`, body: L.length === 1 ? `${L[0]} rejoint son roster.` : list(L) + '.', url: '?n=voir&u=' + encodeURIComponent(fromUid) } }
    case 'rang': { const L = (ev.L || []).filter(x => Array.isArray(x) && x[0]).map(([c, w]) => `${cut(c, 40)} ${cut(w, 20)}`); if (!L.length) return null;
      return { tag: 'rang', title: `📈 ${name} fait monter ses champions`, body: list(L, 2) + '.', url: '?n=voir&u=' + encodeURIComponent(fromUid) } }
    case 'tro': { const L = (ev.L || []).filter(x => Array.isArray(x) && x[0]).map(([n, t]) => `${cut(n, 30)} · ${cut(t, 12)}`); if (!L.length) return null;
      return { tag: 'tro', title: `🏆 Trophée pour ${name}`, body: list(L, 2), url: '?n=voir&u=' + encodeURIComponent(fromUid) } }
    case 'ver': return { tag: 'ver', title: `🔄 Mon Roster ${cut(ev.v, 10)} est disponible`, body: cut(ev.x || 'Ouvre l’appli pour découvrir les nouveautés.', 140), url: '?n=news' };
  }
  return null;
}
const QN = { salon: ['message du Salon', 'messages du Salon'], avis: ['demande d’avis', 'demandes d’avis'], ros7: ['nouveau 7★', 'nouveaux 7★'], rang: ['montée', 'montées'], tro: ['trophée', 'trophées'], ver: ['nouvelle version', 'nouvelles versions'] };
function summary(q) {
  if (q.length === 1) return q[0];
  const c = {}; for (const m of q) c[m.tag] = (c[m.tag] || 0) + (m.n || 1);
  const parts = TYPES.filter(t => c[t]).map(t => `${c[t]} ${QN[t][c[t] > 1 ? 1 : 0]}`);
  const only = Object.keys(c).length === 1 ? q[q.length - 1].url : './';
  return { tag: 'nuit', title: '🌙 Pendant les heures calmes', body: parts.join(' · '), url: only };
}

/* ---------- distribution ---------- */
async function users(env) {
  const out = []; let cursor;
  do { const r = await env.KV.list({ prefix: 'u:', cursor }); for (const k of r.keys) { const u = await env.KV.get(k.name, 'json'); if (u) out.push([k.name.slice(2), u]) } cursor = r.list_complete ? null : r.cursor } while (cursor);
  return out;
}
async function deliver(env, uid, u, msg) {
  const p = Object.assign({}, DEF, u.prefs || {});
  if (!p[msg.tag]) return 'off';
  if (quiet(u) && !(msg.tag === 'salon' && p.qs)) {
    const q = (await env.KV.get('q:' + uid, 'json')) || []; q.push(Object.assign({ n: msg.n || 1 }, msg)); await env.KV.put('q:' + uid, JSON.stringify(q.slice(-30))); return 'queued';
  }
  return (await sendTo(env, uid, u, msg)) ? 'sent' : 'none';
}
async function flush(env) {
  let cursor; const done = [];
  do { const r = await env.KV.list({ prefix: 'q:', cursor });
    for (const k of r.keys) { const uid = k.name.slice(2), u = await env.KV.get('u:' + uid, 'json');
      if (!u) { await env.KV.delete(k.name); continue } if (quiet(u)) continue;
      const q = (await env.KV.get(k.name, 'json')) || []; await env.KV.delete(k.name);
      if (q.length) { await sendTo(env, uid, u, summary(q)); done.push(uid) } }
    cursor = r.list_complete ? null : r.cursor } while (cursor);
  return done;
}

/* ---------- HTTP ---------- */
function cors(req) { const o = req.headers.get('Origin') || ''; return { 'Access-Control-Allow-Origin': ORIGINS.includes(o) ? o : ORIGINS[0], 'Access-Control-Allow-Headers': 'Content-Type, Authorization', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', Vary: 'Origin' } }
const J = (req, o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: Object.assign({ 'Content-Type': 'application/json' }, cors(req)) });
function cleanPrefs(p) { const o = Object.assign({}, DEF); if (p && typeof p === 'object') for (const k of Object.keys(DEF)) if (k in p) o[k] = k === 'qf' || k === 'qt' ? Math.min(23, Math.max(0, p[k] | 0)) : p[k] ? 1 : 0; return o }
function cleanSub(s) { if (!s || typeof s.endpoint !== 'string' || !/^https:\/\//.test(s.endpoint) || !s.keys || !s.keys.p256dh || !s.keys.auth) return null; return { endpoint: s.endpoint.slice(0, 1000), keys: { p256dh: String(s.keys.p256dh).slice(0, 200), auth: String(s.keys.auth).slice(0, 100) } } }

export default {
  async fetch(req, env) {
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors(req) });
    const path = new URL(req.url).pathname;
    if (req.method === 'GET' && path === '/key') return J(req, { key: (await vapid(env)).pub });
    if (req.method === 'GET' && path === '/') return new Response('Relais de notifications de Mon Roster : en marche.', { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
    if (req.method !== 'POST') return J(req, { error: 'méthode' }, 405);
    const uid = await verifyToken(req); if (!uid) return J(req, { error: 'jeton' }, 401);
    let b = {}; try { b = await req.json() } catch (e) { return J(req, { error: 'json' }, 400) }
    const key = 'u:' + uid, u = (await env.KV.get(key, 'json')) || { subs: [] };

    if (path === '/me') {   // inscription d'un appareil, préférences, version de l'appli
      if (b.name) u.name = cut(b.name, 30);
      if (b.prefs) u.prefs = cleanPrefs(b.prefs);
      if (b.tz) u.tz = cut(b.tz, 60);
      if (b.v) u.v = cut(b.v, 12);
      const s = cleanSub(b.sub);
      if (s) u.subs = [...(u.subs || []).filter(x => x.endpoint !== s.endpoint), s].slice(-6);
      if (b.drop) u.subs = (u.subs || []).filter(x => x.endpoint !== b.drop);
      u.at = Date.now();
      if (!u.subs.length && b.drop) { await env.KV.delete(key); return J(req, { ok: true, n: 0 }) }
      await env.KV.put(key, JSON.stringify(u));
      return J(req, { ok: true, n: u.subs.length, prefs: u.prefs || DEF });
    }
    if (path === '/test') {
      const n = await sendTo(env, uid, u, { tag: 'test', title: '🔔 Mon Roster', body: 'Notification d’essai : tout fonctionne sur cet appareil.', url: './' });
      return J(req, { ok: n > 0, n });
    }
    if (path === '/ev') {
      const name = cut(b.name || u.name, 30), evs = Array.isArray(b.ev) ? b.ev.slice(0, 20) : [], res = [];
      const others = (await users(env)).filter(([id]) => id !== uid);
      for (const ev of evs) {
        if (!ev || !TYPES.includes(ev.t)) continue;
        if (ev.t === 'ver') { const last = await env.KV.get('ver'); if (!ev.v || last === String(ev.v)) continue; await env.KV.put('ver', String(ev.v)) }
        const msg = build(ev, name, uid); if (!msg) continue;
        msg.n = ev.t === 'ros7' || ev.t === 'rang' || ev.t === 'tro' ? (ev.L || []).length || 1 : 1;
        for (const [id, o] of others) { if (ev.t === 'ver' && o.v === String(ev.v)) continue; res.push([ev.t, await deliver(env, id, o, msg)]) }
      }
      return J(req, { ok: true, res });
    }
    return J(req, { error: 'inconnu' }, 404);
  },
  async scheduled(ev, env, ctx) { ctx.waitUntil(flush(env)) },
};
export const _t = { build, summary, quiet, cleanPrefs, flush, verifyToken, vapid };
