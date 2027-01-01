// Test du relais hors ligne : faux KV, faux services push, faux jetons Firebase.
import W, { _t } from './notif.js';
import { createRequire } from 'node:module'; const ece = createRequire(import.meta.url)('http_ece');
import * as jose from 'jose';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';

const kv = new Map();
const env = { KV: {
  async get(k, t) { const v = kv.get(k); return v == null ? null : t === 'json' ? JSON.parse(v) : v },
  async put(k, v) { kv.set(k, v) }, async delete(k) { kv.delete(k) },
  async list({ prefix }) { return { keys: [...kv.keys()].filter(k => k.startsWith(prefix)).map(name => ({ name })), list_complete: true } } } };

// clés RSA pour les faux jetons Firebase
const { publicKey, privateKey } = await jose.generateKeyPair('RS256');
const jwk = await jose.exportJWK(publicKey); jwk.kid = 'k1'; jwk.alg = 'RS256'; jwk.use = 'sig';
const tok = (uid, o = {}) => new jose.SignJWT({}).setProtectedHeader({ alg: 'RS256', kid: 'k1' }).setSubject(uid)
  .setAudience(o.aud || 'mon-roster').setIssuer('https://securetoken.google.com/' + (o.aud || 'mon-roster')).setIssuedAt().setExpirationTime(o.exp || '1h').sign(privateKey);

// appareils simulés (clés du navigateur)
function device() { const ecdh = crypto.createECDH('prime256v1'); ecdh.generateKeys(); const auth = crypto.randomBytes(16);
  return { ecdh, auth, sub: { endpoint: 'https://push.test/' + crypto.randomBytes(6).toString('hex'), keys: { p256dh: ecdh.getPublicKey().toString('base64url'), auth: auth.toString('base64url') } } } }
const devs = {}; const inbox = [];
globalThis.fetch = async (url, o = {}) => {
  url = String(url);
  if (url.startsWith('https://www.googleapis.com/')) return new Response(JSON.stringify({ keys: [jwk] }));
  if (url.startsWith('https://push.test/')) {
    const d = devs[url]; if (!d) return new Response('', { status: 410 });
    assert.equal(o.headers['Content-Encoding'], 'aes128gcm');
    // VAPID
    const m = /^vapid t=([^,]+), k=(.+)$/.exec(o.headers.Authorization); assert.ok(m, 'en-tête VAPID');
    const pub = await jose.importJWK({ kty: 'EC', crv: 'P-256', x: Buffer.from(m[2], 'base64url').subarray(1, 33).toString('base64url'), y: Buffer.from(m[2], 'base64url').subarray(33).toString('base64url') }, 'ES256');
    const { payload } = await jose.jwtVerify(m[1], pub); assert.equal(payload.aud, 'https://push.test');
    const txt = ece.decrypt(Buffer.from(o.body), { version: 'aes128gcm', privateKey: d.ecdh, authSecret: d.auth }).toString();
    inbox.push([d.who, JSON.parse(txt)]); return new Response('', { status: 201 });
  }
  throw new Error('réseau inattendu ' + url);
};
const call = async (path, uid, body, o) => { const r = await W.fetch(new Request('https://relais.test' + path, { method: body ? 'POST' : 'GET', headers: Object.assign({ 'Content-Type': 'application/json', Origin: 'https://y884kzdzdt-byte.github.io' }, uid ? { Authorization: 'Bearer ' + await tok(uid, o) } : {}), body: body ? JSON.stringify(body) : undefined }), env); return [r.status, await r.json().catch(() => null)] };

// 1. clé publique
let [s, j] = await call('/key'); assert.equal(s, 200); assert.equal(Buffer.from(j.key, 'base64url').length, 65);
// 2. jetons refusés
assert.equal((await call('/me', 'L', {}, { aud: 'mon-roster-amis' }))[0], 401);
assert.equal((await W.fetch(new Request('https://relais.test/me', { method: 'POST', body: '{}' }), env)).status, 401);
// 3. inscriptions
const dL = device(), dP = device(), dP2 = device(); dL.who = 'Loïc'; dP.who = 'Papa'; dP2.who = 'Papa-tablette';
for (const d of [dL, dP, dP2]) devs[d.sub.endpoint] = d;
const P0 = { salon: 1, avis: 1, ros7: 1, rang: 1, tro: 0, ver: 1, q: 0, qf: 22, qt: 8, qs: 0 };
[s, j] = await call('/me', 'L', { name: 'Troll Grognon', sub: dL.sub, prefs: P0, tz: 'Europe/Paris', v: '3.33' }); assert.equal(j.n, 1);
await call('/me', 'P', { name: 'Troll Grincheux', sub: dP.sub, prefs: P0, tz: 'Europe/Paris', v: '3.33' });
[s, j] = await call('/me', 'P', { sub: dP2.sub, v: '3.33' }); assert.equal(j.n, 2);
// 4. message du Salon : Papa reçoit sur ses deux appareils, Loïc rien
[s, j] = await call('/ev', 'L', { name: 'Troll Grognon', ev: [{ t: 'salon', x: 'Tu as vu le nouveau Doom ?' }] });
assert.equal(inbox.length, 2); assert.ok(inbox.every(([w, m]) => w.startsWith('Papa') && m.title === '💬 Troll Grognon' && m.body === 'Tu as vu le nouveau Doom ?' && m.url === '?n=salon'));
// 5. trophées coupés par défaut, 7★ groupés
inbox.length = 0; await call('/ev', 'P', { name: 'Troll Grincheux', ev: [{ t: 'tro', L: [['Tacticien', 'Or']] }, { t: 'ros7', L: ['Hercule', 'Doom', 'Onslaught', 'Kitty Pryde', 'Okoye'] }] });
assert.equal(inbox.length, 1); assert.equal(inbox[0][1].title, '⭐ 5 nouveaux 7★ chez Troll Grincheux'); assert.equal(inbox[0][1].body, 'Hercule, Doom, Onslaught et 2 autres.'); assert.equal(inbox[0][0], 'Loïc');
// 6. nouvelle version : une seule fois, pas à ceux déjà à jour
inbox.length = 0; await call('/me', 'L', { v: '3.34' });
await call('/ev', 'L', { ev: [{ t: 'ver', v: '3.34', x: 'Notifications.' }] }); assert.equal(inbox.length, 2); assert.equal(inbox[0][1].title, '🔄 Mon Roster 3.34 est disponible');
inbox.length = 0; await call('/ev', 'P', { ev: [{ t: 'ver', v: '3.34' }] }); assert.equal(inbox.length, 0);
// 7. heures calmes : mise en attente puis résumé
const h = _t.quiet({ prefs: { q: 1, qf: 22, qt: 8 } }, 23) && _t.quiet({ prefs: { q: 1, qf: 22, qt: 8 } }, 3) && !_t.quiet({ prefs: { q: 1, qf: 22, qt: 8 } }, 8) && !_t.quiet({ prefs: { q: 1, qf: 22, qt: 8 } }, 21);
assert.ok(h, 'calcul des heures calmes');
const all = { ...P0, q: 1, qf: 0, qt: 0 }; // 0→0 = jamais calme
const hr = +new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', hour: 'numeric', hourCycle: 'h23' }).format(new Date());
await call('/me', 'L', { prefs: { ...P0, tro: 1, q: 1, qf: hr, qt: (hr + 2) % 24, qs: 1 } });
inbox.length = 0; await call('/ev', 'P', { name: 'Troll Grincheux', ev: [{ t: 'salon', x: 'Bonne nuit' }, { t: 'avis', n: 'Mystique 1' }, { t: 'tro', L: [['Tacticien', 'Or'], ['Collection', 'Argent']] }] });
assert.equal(inbox.length, 1, 'le Salon passe pendant les heures calmes'); assert.equal(kv.has('q:L'), true);
assert.deepEqual(await _t.flush(env), [], 'rien tant que c’est calme');
await call('/me', 'L', { prefs: { ...P0, tro: 1, q: 0, qs: 1 } });
assert.deepEqual(await _t.flush(env), ['L']); const last = inbox.at(-1)[1];
assert.equal(last.title, '🌙 Pendant les heures calmes'); assert.equal(last.body, '1 demande d’avis · 2 trophées'); assert.equal(kv.has('q:L'), false);
// 8. abonnement périmé retiré
delete devs[dP2.sub.endpoint]; await call('/ev', 'L', { ev: [{ t: 'avis', n: 'Cosmique 2' }] });
assert.equal(JSON.parse(kv.get('u:P')).subs.length, 1);
// 9. essai et désinscription
inbox.length = 0; [s, j] = await call('/test', 'P', {}); assert.ok(j.ok); assert.equal(inbox[0][0], 'Papa');
[s, j] = await call('/me', 'P', { drop: dP.sub.endpoint }); assert.equal(j.n, 0); assert.equal(kv.has('u:P'), false);
// 10. CORS
const o = await W.fetch(new Request('https://relais.test/ev', { method: 'OPTIONS', headers: { Origin: 'https://y884kzdzdt-byte.github.io' } }), env);
assert.equal(o.headers.get('Access-Control-Allow-Origin'), 'https://y884kzdzdt-byte.github.io');
console.log('relais : tous les tests passent');
