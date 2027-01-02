#!/usr/bin/env python3
"""Tests automatiques de Mon Roster (à lancer avant chaque mise en ligne).

Usage : python3 tools/tests/run.py [INDEX_HTML]
Sans argument : index.html du dépôt. Sortie : une ligne par test, puis un résumé.
Code de retour 0 si tout passe, 1 sinon. Nécessite Playwright (Chromium).
"""
import json, os, sys, traceback
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'index.html'))
HTML = open(SRC, encoding='utf-8').read()
# accès aux variables internes de l'appli, pour les tests seulement
import re as _re
APPV = _re.search(r"const APPV='([^']+)'", HTML).group(1)
HOOK = HTML.replace('\napplyUpd();\n', '\napplyUpd();window.__T=c=>eval(c);\n', 1)
assert 'window.__T' in HOOK, "point d'accroche introuvable (applyUpd)"
U = 'https://y884kzdzdt-byte.github.io/mon-roster/'
DB, FAIL = {}, {'n': 0}
results = []

def merge(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict) and k != 'ros': merge(a[k], v)
        else: a[k] = v
def fsget(i):
    if FAIL['n'] > 0:
        FAIL['n'] -= 1; raise Exception('hors ligne')
    return json.dumps(DB.get(i))
def fsset(i, o):
    d = json.loads(o)
    if AMIS['on'] and 'invite' in d and d['invite'] != 'les trolls t invitent dans leur grotte': raise Exception('permission-denied')
    merge(DB.setdefault(i, {}), d)
AMIS = {'on': False}
def fsall(): return json.dumps(DB)

def page(b, online=True, skin=None, path=''):
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True)
    pg = ctx.new_page(); pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    pg.on('dialog', lambda d: d.accept('Testeur'))
    pg.route('https://fonts.googleapis.com/**', lambda r: r.abort())
    pg.route('https://fonts.gstatic.com/**', lambda r: r.abort())
    if online:
        pg.expose_function('__fsGet', fsget); pg.expose_function('__fsSet', fsset); pg.expose_function('__fsAll', fsall)
        pg.route(U + '**', lambda r: r.fulfill(body=HOOK, content_type='text/html') if r.request.url.split('?')[0].rstrip('/') + '/' in (U, U + 'amis/') else r.abort())
        pg.route('https://www.gstatic.com/**', lambda r: r.fulfill(path=os.path.join(HERE, 'fbm', r.request.url.split('firebase-')[1].split('.js')[0] + '.js'), content_type='application/javascript'))
        pg.goto(U + path)
    else:
        f = '/tmp/monroster-test.html'; open(f, 'w', encoding='utf-8').write(HOOK); pg.goto('file://' + f)
    pg.evaluate(f"""localStorage.setItem('syn:tutoDone','true');localStorage.setItem('syn:seenV',JSON.stringify('{APPV}'));{f"localStorage.setItem('syn:skin',JSON.stringify('{skin}'));" if skin else ''}""")
    pg.reload(); pg.wait_for_timeout(1800)
    return pg
T = lambda pg, code: pg.evaluate('c=>__T(c)', code)
def login(pg, e):
    pg.fill('#lem', e); pg.fill('#lpw', 'x'); pg.click('#lgo'); pg.wait_for_timeout(2500)
def rosk(uid): return sorted(((DB.get(uid) or {}).get('p') or {}).get('ros', {}).keys())

def test(name):
    def deco(f):
        def run(b):
            try:
                f(b); results.append((name, True, ''))
            except Exception as e:
                results.append((name, False, (str(e) or traceback.format_exc()).splitlines()[0][:200]))
        run.__name__ = name; TESTS.append(run); return run
    return deco
TESTS = []
def ok(c, msg):
    if not c: raise AssertionError(msg)

@test('Comptes : deux joueurs sur le même appareil')
def _(b):
    DB.clear(); pg = page(b); login(pg, 'alice@x')
    T(pg, "ros={'hulk':[5,1,50000],'thing':[4,0,40000]};teams[0].m=['hulk'];savePrefs()"); pg.wait_for_timeout(1500)
    ok(rosk('A') == ['hulk', 'thing'], f'roster Alice {rosk("A")}')
    DB['B'] = {'name': 'Bob', 'p': {'ros': {'storm': [3, 0, 1000]}, 'teams': [{'name': 'X', 'm': ['storm']}], 'at': 1}}
    T(pg, 'FB.logout()'); pg.wait_for_timeout(1800); login(pg, 'bob@x'); pg.wait_for_timeout(1500)
    ok(rosk('B') == ['storm'] and rosk('A') == ['hulk', 'thing'], f'Bob {rosk("B")} Alice {rosk("A")}')
    ok(not pg.errs, pg.errs)

@test('Comptes : regarder un autre joueur ne touche pas à mon compte')
def _(b):
    pg = page(b); login(pg, 'alice@x')
    T(pg, "viewPlayer('B')"); pg.wait_for_timeout(3500)
    ok(rosk('A') == ['hulk', 'thing'], f'Alice {rosk("A")}')

@test('Comptes : un appareil resté ouvert n’écrase pas l’autre')
def _(b):
    d1 = page(b); login(d1, 'alice@x'); d2 = page(b); login(d2, 'alice@x')
    T(d2, "ros['storm']=[2,0,900];savePrefs()"); d2.wait_for_timeout(1500)
    T(d1, "favs.add('thing');savePrefs()"); d1.wait_for_timeout(3000)
    ok('storm' in rosk('A'), f'Storm perdu : {rosk("A")}')

@test('Comptes : un chargement raté n’efface rien')
def _(b):
    DB['C'] = {'name': 'Carl', 'p': {'ros': {'hulk': [1, 0, 10]}, 'teams': [{'name': 'Y', 'm': []}], 'at': 5}}
    FAIL['n'] = 2; pg = page(b); login(pg, 'carl@x'); pg.wait_for_timeout(9000)
    ok(rosk('C') == ['hulk'] and DB['C']['name'] == 'Carl', f'Carl {rosk("C")} {DB["C"]["name"]}')

@test('Import puis « Annuler l’import »')
def _(b):
    pg = page(b); login(pg, 'alice@x')
    T(pg, "teams[0].m=['hulk'];savePrefs()")
    T(pg, """importRos(JSON.stringify({type:'roster-synergies',roster:{'Storm':[5,0,1]},teams:[{name:'Imp',m:['storm']}]}))"""); pg.wait_for_timeout(400)
    ok(pg.evaluate("!!document.querySelector('[data-rimpok]')"), 'pas de demande de remplacement')
    pg.evaluate("document.querySelector('[data-rimpok]').click()"); pg.wait_for_timeout(300)
    ok(T(pg, 'teams[0].m') == ['storm'], 'import non appliqué')
    pg.evaluate("document.querySelector('[data-rundoall]').click()"); pg.wait_for_timeout(300)
    ok(T(pg, 'teams[0].m') == ['hulk'], 'équipes non restaurées')

@test('Synergie unique comptée une fois par équipe')
def _(b):
    pg = page(b, online=False)
    r = T(pg, "(()=>{const ids=['Dracula','Blade','Storm','Jubilee','Black Panther'].map(n=>[...N.values()].find(x=>x.en===n||x.name===n).id);return synCount(ids)})()")
    ok(r['nu'] == 2, r)

@test('Recherche : tag en pastille, liste refermée')
def _(b):
    pg = page(b, online=False)
    T(pg, "TF.q=[];store.set('tagF',TF)"); pg.reload(); pg.wait_for_timeout(1500)
    pg.fill('#q', 'méchant'); pg.wait_for_timeout(400); pg.click('#res [data-tgadd]'); pg.wait_for_timeout(400)
    ok(pg.evaluate("document.getElementById('res').hidden"), 'liste restée ouverte')
    ok(T(pg, 'TF.q') == ['Méchant'], T(pg, 'TF.q'))
    n = T(pg, 'tagSet("q").size'); ok(n > 100, n)
    T(pg, "TF.q.push('Volant');tgRefresh('q')"); ok(T(pg, 'tagSet("q").size') < 20, 'cumul des tags')
    T(pg, "TF.q=[];tgRefresh('q')"); ok(not pg.errs, pg.errs)

@test('Équipes : ajout d’un champion par la recherche')
def _(b):
    pg = page(b, online=False)
    pg.click('[data-grp="champ"]'); pg.click('.subtabs [data-view="teams"]'); pg.wait_for_timeout(300)
    before = T(pg, 'teams[curTeam].m.length')
    pg.fill('#tq', 'thor'); pg.wait_for_timeout(300); pg.click('#tres [data-tpick]'); pg.wait_for_timeout(300)
    ok(T(pg, 'teams[curTeam].m.length') == before + 1, 'champion non ajouté'); ok(not pg.errs, pg.errs)

@test('Menus : croix et retour à l’écran d’origine')
def _(b):
    pg = page(b, online=False)
    pg.click('[data-grp="champ"]'); pg.click('.subtabs [data-view="ros"]'); pg.wait_for_timeout(300)
    for g in ['set', 'tro']:
        pg.click(f'.tophd [data-grp="{g}"]'); pg.wait_for_timeout(250)
        ok(pg.evaluate("getComputedStyle(document.querySelector('.ctl')).display") == 'none', f'recherche visible dans {g}')
    pg.click('.tophd [data-grp="tro"]'); pg.wait_for_timeout(300)
    ok(pg.evaluate("localStorage.getItem('syn:view')") == '"ros"', 'pas revenu à Mon roster')

@test('Thèmes : portraits et avatar bien cadrés')
def _(b):
    for sk in ['neon', 'clair', 'cosmique', 'capam']:
        pg = page(b, online=False, skin=sk)
        sz = pg.evaluate("[getComputedStyle(document.getElementById('pbtn')).backgroundSize,...[...document.querySelectorAll('.mini')].slice(0,3).map(e=>getComputedStyle(e).backgroundSize)]")
        ok(all(x == 'cover' for x in sz), f'{sk} : {sz}')
        pg.click('.tophd [data-grp="set"]'); pg.wait_for_timeout(200)
        bg = pg.evaluate("getComputedStyle(document.querySelector('.setb[data-grp=set]')).backgroundColor")
        ok(bg != 'rgba(0, 0, 0, 0)', f'{sk} : bouton non coloré')
        ok(not pg.errs, f'{sk} : {pg.errs}'); pg.context.close()

@test('Glossaire : Index et Tags')
def _(b):
    pg = page(b, online=False)
    pg.click('[data-grp="eff"]'); pg.wait_for_timeout(300)  # Index › Références › Glossaire (3.32)
    n0 = pg.evaluate("document.querySelectorAll('#vglo .glo').length"); pg.click('[data-gloc="B"]'); pg.wait_for_timeout(200)
    ok(0 < pg.evaluate("document.querySelectorAll('#vglo .glo').length") < n0, 'filtre Buffs')
    pg.click('[data-view="tag"]:visible'); pg.wait_for_timeout(300); pg.click('#vtag [data-eff="Dieu"]'); pg.wait_for_timeout(300)
    ok('Dieu' in pg.evaluate("document.querySelector('#vtag .efhead').textContent"), 'tag Dieu'); ok(not pg.errs, pg.errs)

@test('Effets : immunités cumulées')
def _(b):
    pg = page(b, online=False)
    pg.click('[data-grp="eff"]'); pg.wait_for_timeout(300); pg.click('[data-view="deb"]:visible'); pg.wait_for_timeout(200)  # Index › Effets (3.32)
    pg.click('[data-view="imm"]:visible'); pg.wait_for_timeout(300)
    pg.click('#vimm [data-eff="Poison"]'); pg.wait_for_timeout(200); pg.click('#vimm [data-eff="Saignement"]'); pg.wait_for_timeout(300)
    ok('Poison + Saignement' in pg.evaluate("document.querySelector('#vimm .efhead').textContent"), 'cumul'); ok(not pg.errs, pg.errs)

@test('Réglages : taille du texte, démarrage, onglets masqués')
def _(b):
    pg = page(b, online=False)
    pg.click('.tophd [data-grp="set"]'); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelectorAll('#vset details.setsec,#vset details.setfold').forEach(d=>d.open=true)")
    pg.click('[data-tsz="l"]'); pg.wait_for_timeout(200)
    ok(not pg.evaluate("(document.getElementById('fs')||{classList:{contains:()=>false}}).classList.contains('open')"), 'une fiche s’ouvre toute seule')
    pg.click('#settabs [data-stab=opt]')
    pg.uncheck('[data-hv="map"]'); pg.uncheck('[data-hv="tro"]'); pg.select_option('#setstart', 'teams'); pg.wait_for_timeout(200)
    pg.reload(); pg.wait_for_timeout(1800)
    ok(pg.evaluate("localStorage.getItem('syn:view')") == '"teams"', 'écran de démarrage')
    ok(pg.evaluate("document.querySelector('.topl [data-grp=tro],.setb[data-grp=tro]').style.display") == 'none', 'trophées visibles')
    ok(pg.evaluate("document.documentElement.dataset.tsz") == 'l', 'taille du texte')
    T(pg, "setView('map')"); ok(pg.evaluate("localStorage.getItem('syn:view')") != '"map"', 'carte masquée encore ouverte')
    ok(not pg.errs, pg.errs)

@test('Thèmes à débloquer')
def _(b):
    pg = page(b, online=False)
    T(pg, "STATS.f=STATS.f.filter(x=>!x.startsWith('th:'));ros={};setSkin('loki')")
    ok(T(pg, "store.get('skin','neon')") == 'neon', 'thème bloqué appliqué')
    T(pg, "const id=[...N.values()].find(n=>(n.en||n.name)==='Loki').id;ros[id]=[4,0,1];thCheck(true)")
    ok(T(pg, "STATS.f.includes('th:loki')"), 'Loki non débloqué')
    T(pg, "ros={};thCheck(true);setSkin('loki')"); ok(T(pg, "store.get('skin','neon')") == 'loki', 'déblocage perdu')
    ok(not T(pg, "STATS.f.includes('th:ff4')"), '4F débloqué sans les 4')
    ok(not pg.errs, pg.errs)

@test('Notifications : réglages et évènements envoyés au relais')
def _(b):
    DB.clear(); DB['B'] = {'name': 'Bob', 'p': {'ros': {}, 'at': 1}}
    pg = page(b); sent = []
    def rl(r):
        if r.request.method == 'POST': sent.append([r.request.url.split('/')[-1], json.loads(r.request.post_data or '{}')])
        r.fulfill(body='{"ok":true,"n":1}', content_type='application/json', headers={'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*'})
    pg.route('https://relais.test/**', rl)
    login(pg, 'alice@x'); T(pg, "RELAY='https://relais.test';FB.token=async()=>'jeton'")
    pg.click('.tophd [data-grp="set"]'); pg.wait_for_timeout(300)
    ok(pg.evaluate("!document.querySelector('#vset details[data-sk=notif]').hidden"), 'rubrique masquée')
    pg.click('#settabs [data-stab=cpt]'); pg.click('#vset details[data-sk=notif] summary'); pg.wait_for_timeout(3600)
    ok(pg.evaluate("document.querySelectorAll('#setnotif [data-nsw]').length") == 8, 'interrupteurs')
    pg.click('#setnotif [data-nsw="tro"]'); pg.click('#setnotif [data-nsw="q"]'); pg.wait_for_timeout(1500)
    ok(DB['A'].get('np', {}).get('tro') == 1 and DB['A']['np'].get('q') == 1, f"préférences non enregistrées {DB['A'].get('np')}")
    ok(pg.evaluate("!document.getElementById('nqbox').hidden"), 'heures calmes non affichées')
    ok(any(u == 'me' and x.get('prefs', {}).get('tro') == 1 for u, x in sent), 'préférences non envoyées au relais')
    sent.clear(); T(pg, "salSend('Salut Bob')"); pg.wait_for_timeout(1200)
    ok(any(u == 'ev' and {'t': 'salon', 'x': 'Salut Bob'} in x['ev'] for u, x in sent), f'Salon {sent}')
    T(pg, "ros={'hulk':[3,0,30000]};savePrefs()"); pg.wait_for_timeout(1500); T(pg, 'notifFlush()'); pg.wait_for_timeout(500)
    ok(any(u == 'ev' and {'t': 'ros7', 'L': [T(pg, "nameOf('hulk')")]} in x['ev'] for u, x in sent), f'premier 7★ {sent}')
    sent.clear(); T(pg, "ros={'hulk':[4,1,40000],'thing':[1,0,9000]};savePrefs()"); pg.wait_for_timeout(1500); T(pg, 'notifFlush()'); pg.wait_for_timeout(500)
    ev = [x['ev'] for u, x in sent if u == 'ev']; names = T(pg, "[nameOf('hulk'),nameOf('thing')]")
    ok(ev and {'t': 'ros7', 'L': [names[1]]} in ev[0] and not any(e['t'] == 'ros7' and names[0] in e['L'] for e in ev[0]) and {'t': 'rang', 'L': [[names[0], 'rang 4'], [names[0], 'ascension 1']]} in ev[0], f'roster {ev}')
    sent.clear(); T(pg, "store.set('nvV','0');notifBoot()"); pg.wait_for_timeout(300); T(pg, 'notifFlush()'); pg.wait_for_timeout(500)
    ok(any(u == 'ev' and x['ev'][0]['t'] == 'ver' and x['ev'][0]['v'] == APPV for u, x in sent), f'version {sent}')
    sent.clear(); T(pg, "viewPlayer('B')"); T(pg, "notifEv({t:'salon',x:'non'})"); pg.wait_for_timeout(800)
    ok(not sent, 'envoi en regardant un autre joueur'); ok(not pg.errs, pg.errs)

@test('Fiches : reliques dépliées et onglet Reliques')
def _(b):
    pg = page(b, online=False); R = 'Shielded Science Relic of Finesse'
    T(pg, f"ros={{}};const L=relChamps()['{R}'];ros[L[3]]=[3,0,30000];relC.add('Mutant');openFs(L[0])"); pg.wait_for_timeout(300)
    pg.evaluate("document.querySelectorAll('#fs details').forEach(d=>d.open=true)")
    sel = f'#fs [data-fsrel="{R}"]'; n = T(pg, f"relChamps()['{R}'].length")
    pg.click(sel); pg.wait_for_timeout(200)
    L = pg.evaluate("[...document.querySelectorAll('#fs .relb [data-fsgo]')].map(x=>x.dataset.fsgo)")
    ids = T(pg, f"relChamps()['{R}']")
    ok(len(L) == n - 1 and ids[0] not in L and L[0] == ids[3], f'champions {L}')
    pg.click(sel); ok(pg.evaluate("!document.querySelector('#fs .relb')"), 'pas repliée')
    pg.click(sel); pg.click(f'#fs .relb [data-fsgo="{ids[3]}"]'); pg.wait_for_timeout(300)
    ok(T(pg, 'fsId') == ids[3], 'fiche du champion non ouverte')
    pg.evaluate("document.querySelectorAll('#fs details').forEach(d=>d.open=true)")
    pg.click(sel); pg.click('#fs [data-fsrelgo]'); pg.wait_for_timeout(500)
    ok(T(pg, 'view') == 'rel' and not pg.evaluate("document.getElementById('fs').classList.contains('open')"), 'onglet Reliques non ouvert')
    o = pg.evaluate("(()=>{const x=document.querySelector('#vrel [data-relop][aria-expanded=true]');const r=x&&x.getBoundingClientRect();return x&&[x.dataset.relop,r.top>=0&&r.bottom<=innerHeight]})()")
    ok(o == [R, True], f'relique non visible {o}')
    pg.click('#vrel .relb [data-relgo]'); pg.wait_for_timeout(200); ok(T(pg, '!!fsId'), 'fiche depuis Reliques')
    T(pg, "closeFs();relS='Physical Penetration';renderRel()")
    ok(pg.evaluate("document.querySelectorAll('#vrel [data-relop]').length") == 18 and 'Pénétration physique' in pg.evaluate("document.querySelector('[data-relall]').textContent"), 'filtre actif non signalé')
    pg.evaluate("document.querySelector('[data-relall]').click()")
    ok(pg.evaluate("document.querySelectorAll('#vrel [data-relop]').length") == T(pg, 'RELN.length') and not pg.evaluate("!!document.querySelector('[data-relall]')"), 'Tout afficher')
    ok(not pg.errs, pg.errs)

@test('Mise à jour : bandeau, Salon ouvert et rechargement')
def _(b):
    root = os.path.dirname(SRC)
    for d in ('', 'amis'):
        f = os.path.join(root, d, 'version.json')
        if os.path.exists(f): ok(json.load(open(f))['v'] == APPV, f'{d}/version.json différent de APPV')
    DB.clear(); DB['B'] = {'name': 'Bob', 'p': {'ros': {}, 'at': 1}}
    pg = page(b); V = {'v': APPV}
    pg.route('**/version.json*', lambda r: r.fulfill(body=json.dumps(V), content_type='application/json') if V['v'] else r.abort())
    login(pg, 'alice@x'); vis = lambda: pg.evaluate("(()=>{const d=document.getElementById('updb');return !!d&&!d.hidden})()")
    T(pg, 'updCheck(true)'); pg.wait_for_timeout(300); ok(not vis(), 'bandeau alors que tout est à jour')
    V['v'] = '99.1'; T(pg, 'salOpen()'); T(pg, 'updCheck(true)'); pg.wait_for_timeout(300); ok(not vis(), 'bandeau pendant le Salon')
    T(pg, 'salClose()'); ok(vis(), 'pas de bandeau après le Salon')
    pg.click('[data-updno]'); ok(not vis(), 'bandeau non masqué'); T(pg, 'updCheck(true)'); pg.wait_for_timeout(300); ok(not vis(), 'bandeau revenu trop tôt')
    pg.click('.tophd [data-grp="set"]'); pg.click('#settabs [data-stab=aid]'); pg.wait_for_timeout(400)
    ok('99.1' in pg.evaluate("document.getElementById('setupdt').textContent"), 'Réglages : nouvelle version non signalée')
    V['v'] = None; T(pg, 'updCheck(true)'); pg.wait_for_timeout(300); ok('impossible' in pg.evaluate("document.getElementById('setupdt').textContent"), 'hors ligne non signalé')
    T(pg, "ros={'hulk':[3,0,30000]};savePrefs()"); pg.evaluate('window.__old=1')
    pg.click('#setupd [data-updgo]'); pg.wait_for_timeout(5000)
    ok(not pg.evaluate('!!window.__old'), 'pas rechargée'); ok(rosk('A') == ['hulk'] and T(pg, "!!ros['hulk']"), 'roster perdu')
    ok(T(pg, "verGt('3.10','3.9')&&!verGt('3.35','3.35')&&!verGt('3.34.2','3.35')"), 'ordre des versions')
    ok(not pg.errs, pg.errs)

@test('Mode horizontal : toute l’appli, et onglets du Salon')
def _(b):
    DB.clear(); DB['B'] = {'name': 'Bob', 'p': {'ros': {}, 'at': 1}, 'salon': [{'i': f'm{i}', 't': 1798800000000 + i * 1000, 'x': f'Message {i}'} for i in range(40)]}
    pg = page(b); login(pg, 'alice@x')
    def tourne(h): pg.set_viewport_size({'width': 844, 'height': 390} if h else {'width': 390, 'height': 844}); pg.wait_for_timeout(500)
    for v in ['ros', 'teams', 'rel', 'glo', 'list', 'set']:
        T(pg, f"setView('{v}')"); tourne(True); ok(T(pg, 'view') == v, f'{v} : écran changé en tournant')
        ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), f'{v} : déborde')
        ok(pg.evaluate("getComputedStyle(document.body).overflowY") != 'hidden', f'{v} : défilement bloqué')
        tourne(False); ok(T(pg, 'view') == v, f'{v} : écran changé au retour')
    T(pg, "setView('map')"); tourne(True)
    m = pg.evaluate("(()=>{const r=document.querySelector('#vmap').getBoundingClientRect(),t=document.querySelector('.tabs').getBoundingClientRect();return [r.top>=t.bottom,r.bottom<=innerHeight+1,document.querySelector('#vmap .wrap').clientHeight>200]})()")
    ok(all(m), f'carte mal placée {m}')
    pg.click('.tabs [data-grp="champ"]'); ok(T(pg, 'view') != 'map', 'impossible de quitter la carte')
    for h in (True, False):
        tourne(h); T(pg, 'salOpen()'); pg.wait_for_timeout(200)
        z = pg.evaluate("[...document.querySelectorAll('.saltabs button')].map(x=>{const r=x.getBoundingClientRect(),p=x.parentNode.getBoundingClientRect();return x.scrollHeight<=x.clientHeight+1&&r.bottom<=p.bottom+1&&r.height>=32})")
        ok(len(z) == 3 and all(z), f'onglets du Salon écrasés {z}'); T(pg, 'salClose()')
    ok(not pg.errs, pg.errs)

@test('Fiche : aller au champion dans Mon roster')
def _(b):
    pg = page(b, online=False)
    pg.add_style_tag(content='#thun{display:none!important}')
    T(pg, "ros={};[...N.keys()].slice(0,120).forEach((id,i)=>ros[id]=[1+i%5,0,20000+i]);savePrefs()")
    see = lambda: pg.evaluate("(()=>{const r=document.querySelector('#vros [data-red][aria-expanded=true]');if(!r)return null;const b=r.getBoundingClientRect();return [r.dataset.red,b.top>=40&&b.bottom<innerHeight*.6]})()")
    cible = T(pg, "Object.keys(ros).filter(id=>ros[id][0]===1).pop()")
    for depart in ['teams', 'ros', 'list']:
        T(pg, f"setView('{depart}');rosFind='zzz';rosRks.add(5);TF.ros=['Robot'];scrollTo(0,0);select('{cible}')"); pg.wait_for_timeout(500)
        pg.evaluate("document.querySelector('#sheet [data-rosgo]').click()"); pg.wait_for_timeout(600)
        ok(T(pg, 'view') == 'ros' and see() == [cible, True], f'depuis {depart} : {see()}')
        ok(not pg.evaluate("document.querySelector('#sheet').classList.contains('open')"), f'depuis {depart} : panneau resté ouvert')
    neuf = T(pg, "[...N.keys()].find(i=>starMax(i)===7&&!hasX(i))"); T(pg, f"setView('list');select('{neuf}')"); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelector('#sheet [data-rosadd]').click()"); pg.wait_for_timeout(600)
    pg.click('#addm [data-ad=r][data-v="4"]'); pg.click('#addm [data-addgo]'); pg.wait_for_timeout(300); ok(T(pg, f"ros['{neuf}']") == [4, 0, None] and T(pg, 'view') == 'list', 'ajout'); ok(not pg.errs, pg.errs)

@test('Ascension 4 : choisie, comptée et gardée')
def _(b):
    DB.clear()
    pg = page(b); login(pg, 'alice@x'); pg.add_style_tag(content='#thun{display:none!important}')
    T(pg, "ros={'jessica-jones':[5,3,70000]};savePrefs();rosGo('jessica-jones')"); pg.wait_for_timeout(400)
    pg.click('#vros button[data-ra="4"]'); pg.wait_for_timeout(1500)
    ok(DB['A']['p']['ros']['jessica-jones'][:2] == [5, 4], f"compte : {DB['A']['p']['ros']}")
    pg.reload(); pg.wait_for_timeout(2500)
    ok(T(pg, "ros['jessica-jones'][1]") == 4, 'perdue au rechargement'); T(pg, "setView('stat')"); pg.wait_for_timeout(300)
    x = pg.evaluate("document.querySelector('#vstat').textContent"); ok('Ascension 4 : 1' in x and 'Ascension 3 : 0' in x, 'compteur')
    ok(not pg.errs, pg.errs)

@test('Phrases d’explication : une ligne, en italique')
def _(b):
    pg = page(b, online=False); pg.set_viewport_size({'width': 430, 'height': 900})  # police de secours plus large que Saira
    T(pg, "ros={};[...N.keys()].slice(0,60).forEach((id,i)=>ros[id]=[1+i%5,0,20000+i]);savePrefs()"); n = 0
    for v in ['map', 'rel', 'ros', 'teams', 'prio', 'stat', 'tag', 'imm', 'deb', 'glo', 'set']:
        T(pg, f"setView('{v}')"); pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)"); pg.wait_for_timeout(150)
        L = pg.evaluate("[...document.querySelectorAll('.hint')].filter(e=>e.getClientRects().length).map(e=>[e.textContent,e.scrollWidth<=e.clientWidth&&getComputedStyle(e).whiteSpace==='nowrap'&&getComputedStyle(e).fontStyle==='italic'])")
        ok(L, f'{v} : aucune phrase'); n += len(L)
        ok(all(x[1] for x in L), f'{v} : {[x[0] for x in L if not x[1]]}')
    ok(not pg.errs, pg.errs)

@test('Mon roster : rappel des conseils de montée')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun{display:none!important}')
    T(pg, "ros={};[...N.keys()].forEach(id=>ros[id]=[3,1,40000]);savePrefs()")
    ids = T(pg, "[Object.keys(BDG).filter(k=>N.has(k)).sort((a,b)=>BDG[b].length-BDG[a].length)[0],'doctor-doom-doomsday',[...N.keys()].find(k=>!BDG[k])]")
    for w in (360, 390, 844):
        pg.set_viewport_size({'width': w, 'height': 800})
        for id in ids:
            T(pg, f"rosGo('{id}')"); pg.wait_for_timeout(250)
            n = pg.evaluate("document.querySelectorAll('#vros .redbd span').length"); att = T(pg, f"[...(BDG['{id}']||'')].filter(k=>'asry'.includes(k)).length")
            ok(n == att, f'{id} : {n} conseils au lieu de {att}')
            ok(pg.evaluate("(()=>{const e=document.querySelector('#vros .red'),R=e.getBoundingClientRect().right;return [...e.querySelectorAll('.redbd span')].every(x=>x.getBoundingClientRect().right<=R)})()"), f'{id} : déborde à {w}')
    ok(not pg.errs, pg.errs)

@test('Noms français : Phénix noir')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun{display:none!important}')
    ok(T(pg, "nameOf('dark-phoenix')") == 'Phénix noir', 'nom')
    T(pg, "ros={'dark-phoenix':[4,1,50000],hulk:[3,0,30000]};savePrefs();setView('ros')")
    for q in ['phenix noir', 'Dark Phoenix']:
        pg.fill('#rf', q); pg.wait_for_timeout(300)
        ok(T(pg, 'rosList()') == ['dark-phoenix'], f'roster : {q}')
        pg.fill('#q', q); pg.wait_for_timeout(300)
        ok('Phénix noir' in pg.evaluate("document.querySelector('#res').textContent"), f'recherche : {q}'); pg.fill('#q', '')
    ok(T(pg, "THX.jean[7].test(N.get('dark-phoenix').en)"), 'thème Jean Grey'); ok(not pg.errs, pg.errs)

@test('Thèmes vivants : rang, filigrane et effet au toucher')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    K = ['namor', 'gwen', 'iceman', 'moon', 'thanos', 'hulk', 'groot', 'thor', 'ironman', 'gambit', 'wolverine', 'venom', 'spider', 'strange', 'starlord', 'doom', 'thing', 'cyclops', 'magneto', 'loki', 'deadpool', 'capam', 'panther', 'ghost', 'jean', 'surfer', 'scarlet', 'storm', 'carnage', 'ultron']
    WM = T(pg, "WMC")
    ids = T(pg, "['Namor','Spider-Gwen','Iceman','Moon Knight','Thanos','Hulk','Groot','Thor','Iron Man','Gambit','Wolverine','Venom'].map(x=>([...N.values()].find(n=>(n.en||n.name)===x)||{}).id)") + ['spider-man-classic', 'doctor-strange', 'star-lord', 'doctor-doom', 'thing', 'cyclops-blue-team'] + [WM.get(k, k) for k in ['magneto', 'loki', 'deadpool', 'capam', 'panther', 'ghost']] + ['phoenix', 'silver-surfer', 'scarlet-witch', 'storm', 'carnage', 'ultron-classic' if T(pg, "N.has('ultron-classic')") else 'ultron']
    ok(all(ids) and all(T(pg, f"N.has('{i}')") for i in ids), f'champions introuvables {ids}')
    T(pg, "STATS.f=STATS.f.filter(x=>!x.startsWith('th:'));ros={};" + ''.join(f"ros['{i}']=[3,0,1];" for i in ids) + "thCheck(true)")
    ok(not any(T(pg, f"thOpen('{k}')") for k in K), 'débloqué avant R4')
    T(pg, ''.join(f"ros['{i}']=[4,2,40000];" for i in ids) + "ros.photon=[1,0,9000];thCheck(true);savePrefs();setStar(0);setView('ros')")
    for k in K:
        T(pg, f"setSkin('{k}')"); pg.wait_for_timeout(200)
        ok(T(pg, "store.get('skin','neon')") == k, f'{k} non appliqué')
        ok(pg.evaluate("document.querySelectorAll('#vros .rrow>.sigl').length") == 31, f'{k} : signature absente')
        ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), f'{k} : déborde')
        pg.mouse.click(200, 800); pg.wait_for_timeout(120); ok(pg.evaluate("!!document.querySelector('#sigfx svg')"), f'{k} : pas d’effet')
        pg.wait_for_timeout(1100); ok(pg.evaluate("!document.querySelector('#sigfx svg')"), f'{k} : effet resté')
    for k, c2, c1 in [('thanos', '6a3bb0', 'e6b83c'), ('moon', '3a4a6a', 'f4f6fa'), ('hulk', '6a3bb0', '7be03f'), ('groot', 'e07a22', 'a8e04a'), ('thor', 'b01c22', 'd8e4f2'), ('ironman', 'b01c17', 'f2c14e'), ('gambit', '6a3a1e', 'ff5ac8'), ('wolverine', '2a50b0', 'ffd23f'), ('venom', '3a3a42', 'f2f2f2'), ('spider', '2a4ad0', 'ff4545'), ('strange', '2a50c0', 'ff9a2e'), ('starlord', 'a8321a', 'f2c14e'), ('doom', '6f7a86', '8fd46a'), ('thing', '1e5bd6', 'ffb060'), ('cyclops', '200, 32, 42', 'ffd23f'), ('magneto', '7a2ab0', 'ff4a5a'), ('loki', '1f7a3a', 'e0bc4e'), ('deadpool', '8a0f14', 'ff4040'), ('capam', 'c8202f', 'f4f6ff'), ('panther', '5b2bbf', 'b48cff'), ('ghost', 'b0300a', 'ff8a1a'), ('jean', 'c8301a', 'ffb02e'), ('surfer', '3f6f9e', '232, 244, 255'), ('scarlet', 'b0103a', 'ff5c9a'), ('storm', '4a6a9a', 'f2f6ff'), ('carnage', '5a0a0a', 'ff2a2a'), ('ultron', '6a7280', 'ff3a3a')]:
        T(pg, f"setSkin('{k}');rosGo('hulk')"); pg.wait_for_timeout(250)
        bg = lambda s: pg.evaluate("s=>getComputedStyle(document.querySelector(s)).backgroundImage", s)
        ok(c2 in bg('.tabs button[aria-pressed=true]') and c1 in bg('#vros .seg button[aria-pressed=true]') and c1 in bg('#vros .rk'), f'{k} : couleurs d’origine')
    T(pg, "setSkin('thanos');rosGo('hulk')"); pg.wait_for_timeout(300); n = "document.querySelectorAll('#vros .rrow.open .s-thanos use').length"
    a = pg.evaluate(n); g = "[...document.querySelectorAll('#vros .rrow.open .s-thanos use')].slice(1).map(u=>u.getAttribute('href')).join()"; o = pg.evaluate(g)
    pg.click('#vros [data-rr="5"]'); pg.wait_for_timeout(200); ok(pg.evaluate(n) == a + 1, 'pierre non allumée')
    ok(pg.evaluate(g).startswith(o + ',') and len(set(pg.evaluate(g).split(','))) == 5, 'ordre des pierres changé en montant de rang')
    ok(pg.evaluate(g).split(',') == [f'#sg-t{i}' for i in range(5)], 'ordre des pierres sur la carte')
    ok(T(pg, "new Set([...Array(12)].map(()=>(SIG().FX.thanos().match(/circle r=.17. fill=.(#\\w+)/g)||[]).join())).size") > 3, 'pierres du toucher toujours dans le même ordre')
    T(pg, "setSkin('deadpool');rosGo('hulk')"); pg.wait_for_timeout(300)
    ok(pg.evaluate("[...document.querySelectorAll('#vros .cap')].every(c=>c.textContent&&c.scrollWidth<=c.clientWidth+1)") and pg.evaluate("document.querySelectorAll('#vros .cap').length") == 31, 'commentaires de Deadpool')
    n = T(pg, "+store.get('dpN',0)"); pg.mouse.click(200, 830); pg.wait_for_timeout(150); ok(T(pg, "+store.get('dpN',0)") == n + 1, 'touchers de Deadpool non gardés')
    g = T(pg, "[...Array(1000)].map(()=>SIG().FX.deadpool(200,400)).join('')")
    ok(all(x in g for x in ['200. J’appelle', '500 ! Va voir', '1000. OK']), 'paliers de Deadpool')
    PX = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    for k, i in zip(K, ids):
        T(pg, f"PH.set('{i}','{PX}');setSkin('{k}');wmApply()")
        ok(pg.evaluate("(()=>{const w=document.getElementById('wm');return !w.hidden&&w.style.backgroundImage.includes('data:image')})()"), f'{k} : pas de filigrane')
    T(pg, "setView('set')"); pg.evaluate("document.querySelectorAll('#vset details').forEach(d=>d.open=true)")
    pg.click('#tapg button[aria-pressed=true]'); pg.wait_for_timeout(1200); pg.mouse.click(200, 830); pg.wait_for_timeout(150)
    ok(not pg.evaluate("!!document.querySelector('#sigfx svg')") and T(pg, "store.get('tapOn',true)") is False, 'effet non coupé')
    T(pg, "setSkin('neon');setView('ros')"); ok(not pg.evaluate("document.querySelector('.sigl')||document.documentElement.classList.contains('sig')"), 'signature restée'); ok(not pg.errs, pg.errs)

@test('Réglages : onglets et décor sur une ligne')
def _(b):
    DB.clear(); DB['B'] = {'name': 'Bob', 'p': {'ros': {}, 'at': 1}}
    pg = page(b); login(pg, 'alice@x'); pg.click('.tophd [data-grp="set"]'); pg.wait_for_timeout(300)
    vis = lambda: pg.evaluate("[...document.querySelectorAll('#vset .setsec')].filter(e=>e.getClientRects().length).map(e=>e.dataset.sk)")
    for t, L in [('vue', ['app', 'dec', 'aff']), ('cpt', ['prof', 'notif', 'ph', 'ro']), ('opt', ['dem', 'eq', 'ca']), ('aid', ['aide'])]:
        pg.click(f'#settabs [data-stab={t}]'); pg.wait_for_timeout(150); ok(vis() == L, f'{t} : {vis()}')
    pg.reload(); pg.wait_for_timeout(2500); T(pg, "setView('set')"); ok(vis() == ['aide'], 'onglet non retenu')
    tot = pg.evaluate("document.querySelectorAll('#vset .setsec').length"); ok(tot == 11, f'{tot} rubriques')
    T(pg, "setTab('vue')"); pg.evaluate("document.querySelectorAll('#vset details').forEach(d=>d.open=true)")
    for g, v in [('wmg', 'wmOn'), ('bgmg', 'bgmOn'), ('tapg', 'tapOn')]:
        for att in (False, True):
            pg.click(f'#{g} button[aria-pressed=true]'); pg.wait_for_timeout(80); ok(T(pg, v) is att, f'{g} : bascule vers {att}')
    for w in (360, 390, 844):
        pg.set_viewport_size({'width': w, 'height': 800}); pg.wait_for_timeout(200)
        y = pg.evaluate("['wmg','bgmg','tapg'].map(i=>{const e=document.getElementById(i),r=e.getBoundingClientRect();return [Math.round(r.top),[...e.querySelectorAll('button,span')].every(x=>x.scrollWidth<=x.clientWidth+1||x.tagName==='SPAN'&&x.offsetWidth<=x.parentNode.clientWidth)]})")
        ok(len({a for a, _ in y}) == 1 and all(c for _, c in y), f'décor à {w} : {y}'); ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), f'déborde à {w}')
    ok(not pg.errs, pg.errs)

@test('Version amis : inscription avec la phrase, roster privé')
def _(b):
    AMIS['on'] = True
    try:
        DB.clear(); pg = page(b, path='amis/')
        ok(pg.evaluate("!document.getElementById('linv').hidden"), 'pas de lien « Je suis invité »')
        pg.click('#linv'); pg.fill('#lem', 'zoe@x'); pg.fill('#lpw', 'secret1'); pg.fill('#lname', 'Zoé'); pg.fill('#lphr', 'Les Trolls t’invitent dans leur GROTTE !')
        pg.click('#lcreate'); pg.wait_for_timeout(2500)
        ok(DB.get('NZ', {}).get('name') == 'Zoé', f'compte non créé {DB}')
        ok(pg.evaluate("document.getElementById('login').hidden"), 'écran de connexion resté')
        ok(T(pg, 'FB.players.length') == 0, 'liste des joueurs non vide')
        ok(not T(pg, "TRO.some(f=>Array.isArray(f[1])&&f[1].some(t=>t[0]==='duo'))"), 'trophée Duo présent')
        ok(pg.evaluate("document.getElementById('pbtn').getClientRects().length>0"), 'rond absent')
        pg.click('#pbtn'); pg.wait_for_timeout(300); ok(pg.evaluate("!document.getElementById('pmenu').hidden"), 'menu Mon compte absent')
        pg.click('[data-pmout]'); pg.wait_for_timeout(1800)
        ok(not pg.evaluate("document.getElementById('login').hidden"), 'pas déconnecté')
        pg.click('#linv'); pg.fill('#lem', 'yan@x'); pg.fill('#lpw', 'secret1'); pg.fill('#lname', 'Yan'); pg.fill('#lphr', 'mauvaise phrase')
        pg.click('#lcreate'); pg.wait_for_timeout(2500)
        ok('NY' not in DB, 'compte créé avec une mauvaise phrase')
        ok('incorrecte' in pg.evaluate("document.getElementById('lmsg').textContent"), 'pas de message d’erreur')
        ok(not pg.errs, pg.errs)
    finally:
        AMIS['on'] = False

@test('Goldpool Awards : secrets, hors paliers, remarques de Deadpool')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun{display:none!important}')
    pg.evaluate('Date.prototype.getHours=()=>12')
    T(pg, "STATS.f.push('th:deadpool','th:loki');ros={hulk:[2,0,1],goldpool:[2,0,1],platinumpool:[2,0,1],deadpool:[2,0,1]};savePrefs();1"); T(pg, "trophyCheck();setSkin('loki');setView('tro')"); pg.wait_for_timeout(600)
    txt = lambda: pg.evaluate("document.querySelector('#vtro').textContent")
    T(pg, "STATS.f=STATS.f.filter(x=>x!=='th:deadpool');ros.platinumpool=[3,0,1];thCheck(true)"); ok(not T(pg, "thOpen('deadpool')"), 'Deadpool débloqué en R3')
    T(pg, "ros.platinumpool=[4,0,1];thCheck(true)"); ok(T(pg, "thOpen('deadpool')"), 'Platinumpool R4 ne débloque pas Deadpool')
    F = T(pg, "[...N.keys()].find(i=>(tierInfo(i)||{}).t==='F')"); S = T(pg, "[...N.keys()].find(i=>(tierInfo(i)||{}).t==='S')")
    mx, cnt = T(pg, 'troMax()'), T(pg, 'troCount()')
    ok('Goldpool Awards' not in txt() and not pg.query_selector('#vtro .dpq'), 'catégorie visible trop tôt')
    T(pg, f"ros['{F}']=[5,0,1];dpTick()"); ok(not T(pg, "STATS.f.includes('gpf')"), 'badge gagné sans le thème')
    T(pg, "setSkin('deadpool');setView('tro')"); pg.wait_for_timeout(2400)
    ok('dévoilée' in pg.evaluate("document.querySelector('#trtoast').textContent"), 'annonce de la catégorie')
    ok('Goldpool Awards' in txt() and 'Mauvais goût' in txt(), 'catégorie non dévoilée')
    ok(not any(x in txt() for x in ['Insomniaque', 'Bande à part', 'Fidèle malgré', 'Doigt agité']) and pg.evaluate("document.querySelectorAll('.gpa .trb').length") == 1, 'autres secrets visibles')
    ok(T(pg, 'troMax()') == mx and mx == 96 and T(pg, 'troCount()') <= cnt + 6, 'paliers Diamant modifiés')
    ok(pg.evaluate("document.querySelectorAll('#vtro .dpq').length") == 6, 'remarques sur les trophées')
    T(pg, "ros['deadpool-x-force']=[1,0,1];dpTick()"); ok(not T(pg, "STATS.f.includes('gpb')"), 'Bande à part sans Venompool')
    ok('Persévérant' not in txt(), 'Persévérant visible'); T(pg, 'trophyCheck()'); c0 = T(pg, 'troCount()'); T(pg, "statAdd('f','dpegg');trophyCheck()"); pg.wait_for_timeout(300)
    ok(T(pg, 'troCount()') == c0 and pg.evaluate("[...document.querySelectorAll('.gpa .trb')].some(x=>x.textContent.includes('Persévérant'))"), 'Persévérant dans Goldpool Awards')
    T(pg, "ros.venompool=[1,0,1];store.set('dpN',99);store.set('dpDays',{d:locD(new Date(Date.now()-864e5)),n:6});dpTick()"); pg.wait_for_timeout(2300)
    ok(T(pg, "STATS.f.includes('gpb')&&STATS.f.includes('gpfi')"), 'Bande à part ou Fidèle')
    T(pg, "troFiche('gpb')"); pg.wait_for_timeout(200); ok(pg.evaluate("document.querySelectorAll('#trfi .trfr').length") == 1, 'fiche du badge'); pg.click('[data-trfx]')
    T(pg, f"ros['{F}']=[4,0,1];ros['{S}']=[1,0,1];rosGo('{F}')"); pg.wait_for_timeout(400); pg.click('#vros [data-rr="5"]'); pg.wait_for_timeout(250)
    ok('On doit parler' in pg.evaluate("document.querySelector('#dpsay').textContent") and pg.evaluate("document.querySelector('#vros .rrow.open .cap').textContent") == 'F en R5 ?! On doit parler.', 'réaction au F en R5')
    ok('Un S en R1' in pg.evaluate("document.querySelector('#vros').textContent"), 'S laissé R1')
    ok(pg.evaluate("[...document.querySelectorAll('#vros .cap')].every(c=>c.scrollWidth<=c.clientWidth+1)"), 'remarque coupée')
    ok(all(T(pg, "(()=>{const s=SIG();return [...N.keys()].flatMap(i=>[1,2,3,4,5,6].map(r=>s.sig('deadpool',r,0,0,[nameOf(i),(tierInfo(i)||{}).t,r,r%5,i.length%2]))).every(h=>/class=.cap.>[^<]{5,42}</.test(h))})()") for _ in [0]), 'remarque vide ou trop longue')
    ok(not pg.errs, pg.errs)

@test('Mini-jeu du bouclier : rebonds, record, badge secret')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun{display:none!important}')
    T(pg, "STATS.f.push('th:capam','th:loki');ros={hulk:[2,0,1]};savePrefs();trophyCheck();setSkin('loki');setView('ros')"); pg.wait_for_timeout(300)
    hid = lambda i: pg.evaluate("i=>document.getElementById(i).hidden", i)
    ok(hid('bcl'), 'bouclier visible sans le thème'); T(pg, "setSkin('capam')"); pg.wait_for_timeout(200); ok(not hid('bcl'), 'bouclier absent')
    q = pg.evaluate("(()=>{const r=s=>document.querySelector(s).getBoundingClientRect(),b=r('#bcl'),t=r('.tabs'),u=r('.subtabs');return [Math.abs(b.left+b.width/2-innerWidth/2),b.top-t.bottom,u.top-b.bottom,u.top]})()")
    ok(q[0] < 1.5 and q[1] >= 0 and q[2] >= 0, f'place du bouclier {q}')
    T(pg, "setSkin('loki')"); pg.wait_for_timeout(150); ok(q[3] - pg.evaluate("document.querySelector('.subtabs').getBoundingClientRect().top") > 60, 'place gardée sans le thème'); T(pg, "setSkin('capam')"); pg.wait_for_timeout(150)
    T(pg, "setView('teams')"); pg.wait_for_timeout(150); ok(hid('bcl'), 'bouclier hors de Mon roster'); T(pg, "setView('tro')"); pg.wait_for_timeout(200)
    ok('Mini-jeux' not in pg.evaluate("document.querySelector('#vtro').textContent"), 'catégorie visible trop tôt'); T(pg, "setView('ros')"); pg.wait_for_timeout(200)
    y0 = pg.evaluate("document.querySelector('.subtabs').getBoundingClientRect().top")
    pg.click('#bcl'); pg.wait_for_timeout(200); ok(pg.evaluate("document.querySelector('.subtabs').getBoundingClientRect().top") == y0, 'la page saute au lancement'); ok(not hid('bcg') and T(pg, 'BC.on'), 'partie non lancée')
    T(pg, "BC.x=200;BC.y=300;BC.dx=0;BC.dy=1;bcHit(200,300)"); ok(T(pg, 'BC.n') == 0, 'renvoi en haut de l’écran')
    T(pg, "for(let i=0;i<12;i++){BC.x=200;BC.y=innerHeight*.6;BC.dx=0;BC.dy=1;bcHit(200,BC.y)}"); ok(T(pg, 'BC.n') == 12 and T(pg, 'BC.dy') < 0, 'renvoi dans la moitié basse')
    wear = "[...document.querySelectorAll('#bcj .bcw>g')].filter(g=>g.style.display!=='none').length"
    ok(pg.evaluate("document.getElementById('bcj').dataset.m") == '1' and pg.evaluate(wear) == 2, 'métal ou usure à 12 renvois')
    ok(T(pg, "(()=>{const r=[];for(const n of [0,9,10,19,20,29,30,66]){bcDress(n);r.push($('#bcj').dataset.m+':'+"+wear.replace('document.querySelectorAll','document.querySelectorAll')+")}bcDress(12);return r.join()})()") == '0:0,0:11,1:0,1:11,2:0,2:11,3:0,3:12', 'métaux et réparations')
    pg.evaluate("document.querySelectorAll('#sigfx svg').forEach(x=>x.remove())"); pg.mouse.click(200, 250); pg.wait_for_timeout(120)
    ok(not pg.evaluate("!!document.querySelector('#sigfx svg')"), 'effet de toucher pendant le jeu')
    T(pg, "BC.x=200;BC.dx=0;BC.dy=1;BC.y=innerHeight+30"); pg.wait_for_timeout(400); ok(not hid('bce') and T(pg, "store.get('capRec',0)") == 12, 'fin de partie ou record')
    pg.click('#bca'); pg.wait_for_timeout(150); ok(T(pg, 'BC.n') == 0 and T(pg, 'BC.on'), 'rejouer'); pg.click('#bcx'); pg.wait_for_timeout(150); ok(hid('bcg') and not hid('bcl') and pg.evaluate("document.getElementById('bcl').dataset.m") == '1', 'quitter')
    import struct, zlib
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    png = b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', 60, 40, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress((b'\0' + b'\x20\xc0\x40' * 60) * 40)) + ch(b'IEND', b'')
    ok(pg.evaluate("document.querySelectorAll('#bcl image,#bcj image').length") == 0, 'image par défaut')
    pg.set_input_files('#bcimf', {'name': 'x.png', 'mimeType': 'image/png', 'buffer': png}); pg.wait_for_timeout(400)
    ok(pg.evaluate("document.querySelectorAll('#bcl image,#bcj image').length") == 2 and 'installée' in pg.evaluate("document.querySelector('#bcimn').textContent"), 'image du joueur')
    ok(pg.evaluate("[...document.querySelectorAll('#bcj [stroke^=url]')].every(e=>document.querySelector('#bcj '+e.getAttribute('stroke').slice(4,-1)))"), 'dégradés du bouclier')
    pg.set_input_files('#bcimf', {'name': 'x.txt', 'mimeType': 'image/png', 'buffer': b'non'}); pg.wait_for_timeout(300); ok('ne passe pas' in pg.evaluate("document.querySelector('#bcimn').textContent"), 'fichier illisible')
    pg.wait_for_timeout(2600); ok(hid('bcimr') and pg.evaluate("document.querySelectorAll('#bcl image').length") == 1, 'réglage encore visible une fois l’image en place')
    pg.wait_for_timeout(1200); ok('Mini-jeux' in pg.evaluate("document.querySelector('#trtoast').textContent"), 'annonce de la catégorie')
    T(pg, "setView('tro')"); pg.wait_for_timeout(300); x = pg.evaluate("document.querySelector('#vtro').textContent")
    ok('Toute la journée' in x and 'Goldpool' not in x and T(pg, 'troMax()') == 96, 'badge, autre secret ou paliers'); ok(not pg.errs, pg.errs)

@test('Duel : deux affiches quand les meilleurs sont de la même classe')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    T(pg, """(()=>{tagData();const g=(t,c)=>[...N.keys()].find(i=>starMax(i)===7&&classOf(i)===c&&tagsOf(i).includes(t)&&!tagsOf(i).includes(t==='Héros'?'Méchant':'Héros'));window.DQT=[g('Héros','Science'),g('Méchant','Science'),g('Héros','Techno'),g('Méchant','Virtuose')];
      STATS.f.push('th:science','th:techno','th:virtuose');ros={};DQT.forEach((i,k)=>ros[i]=[3,0,[90000,80000,50000,70000][k]]);savePrefs();store.set('duelDiff',true);setSkin('duel');setView('set');setTab('vue');renderThg()})()"""); pg.wait_for_timeout(400)
    pg.evaluate("document.querySelectorAll('#vset details').forEach(d=>d.open=true)"); q = pg.evaluate('DQT'); p = lambda: T(pg, '[...duelPick()]')
    ok(p() == [q[0], q[3]], f'première affiche {p()} {q}'); ok(pg.query_selector('#dueln') and 'Retouche' in pg.evaluate("document.querySelector('#duelcfg').textContent"), 'affiche ou aide absente')
    n = pg.inner_text('#dueln'); pg.click('#thg [data-skin=duel]'); pg.wait_for_timeout(200); ok(p() == [q[2], q[1]] and pg.inner_text('#dueln') != n, f'deuxième affiche {p()}')
    pg.click('#thg [data-skin=duel]'); pg.wait_for_timeout(200); ok(p() == [q[0], q[3]], 'retour à la première')
    T(pg, "store.set('duelDiff',false);duelCfg()"); ok(p() == [q[0], q[1]] and 'Retouche' not in pg.evaluate("document.querySelector('#duelcfg').textContent"), 'sans classes différentes')
    ok(not pg.errs, pg.errs)

@test('Pack : tout exporter dans un seul fichier, puis le relire')
def _(b):
    import json as J
    px = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    T(pg, f"setPhoto('hulk','{px}');setPhoto('namor','{px}');ABFR={{hulk:[['Titre','Texte']]}};store.set('bcImg','{px}');setView('set');setTab('cpt')"); pg.wait_for_timeout(300)
    pg.evaluate("Object.defineProperty(navigator,'canShare',{value:undefined,configurable:true});document.querySelector('[data-sk=ph]').open=true")
    with pg.expect_download() as d: pg.click('[data-pexp]')
    raw = open(d.value.path()).read(); o = J.loads(raw); ok(d.value.suggested_filename.endswith('.json') and o['type'] == 'pack-mcoc' and {'hulk', 'namor'} <= set(o['photos']) and o['bouclier'] == px and o['abfr']['hulk'], 'contenu du pack')
    p2 = page(b, online=False); ok(T(p2, "store.get('bcImg','')") == '', 'appareil neuf')
    p2.set_input_files('#pack', {'name': 'p.json', 'mimeType': 'application/json', 'buffer': raw.encode()}); p2.wait_for_timeout(900)
    ok(T(p2, "!!photo('hulk')&&!!photo('namor')&&!!ABFR.hulk") and T(p2, "store.get('bcImg','')") == px and p2.evaluate("document.querySelectorAll('#bcl image').length") == 1, 'pack relu')
    T(p2, "STATS.f.push('th:capam');setSkin('capam')"); p2.wait_for_timeout(200); ok(p2.evaluate("document.getElementById('bcimr').hidden"), 'réglage visible après import du pack')
    o['bouclier'] = 'data:image/svg+xml,<svg onload=x>'; T(p2, "store.set('bcImg','')"); p2.set_input_files('#pack', {'name': 'p.json', 'mimeType': 'application/json', 'buffer': J.dumps(o).encode()}); p2.wait_for_timeout(600)
    ok(T(p2, "store.get('bcImg','')") == '', 'image douteuse acceptée'); ok(not pg.errs and not p2.errs, pg.errs + p2.errs)

@test('Portrait : recadrer une capture d’écran')
def _(b):
    import base64
    pg = page(b, online=False)
    png = base64.b64decode(pg.evaluate("(()=>{const c=document.createElement('canvas');c.width=600;c.height=1300;const g=c.getContext('2d');g.fillStyle='#00f';g.fillRect(0,0,600,1300);g.fillStyle='#f00';g.fillRect(100,900,90,90);return c.toDataURL().split(',')[1]})()"))
    def pick(buf):
        if not pg.query_selector('#tph'): pg.evaluate("document.body.insertAdjacentHTML('beforeend','<input type=file id=tph data-ph=hulk>')")
        pg.set_input_files('#tph', {'name': 'c.png', 'mimeType': 'image/png', 'buffer': buf}); pg.wait_for_timeout(400)
    pick(png); ok(pg.query_selector('#crop'), 'recadrage non ouvert')
    pg.click('#crop .crf [data-crx]'); ok(not pg.query_selector('#crop') and not T(pg, "photo('hulk')"), 'Annuler a gardé une image')
    pick(png); ok(pg.query_selector('#crop'), 'même image impossible à reprendre')
    q = pg.evaluate("(()=>{const r=document.querySelector('#crc').getBoundingClientRect();return [r.left,r.top,r.width]})()"); ok(q[0] >= 0 and q[0] + q[2] <= 390, 'carré hors écran')
    k = q[2] / 600; x, y = q[0] + 300 * k, q[1] + 300 * k
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x, y - 295 * k, steps=5); pg.mouse.up()
    for _ in range(3): pg.mouse.move(q[0] + 145 * k, y); pg.mouse.wheel(0, -254); pg.wait_for_timeout(60)
    pg.click('[data-crok]'); pg.wait_for_timeout(300)
    px = pg.evaluate("(async u=>{const i=new Image();i.src=u;await i.decode();const c=document.createElement('canvas');c.width=i.width;c.height=i.height;const g=c.getContext('2d');g.drawImage(i,0,0);return [i.width,i.height,...g.getImageData(Math.round(i.width*145/600),80,1,1).data]})(__T(\"photo('hulk')\"))")
    ok(px[:2] == [160, 160] and px[2] > 200 and px[4] < 60, f'mauvais cadrage {px}')
    pick(b'pas une image'); ok('ne s’ouvre pas' in pg.evaluate("document.querySelector('#crop').textContent"), 'image illisible non signalée')
    pg.keyboard.press('Escape'); ok(not pg.query_selector('#crop'), 'Échap'); ok(not pg.errs, pg.errs)

@test('Bouclier : un record de 30 fait avant donne l’or sans rejouer')
def _(b):
    pg = page(b, online=False); T(pg, "store.set('capRec',30);STATS.f.push('mj:cap:10','mj:cap:25');store.set('stats',STATS);store.set('troSeen',Object.assign(store.get('troSeen',{})||{},{mjcap:1}))")
    pg.reload(); pg.wait_for_timeout(6500)
    ok(T(pg, "STATS.f.includes('mj:cap:30')") and T(pg, "(store.get('troSeen',{})||{}).mjcap") == 2, 'or non donné'); ok(not pg.errs, pg.errs)

@test('Visite : onglets réduits et thème de l’autre joueur')
def _(b):
    DB['B'] = {'name': 'Bob', 'p': {'ros': {'storm': [3, 0, 1000], 'hulk': [2, 0, 900]}, 'teams': [{'name': 'X', 'm': ['storm']}], 'st': {'f': ['th:deadpool']}, 'sk': 'deadpool', 'at': 1}}
    pg = page(b); login(pg, 'alice@x'); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    vis = lambda: pg.evaluate("[...document.querySelectorAll('.tabs button')].filter(x=>x.offsetParent).map(x=>x.textContent)")
    skin = lambda: pg.evaluate("document.documentElement.dataset.skin||'neon'")
    T(pg, "STATS.f.push('th:loki');setSkin('loki');setView('map')"); pg.wait_for_timeout(900)
    ok(DB['A']['p'].get('sk') == 'loki', 'thème non partagé'); ok(vis() == ['Explorer', 'Mes champions', 'Index'], f'onglets chez moi {vis()}')
    n = T(pg, "+store.get('dpN',0)||0"); T(pg, "viewPlayer('B')"); pg.wait_for_timeout(500)
    ok(vis() == ['Champions', 'Trophées'] and T(pg, 'view') == 'ros', f'onglets en visite {vis()}'); ok(skin() == 'deadpool' and T(pg, "store.get('skin','')") == 'loki', f'thème en visite {skin()}')
    bar = pg.evaluate("document.querySelector('#pbar').textContent"); ok('Deadpool' in bar and '🔒' in bar, f'thème non annoncé {bar}')
    ok(not pg.evaluate("[...document.querySelectorAll('.setb[data-grp],#q')].some(x=>x.offsetParent)"), 'réglages ou recherche visibles')
    pg.mouse.click(200, 800); pg.wait_for_timeout(300); ok(T(pg, "+store.get('dpN',0)||0") == n, 'touchers comptés en visite')
    pg.click('.tabs [data-grp=tro]'); pg.wait_for_timeout(300); ok(T(pg, 'view') == 'tro', 'trophées'); pg.click('.tabs [data-grp=tro]'); pg.wait_for_timeout(200); ok(T(pg, 'view') == 'tro', 'deuxième toucher sur Trophées')
    pg.click('.tabs [data-grp=champ]'); pg.wait_for_timeout(300); ok(T(pg, 'view') in ('ros', 'teams', 'prio', 'stat'), 'retour aux champions')
    T(pg, 'viewPlayer(null)'); pg.wait_for_timeout(500); ok(skin() == 'loki' and T(pg, 'view') == 'map' and vis() == ['Explorer', 'Mes champions', 'Index'], f'retour {skin()} {vis()}')
    T(pg, "viewPlayer('B')"); pg.wait_for_timeout(300); T(pg, "setView('glo')"); pg.wait_for_timeout(400); ok(not T(pg, 'FB.viewing') and T(pg, 'view') == 'glo' and skin() == 'loki', 'sortie de la visite')
    DB['B']['p'].pop('sk'); pg.reload(); pg.wait_for_timeout(3500); T(pg, "viewPlayer('B')"); pg.wait_for_timeout(400); ok(skin() == 'loki', 'joueur sans thème connu')
    pg.wait_for_timeout(800); ok(DB['A']['p'].get('sk') == 'loki' and not pg.errs, pg.errs)

@test('Liste : tri Obtenu et sens du tri')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    T(pg, "ros={hulk:[3,0,1],storm:[2,0,1]};savePrefs();setView('list')"); pg.wait_for_timeout(500)
    ids = lambda: pg.evaluate("[...document.querySelectorAll('#vlist .row')].map(r=>r.dataset.open)")
    heads = lambda: pg.evaluate("[...document.querySelectorAll('#vlist .pgrp')].map(h=>h.textContent.trim())")
    a = ids(); pg.click('#vlist [data-lrev]'); ok(ids() == a[::-1], 'nom inversé'); pg.click('#vlist [data-lrev]')
    pg.click('#vlist [data-lsort=own]'); ok(set(ids()[:2]) == {'hulk', 'storm'} and len(ids()) == len(a) and heads()[0].startswith('Obtenus · 2'), f'tri obtenu {heads()}')
    pg.click('#vlist [data-lrev]'); ok(set(ids()[-2:]) == {'hulk', 'storm'} and heads()[0].startswith('Pas encore'), 'obtenu inversé')
    pg.click('#vlist [data-lsort=note]'); h = heads(); pg.click('#vlist [data-lrev]'); ok(heads() == h[::-1] and 'Catégorie S' in heads()[0], f'note inversée {h}')
    ok(pg.evaluate("(()=>{const b=document.querySelector('#vlist [data-lrev]').getBoundingClientRect();return b.right<=innerWidth&&b.width>=44})()"), 'flèches hors écran'); ok(not pg.errs, pg.errs)

@test('Phénix : déblocage par Phénix ou Phénix noir, plus par Jean Grey')
def _(b):
    pg = page(b, online=False)
    for i, w in (('jean-grey', False), ('madelyne-pryor', False), ('phoenix', True), ('dark-phoenix', True)):
        T(pg, f"STATS.f=STATS.f.filter(x=>x!=='th:jean');ros={{'{i}':[4,0,1]}};thCheck(true)"); ok(T(pg, "thOpen('jean')") == w, f'{i} : {not w}')
    ok(T(pg, "THX.jean[0]") == 'Phénix' and not pg.errs, pg.errs)

@test('Thèmes vivants : les animations tournent vraiment')
def _(b):
    pg = page(b, online=False); T(pg, "STATS.f.push(...[...SIGK].map(x=>'th:'+x));ros={hulk:[5,0,1],thor:[3,0,1]};savePrefs();setView('ros')")
    an = lambda: pg.evaluate("[...new Set(document.getAnimations({subtree:true}).map(a=>a.animationName||''))]")
    for k, w in (('doom', 'sgfl'), ('ghost', 'sgfl'), ('jean', 'sgfl'), ('panther', 'sgpu'), ('surfer', 'sgpu'), ('scarlet', 'sgpu'), ('storm', 'sg5pl'), ('ultron', 'uh5_'), ('starlord', 'sgeq')):
        T(pg, f"setSkin('{k}')"); pg.wait_for_timeout(250); ok(any(x.startswith(w) for x in an()), f'{k} figé')
    T(pg, "setSkin('spider')"); pg.wait_for_timeout(250); ok(not any(x in an() for x in ('sgfl', 'sgpu')), 'animations inutiles')

@test('Liste : pastille des champions absents en 7★')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}'); T(pg, "setView('list')"); pg.wait_for_timeout(400)
    g = lambda i: pg.evaluate("i=>{const e=document.querySelector(`#vlist .row[data-open=\"${i}\"] .stm`);return e?e.firstChild.textContent:''}", i)
    ok([g(i) for i in ('wolverine', 'quake', 'doombot-tech', 'hulk')] == ['6★', '5★', '2★', ''], 'pastilles')
    ok(T(pg, "[...N.keys()].filter(i=>starMax(i)===2).length") == 30, 'bots 2★')
    ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth") and not pg.errs, pg.errs)

@test('Classes : logos en portrait, nom et logo en paysage')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}'); T(pg, "ros={hulk:[3,0,1]};savePrefs();setView('ros')"); pg.wait_for_timeout(300)
    def st(): return pg.evaluate("[...document.querySelectorAll('.ctabs,.clsr')].filter(x=>x.offsetParent).flatMap(x=>[...x.querySelectorAll('button')].filter(b=>b.querySelector('.cln')).map(b=>[!!b.querySelector('svg'),b.querySelector('.cln').offsetWidth>5,b.scrollWidth<=b.clientWidth+1,b.getBoundingClientRect().height>=38]))")
    for land in (False, True):
        pg.set_viewport_size({'width': 844, 'height': 390} if land else {'width': 390, 'height': 844}); pg.wait_for_timeout(400)
        for v in ('ros', 'list', 'vimm'[1:], 'rel'):
            T(pg, f"setView('{v}')"); pg.wait_for_timeout(250); L = st()
            ok(all(x == [True, land, True, True] for x in L) and (len(L) == 6 or v in ('imm', 'rel')), f'{v} paysage={land} {L}')
        ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), 'débordement')
    ok(not pg.errs, pg.errs)

@test('Mon roster : 6★, bots 2★ et fichier de mise à jour')
def _(b):
    DB.clear(); DB['B'] = {'name': 'Bob', 'p': {'ros': {'storm': [3, 0, 1]}, 'r6': {'wolverine': [5, 1, 15000]}, 'b2': ['doombot-tech'], 'at': 1}}
    pg = page(b); login(pg, 'alice@x'); pg.wait_for_timeout(900); pg.add_style_tag(content='#thun,#trtoast{display:none!important}')
    T(pg, "ros={hulk:[3,0,1000],storm:[2,0,900]};savePrefs();setView('ros');renderRos()"); pg.wait_for_timeout(300)
    star = lambda k: (pg.click(f'#vros [data-rstar="{k}"]'), pg.wait_for_timeout(120))
    rows = lambda: pg.evaluate("[...document.querySelectorAll('#vros [data-red]')].map(x=>x.dataset.red)")
    # ajout depuis la Liste : on y reste, et un champion absent en 7★ n'est proposé qu'en 6★
    ok(pg.evaluate("[...document.querySelectorAll('#vros [data-rstar]')].map(x=>x.dataset.rstar).join()") == '0,7,6,2' and pg.evaluate("document.querySelector('#rf').getBoundingClientRect().bottom<=document.querySelector('#vros [data-rstar]').getBoundingClientRect().top"), 'Tous à gauche, sous la recherche')
    pg.click('#vros [data-rlist]'); pg.wait_for_timeout(300); ok(T(pg, 'view') == 'list' and 'pas encore' in pg.inner_text('#vlist .pgrp').lower(), 'Liste sur les manquants')
    pg.click('#vlist [data-rosadd=wolverine]'); ok(pg.evaluate("[...document.querySelectorAll('#addm [data-ad=s]')].map(x=>x.textContent).join()") == '6★', 'étoiles proposées')
    pg.click('#addm [data-ad=r][data-v="3"]'); pg.click('#addm [data-addgo]'); pg.wait_for_timeout(200); ok(T(pg, 'view') == 'list' and T(pg, 'ros6.wolverine') == [3, 0, None] and not T(pg, 'ros.wolverine') and not pg.query_selector('#vlist [data-rosadd=wolverine]'), 'ajout 6★')
    na = lambda q: pg.evaluate("q=>document.querySelectorAll(q).length", q)
    pg.evaluate("document.querySelector('#vlist [data-rosadd=magneto],#vlist [data-rosadd=iron-man]').click()"); T(pg, "ADD={id:'iron-man',s:7,r:5,a:4};addDraw()"); ok(na('#addm [data-ad=a]') == 5, 'ascension 7★'); pg.click('#addm [data-ad=s][data-v="6"]'); ok(na('#addm [data-ad=a]') == 2 and T(pg, 'ADD.a') == 1, 'ascension 6★ limitée à 1'); pg.click('#addm [data-addx]')
    pg.click('#vlist [data-rosadd=groot]'); pg.click('#addm [data-addx]'); ok(not T(pg, 'ros6.groot'), 'fermer ajoute')
    pg.click('#vlist [data-bot=sentinelbot-tech]'); ok(T(pg, "bots.has('sentinelbot-tech')") and T(pg, 'fsId') is None, 'bot depuis la Liste'); T(pg, "bots.clear();1")
    pg.click('#vlist [data-open=magneto]'); pg.wait_for_timeout(300); pg.click('#fs [data-fsfav]'); pg.click('#fs [data-rosadd]'); pg.click('#addm [data-addgo]'); pg.wait_for_timeout(200); ok('mon roster' in pg.inner_text('.fsacts') and T(pg, "favs.has('magneto')"), 'ajout depuis la fiche'); T(pg, "delete ros.magneto;delete ros6.magneto;closeFs()")
    T(pg, "setView('ros');setStar(6);rosGo('wolverine')"); pg.wait_for_timeout(200)
    ok(na('#vros button[data-ra]') == 2, 'ascension dans Mon roster')
    pg.click('#vros [data-rr="5"]'); pg.fill('#rpi', '16000'); pg.dispatch_event('#rpi', 'change'); ok(T(pg, 'ros6.wolverine') == [5, 0, 16000], 'rang et IP 6★')
    ok('6★' in pg.inner_text('#vros [data-red=wolverine]') and T(pg, "rk('wolverine')") == '6★ R5', 'pastille 6★')
    ok(not T(pg, "thMeets('wolverine')") and T(pg, "(ros6.loki=[5,0,1],thMeets('loki'))") is False, 'un 6★ ne débloque pas un thème'); T(pg, "delete ros6.loki")
    # le 7★ remplace le 6★
    T(pg, "ros6.photon=[4,0,9000];savePrefs();rosGo('photon')"); pg.click('#vros [data-r7=photon]'); ok(T(pg, 'ros.photon') == [1, 0, None] and not T(pg, 'ros6.photon') and T(pg, 'rosStar') == 7, '7★ à la place du 6★')
    # bots
    star(2); pg.fill('#rf', 'symbio'); pg.wait_for_timeout(100); ok(pg.evaluate("document.querySelectorAll('#vros .botf').length") == 1, 'recherche de bots'); pg.fill('#rf', ''); pg.click('#vros [data-botall=doombot][data-v="2"]'); [pg.click('#vros [data-bot=henchpool-tech]') for _ in range(5)]; ok(T(pg, "[bots.get('doombot-tech'),bots.get('henchpool-tech')]") == [2, 1], 'rangs des bots'); ok(T(pg, 'bots.size') == 7 and T(pg, 'Object.keys(ros).length') == 3, 'bots')
    star(0); ok(set(rows()) == {'hulk', 'storm', 'photon'} | set(T(pg, 'Object.keys(ros6)')), f'Tous {rows()}')
    pg.wait_for_timeout(1500); p = DB['A']['p']; ok(p['r6']['wolverine'] == [5, 0, 16000] and p['b2']['doombot-tech'] == 2 and len(p['b2']) == 7 and 'wolverine' not in p['ros'], 'compte')
    # trophée : or quand on a les 30
    ok(T(pg, "(()=>{const t=TRO[0][1].find(x=>x[0]==='bots');const f=()=>tierOf(t[5](troData()),t[4]);const a=f(),b=bots;bots=new Map(botIds().map(i=>[i,1]));const c=f();bots=b;return [a,c]})()") == [-1, 2], 'trophée des bots')
    # sauvegarde complète
    full = T(pg, 'rosFile()'); ok('"r6"' in full and '"b2"' in full, 'sauvegarde')
    # mise à jour par fichier : rien avant « Appliquer », et annulation
    import json as J
    maj = J.dumps({'type': 'roster-maj', 'r7': {'Hulk': [4, 1, 30000], 'Wolverine': [5, 0, None]}, 'r6': {'Storm': [5, 0, 1], 'Groot': [3, 4, 5000], 'Inconnu': [1, 0, 1]}, 'b2': {'Symbioid (Tech)': 9, 'Doombot (Tech)': 2}})
    av = T(pg, 'JSON.stringify([ros,ros6,[...bots]])')
    ok(not pg.query_selector('#rmaj'), 'bouton retiré')
    T(pg, "setView('opt')") if pg.query_selector('#vopt') else None
    pg.set_input_files('#rimp', {'name': 'm.json', 'mimeType': 'application/json', 'buffer': maj.encode()}); pg.wait_for_timeout(400)
    t = pg.inner_text('.rnote'); ok(T(pg, 'JSON.stringify([ros,ros6,[...bots]])') == av, 'appliqué sans accord'); ok('3 changements' in t and 'Inconnu' in t and '1 6★ ignoré' in t and 'R3 → R4 A1' in t, t)
    pg.click('[data-rmajok]'); pg.wait_for_timeout(300); ok(T(pg, 'ros.hulk') == [4, 1, 30000] and T(pg, 'ros6.groot') == [3, 1, 5000] and not T(pg, 'ros6.storm') and T(pg, "bots.get('symbioid-tech')") == 3 and T(pg, 'ros6.wolverine') == [5, 0, 16000], 'mise à jour')
    pg.click('[data-rundoall]'); pg.wait_for_timeout(300); ok(T(pg, 'JSON.stringify([ros,ros6,[...bots]])') == av, 'annulation')
    # relecture du compte, puis compte écrit par une version plus ancienne : on garde les 6★
    pg.wait_for_timeout(1200); pg.reload(); pg.wait_for_timeout(3000); ok(T(pg, 'ros6.wolverine') == [5, 0, 16000] and T(pg, 'bots.size') == 7, 'relecture')
    DB['A']['p'].pop('r6'); DB['A']['p'].pop('b2'); DB['A']['p']['at'] += 999999; T(pg, 'loadPrefs(true)'); pg.wait_for_timeout(500); ok(T(pg, 'ros6.wolverine') == [5, 0, 16000] and T(pg, 'bots.size') == 7, 'ancienne version')
    # visite : les siens, sans pouvoir y toucher, puis retour aux miens
    T(pg, "viewPlayer('B')"); pg.wait_for_timeout(300); star(2); pg.click('#vros [data-bot=doombot-skill]', force=True); ok(T(pg, '[...bots.keys()]') == ['doombot-tech'] and T(pg, "ros6.wolverine") == [5, 1, 15000], 'visite'); T(pg, 'viewPlayer(null)'); pg.wait_for_timeout(300); ok(T(pg, 'bots.size') == 7 and T(pg, 'ros6.wolverine') == [5, 0, 16000], 'retour')
    ok(pg.evaluate("document.documentElement.scrollWidth<=innerWidth") and not pg.errs, pg.errs)

@test('Thèmes À gagner : le reflet des boutons défile sans raccord')
def _(b):
    pg = page(b, online=False); pg.add_style_tag(content='#thun,#trtoast{display:none!important}'); T(pg, "ros={hulk:[3,0,1]};savePrefs();setView('ros')"); pg.wait_for_timeout(300)
    pos = lambda: pg.evaluate("[...document.querySelectorAll('.tabs button[aria-pressed=true],.subtabs button[aria-pressed=true],.chips button[aria-pressed=true]')].filter(x=>x.offsetParent).map(x=>getComputedStyle(x,'::after').transform)")
    for k in ('fer', 'bronze', 'argent', 'or', 'platine', 'uru', 'titane', 'emeraude', 'rubis', 'diamant'):
        pg.evaluate("k=>{document.documentElement.dataset.skin=k}", k); pg.wait_for_timeout(60); x = pos(); pg.wait_for_timeout(250); y = pos()
        ok(len(x) >= 3 and all(p != q and p != 'none' for p, q in zip(x, y)), f'{k} figé {x[:2]}')
        g = pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--mbd').match(/#[0-9a-f]{6}/g)"); ok(g[0] == g[-1], f'{k} raccord')
    pg.evaluate("document.documentElement.dataset.rmo='1'"); x = pos(); pg.wait_for_timeout(200); ok(x == pos(), 'animations réduites')
    ok(not pg.errs, pg.errs)

if __name__ == '__main__':
    with sync_playwright() as p:
        b = p.chromium.launch()
        for t in TESTS: t(b)
        b.close()
    for n, good, why in results: print(('✓ ' if good else '✗ ') + n + ('' if good else ' — ' + why))
    bad = sum(1 for r in results if not r[1])
    print(f"\n{len(results) - bad}/{len(results)} tests réussis")
    sys.exit(1 if bad else 0)
