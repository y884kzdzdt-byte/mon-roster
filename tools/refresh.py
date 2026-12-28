#!/usr/bin/env python3
"""Rafraîchit les données mcoc.gg de Mon Roster (immunités, débuffs, contres).

Usage : python3 refresh.py INDEX_HTML CHAMPIONS_JSON [DATE_FR]
  CHAMPIONS_JSON : sortie de get_champions (connecteur mcoc.gg) avec les colonnes
  ChampionId,Name,ImmunityName,ImmunityNote,AbilityName,CounterAbilityName
Remplace dans INDEX_HTML les blocs `const EFX=` et `const CTR=`, met à jour la date
« Données relevées sur mcoc.gg le … » et affiche un rapport JSON (nouveaux champions, écarts).
"""
import json, re, sys, unicodedata

IFR={'Poison':'Poison','Bleed':'Saignement','Incinerate':'Incinération','Shock':'Électrocution','Regen Rate Mod.':'Baisse de régénération','Coldsnap':'Coup de froid','Frostbite':'Gelure','Power Drain':'Drain de pouvoir','Armor Break':'Brise-armure','Nullify':'Annulation','Power Burn':'Brûlure de pouvoir','Fate Seal':'Sceau du destin','Special Lock':'Verrou de spéciale','AA Modification':'Baisse de précision des capacités','Heal Block':'Blocage de soins','Power Steal':'Vol de pouvoir','Stagger':'Stagger','Reversed Controls':'Commandes inversées','Armor Shattered':'Armure brisée','Power Lock':'Verrou de pouvoir','Buffs':'Buffs adverses','Tranquilize':'Tranquillisation','Concussion':'Commotion','Neutralize':'Neutralisation','Rupture':'Rupture','Disorient':'Désorientation','Nova Flame':'Flamme Nova','Petrify':'Pétrification','Infuriate':'Exaspération','Intimidate':'Intimidation','Falter':'Défaillance','Wither':'Flétrissement','Slow':'Ralentissement','Suppression':'Suppression','Energy Damage Effects':"Effets de dégâts d'énergie",'Critical Hits':'Coups critiques','Power Sting':'Dard de pouvoir','Spectre':'Spectre','Disintegration':'Désintégration','CPR Modification':'Baisse de gain de pouvoir (combat)','Taunt':'Provocation','Power Burn Damage':'Dégâts de Brûlure de pouvoir','APR Modification':'Baisse de gain de pouvoir (capacités)','Delirium':'Délire','Neuroshock':'Neurochoc','Debuffs':'Débuffs','Degeneration':'Dégénérescence','Stun':'Étourdissement','Weakness':'Faiblesse','Daunted':'Effroi','Enervate':'Épuisement','Exhaustion':'Exténuation','Fatigue':'Fatigue','Crush':'Écrasement','Soul Barb':"Pointe d'âme",'Whiplash':'Coup de fouet','Trauma':'Traumatisme','Damaging Effects':'Effets de dégâts','Non-DOT Debuffs':'Débuffs sans dégâts','Damaging Debuffs':'Débuffs de dégâts'}
DFR={'Bleed':'Saignement','Instant Bleed':'Saignement','Critical Bleed':'Saignement','Poison':'Poison','Instant Poison':'Poison','Incinerate':'Incinération','Instant Incinerate':'Incinération','Shock':'Électrocution','Instant Shock':'Électrocution','Critical Shock':'Électrocution','Static Shock':'Électrocution','Coldsnap':'Coup de froid','Instant Coldsnap':'Coup de froid','Frostbite':'Gelure','Degeneration':'Dégénérescence','Instant Degeneration':'Dégénérescence','Rupture':'Rupture','Instant Rupture':'Rupture','Plasma':'Plasma','Instant Plasma':'Plasma','Disintegration':'Désintégration','Instant Disintegration':'Désintégration','Stun':'Étourdissement','Stun (mid-combo)':'Étourdissement','Armor Break':'Brise-armure','Armor Shattered':'Armure brisée','Heal Block':'Blocage de soins','Power Drain':'Drain de pouvoir','Special Power Drain':'Drain de pouvoir','Power Burn':'Brûlure de pouvoir','Power Lock':'Verrou de pouvoir','Power Steal':'Vol de pouvoir','Power Sting':'Dard de pouvoir','Special Lock':'Verrou de spéciale','Special 1 Lock':'Verrou de spéciale','Special 2 Lock':'Verrou de spéciale','Nullify':'Annulation','Fateseal':'Sceau du destin','Weakness':'Faiblesse','Concussion':'Commotion','Special Concussion':'Commotion','Slow':'Ralentissement','Petrify':'Pétrification','Disorient':'Désorientation','Neutralize':'Neutralisation','Suppression':'Suppression','Taunt':'Provocation','Physical Vulnerability':'Vulnérabilité physique','Energy Vulnerability':"Vulnérabilité à l'énergie",'Vulnerability':'Vulnérabilité','Bleed Vulnerability':'Vulnérabilité aux saignements','Wither':'Flétrissement','Exhaustion':'Exténuation','Cowardice':'Lâcheté','Fear':'Peur','Stagger':'Stagger','Trauma':'Traumatisme','Daunted':'Effroi','Infuriate':'Exaspération','Intimidate':'Intimidation','Falter':'Défaillance','Neuroshock':'Neurochoc','Corrosion':'Corrosion','Debilitate':'Débilitation','Atrophy':'Atrophie','Fragility':'Fragilité','Tranquilize':'Tranquillisation','Marked':'Marquage','Root':'Enracinement','Reverse Controls':'Commandes inversées','Sabotage':'Sabotage','Torment':'Tourment','Undermine':'Sape','Sunder':'Fracture','Crush':'Écrasement','Enervate':'Épuisement','Fatigue':'Fatigue','Hinder':'Entrave','Soul Barb':"Pointe d'âme",'Delirium':'Délire','Panic':'Panique','Stifle':'Étouffement','Ensnare':'Piège','Pulverize':'Pulvérisation','Injury':'Blessure','Sleep':'Sommeil','Spectre':'Spectre','Nova Flame':'Flamme Nova','Acid Burn':'Brûlure acide','Tracking':'Pistage','Pursuit':'Poursuite','Reduce AA':'Baisse de précision des capacités','Reduce Defensive AA':'Baisse de précision des capacités','Reduce Stun AA':'Baisse de précision des capacités','Disarm':'Désarmement','Charm':'Charme','Hex':'Maléfice','Seared':'Brûlé','Unsteady':'Instabilité','Damnation':'Damnation','Battered':'Meurtrissure','Imprison':'Emprisonnement','Shrivel':'Ratatinement','Fumble':'Maladresse','Whiplash':'Coup de fouet','Devolve':'Dévolution','Neurotoxin':'Neurotoxine','Caltrops':'Chausse-trappes','Incinerate Vulnerability':"Vulnérabilité à l'incinération",'Degen Vunlnerability':'Vulnérabilité à la dégénérescence','Disintegration Vunlnerability':'Vulnérabilité à la désintégration'}
SKIP_I={'Purify','Cleanse','Endurance'}

def slug(n):
    n=unicodedata.normalize('NFKD',n).encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+','-',n).strip('-')

def main():
    path,src=sys.argv[1],sys.argv[2]
    date=sys.argv[3] if len(sys.argv)>3 else None
    s=open(path,encoding='utf-8').read()
    data=json.load(open(src,encoding='utf-8'))
    rows=data['data0'] if isinstance(data,dict) else data
    # slugs connus de l'appli : clés de l'ancien EFX + CTR
    old=json.loads(re.search(r'const EFX=(\{.*?\});\n',s).group(1))
    known=set(x for g in old.values() for v in g.values() for x in v)
    mid=re.search(r'const MID=(\{.*?\});',s)
    idmap=json.loads(mid.group(1)) if mid else {}
    known|=set(idmap)
    rev={v:k for k,v in idmap.items()}
    I,IP,D={}, {}, {}
    cab,own,new=[{},{},[]][0],{},[]
    allc=set()
    rec=[]
    for r in rows:
        k=rev.get(str(r['ChampionId'])) or slug(r['Name'])
        rec.append((k,r))
        for a in filter(None,(r.get('CounterAbilityName') or '').split(',')): allc.add(a)
    for k,r in rec:
        if k not in known: new.append(r['Name'])
        ns=[x for x in (r.get('ImmunityName') or '').split(',') if x]
        nt=(r.get('ImmunityNote') or '').split(',') if ns else []
        nt+=['']*(len(ns)-len(nt))
        for n,t in zip(ns,nt):
            if n in SKIP_I or n.startswith('Purify'): continue
            fr=IFR.get(n,n)
            (I if t=='' else IP).setdefault(fr,set()).add(k)
        for a in filter(None,(r.get('AbilityName') or '').split(',')):
            if a in DFR: D.setdefault(DFR[a],set()).add(k)
        c=[x for x in (r.get('CounterAbilityName') or '').split(',') if x]
        if c: cab[k]=c
        o=sorted(set(filter(None,(r.get('AbilityName') or '').split(',')))&allc)
        if o: own[k]=o
    efx={'i':{a:sorted(b) for a,b in I.items() if b},'ip':{a:sorted(b-I.get(a,set())) for a,b in IP.items() if b-I.get(a,set())},'d':{a:sorted(b) for a,b in D.items()}}
    js=json.dumps(efx,ensure_ascii=False,separators=(',',':'))
    s=re.sub(r'const EFX=\{.*?\};\n',lambda m:'const EFX='+js+';\n',s,count=1)
    cj=json.dumps({'c':cab,'o':own},ensure_ascii=False,separators=(',',':'))
    s=re.sub(r'const CTR=\{.*?\};\n',lambda m:'const CTR='+cj+';\n',s,count=1)
    if date: s=re.sub(r'Données relevées sur mcoc\.gg le [^,<]*',f'Données relevées sur mcoc.gg le {date}',s)
    def cnt(e): return {g:sum(len(v) for v in e[g].values()) for g in e}
    open(path,'w',encoding='utf-8').write(s)
    print(json.dumps({'nouveaux_champions':new,'avant':cnt(old),'apres':cnt(efx)},ensure_ascii=False))

if __name__=='__main__': main()
