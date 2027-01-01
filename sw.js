// Mon Roster : fonctionnement hors ligne
const C='mon-roster-v3';const P='mon-roster-v';
const CORE=['./','./index.html','./apple-touch-icon.png','./icon-512.png','./icon.svg','./manifest.json'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(CORE)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith(P)&&x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(u.pathname.endsWith('/version.json'))return;if(u.pathname.includes('/amis/'))return;
  // page : réseau d'abord (pour les mises à jour), copie locale si pas de réseau
  if(u.origin===location.origin&&(r.mode==='navigate'||u.pathname.endsWith('/')||u.pathname.endsWith('index.html'))){
    e.respondWith(fetch(r).then(res=>{const cp=res.clone();caches.open(C).then(c=>c.put('./index.html',cp));return res}).catch(()=>caches.match('./index.html')));return}
  // fichiers de l'appli et modules Firebase versionnés : copie locale d'abord
  if(u.origin===location.origin||u.hostname==='www.gstatic.com'||u.hostname==='fonts.gstatic.com'||u.hostname==='fonts.googleapis.com'){
    e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{if(res.ok||res.type==='opaque'){const cp=res.clone();caches.open(C).then(c=>c.put(r,cp))}return res})))}
});
// notifications (3.33) : affichées même appli fermée ; un toucher ouvre l'appli au bon endroit
self.addEventListener('push',e=>{let d={};try{d=e.data?e.data.json():{}}catch(x){d={body:e.data?e.data.text():''}}
  e.waitUntil(self.registration.showNotification(d.title||'Mon Roster',{body:d.body||'',tag:d.tag||undefined,renotify:!!d.tag,icon:'icon-512.png',badge:'icon-512.png',data:{url:d.url||'./'}}))});
self.addEventListener('notificationclick',e=>{e.notification.close();const url=new URL((e.notification.data&&e.notification.data.url)||'./',self.registration.scope).href;
  e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(L=>{for(const c of L)if(c.url.startsWith(self.registration.scope)&&!c.url.includes('/amis/')&&'focus'in c){c.postMessage({nav:url});return c.focus()}return clients.openWindow(url)}))});
