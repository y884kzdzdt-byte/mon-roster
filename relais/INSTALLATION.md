# Installer le relais de notifications (une seule fois, environ 15 minutes)

Le relais est un petit programme gratuit hébergé par Cloudflare. Il reçoit les évènements de
Mon Roster (Salon, demandes d'avis, 7★, rangs, trophées, nouvelle version) et envoie les
notifications aux téléphones, même appli fermée. Pas de carte bancaire, pas de forfait Blaze.

Plus simple sur un ordinateur. Les noms des menus peuvent varier un peu selon la langue du site.

1. **Créer le compte** : https://dash.cloudflare.com/sign-up (e-mail + mot de passe, offre gratuite).
2. **Créer le Worker** : menu **Workers & Pages** › **Créer** › **Worker** (modèle « Hello World »).
   Nom : `mon-roster-notif`, puis **Déployer**.
3. **Mettre le code** : sur la page du Worker, **Modifier le code**. Efface tout, colle le contenu de
   [`notif.js`](notif.js) (bouton « Raw » sur GitHub, puis tout copier), puis **Déployer**.
4. **Créer le stockage** : menu **Stockage et bases de données** › **KV** › **Créer** :
   nom `mon-roster-notif`.
5. **Relier le stockage** : Worker › **Paramètres** › **Liaisons** › **Ajouter** › **Espace de noms KV**.
   Nom de la variable : `KV` (en majuscules), espace : `mon-roster-notif`. Enregistrer / déployer.
6. **Réveil toutes les 10 minutes** (pour le résumé après les heures calmes) : Worker › **Paramètres** ›
   **Déclencheurs** › **Déclencheurs Cron** › **Ajouter** : `*/10 * * * *`.
7. **Vérifier** : ouvre l'adresse du Worker, du type `https://mon-roster-notif.TON-COMPTE.workers.dev/`.
   La page doit dire « Relais de notifications de Mon Roster : en marche. »
8. **Donner cette adresse à Claude** : elle va dans l'appli (`RELAY`) et active le bouton
   « 🔔 Activer les notifications » dans les Réglages.

## Ensuite, sur chaque téléphone

- **iPhone** (iOS 16.4 ou plus) : dans Safari, **Partager** › **Sur l'écran d'accueil**, puis ouvrir
  Mon Roster depuis son icône. Réglages › Notifications › **Activer les notifications**, accepter.
- **Android / ordinateur** : Réglages › Notifications › **Activer les notifications**, accepter.
- Touche **Envoyer un essai** pour vérifier.

## Bon à savoir

- Seuls les comptes de la version famille (projet Firebase `mon-roster`) peuvent utiliser le relais :
  chaque demande porte le jeton de connexion Firebase, vérifié par le relais.
- Le relais garde seulement les adresses de réception des appareils, les préférences et la
  dernière version annoncée. Le texte des messages ne fait que passer.
- Les clés d'envoi (VAPID) sont créées automatiquement au premier appel et rangées dans le stockage KV.
- Tests hors ligne du relais : `cd relais && npm i http_ece jose && node test.mjs`.
