# Fonctionnement du site

- [Vue d'ensemble](#vue-densemble)
- [Les sources](#les-sources)
- [Le tri des incidents](#le-tri-des-incidents)
- [Les méthodes d'attaque et les failles](#les-méthodes-dattaque-et-les-failles)
- [Les attaquants et MITRE ATT&CK](#les-attaquants-et-mitre-attck)
- [Le français et l'anglais](#le-français-et-langlais)
- [Les pages fabriquées](#les-pages-fabriquées)
- [Les sanctions de la CNIL](#les-sanctions-de-la-cnil)
- [Les contacts et le courrier](#les-contacts-et-le-courrier)
- [Les fichiers](#les-fichiers)
- [Corriger le tri](#corriger-le-tri)
- [Ajouter ou retirer une source](#ajouter-ou-retirer-une-source)
- [L'horloge Cloudflare](#lhorloge-cloudflare)
- [Les clés](#les-clés)
- [Sécurité du dépôt](#sécurité-du-dépôt)
- [Les alertes](#les-alertes)
- [Les versions](#les-versions)
- [Quand quelque chose ne va pas](#quand-quelque-chose-ne-va-pas)
- [Limites connues](#limites-connues)

## Vue d'ensemble

```mermaid
flowchart LR
  H[Horloge Cloudflare<br>minutes 13 et 43] --> G[GitHub Actions]
  P[Modification d'un fichier] --> G
  G --> T[Tests] --> C[Collecte] --> D[Données et pages] --> S[GitHub Pages]
  S -- dernières données --> C
  D -- une fois par jour --> R[Copie dans le dépôt]
  D -- source en panne --> A[Ticket et e-mail]
```

À chaque passage, GitHub :

1. vérifie les règles de tri (`tests/test_collecte.py`). Si un test échoue, tout s'arrête et le site en ligne ne change pas ;
2. reprend les données du site en ligne, plus fraîches que celles du dépôt ;
3. lance `collecte/collecte.py`, qui lit les sources et fabrique les pages. Une source en panne n'arrête pas les autres ;
4. publie le dossier `site` ;
5. une fois par jour seulement, garde une copie des données dans le dépôt, sous le nom « Données du… ».

Cette copie quotidienne évite de gonfler le dépôt avec 48 versions par jour. Si le site en ligne est illisible ou incomplet, la collecte repart de la dernière copie : on perd au pire une journée, que les flux des sources rattrapent en partie.

Le site est fait de pages simples, sans base de données, sans cookie et sans appel à un service extérieur. Il n'y a pas d'intelligence artificielle : le tri suit des règles écrites dans le code.

## Les sources

| Source | Ce qu'on en tire | Rythme |
|---|---|---|
| Flux de presse et sites spécialisés (`collecte/sources.json`) | Incidents et fil d'actualité | Chaque passage |
| Bonjour la fuite | Historique depuis 2024, données touchées, sous-traitants | 6 heures |
| The Record, TechCrunch, SecurityWeek, Help Net Security, NCSC britannique | Articles en anglais : surtout le fil, parfois un incident | Chaque passage |
| Have I Been Pwned | Nombre de comptes touchés, pour des incidents déjà connus | Une fois par jour |
| CERT-FR | Alerte du bandeau et rubrique « Alertes » | Chaque passage |
| Annuaire public des entreprises | Siège et secteur, quand aucune source ne les donne | 120 noms par passage, une fois par nom |
| CNIL, liste des délégués à la protection des données (data.gouv.fr) | Contact à qui écrire après une fuite | Une fois par semaine, ou le lendemain d'un nouvel organisme |
| CNIL, son flux d'actualité | Amendes liées à la sécurité, si l'organisme est nommé | Chaque passage |
| CNIL, sur data.gouv.fr | Violations déclarées : mois, secteurs, données, ampleur, origine | Une vérification par jour, publication en retard de trois mois au moins |
| Ransomware.live | Nombre de revendications, groupe derrière un incident déjà connu, techniques habituelles des groupes | 2 heures |
| Cloudflare Radar | Part des attaques web qui visent la France | Plusieurs fois par jour |
| Catalogue KEV de la CISA | Failles dont l'exploitation est avérée | 6 heures |
| Programme CVE | Gravité de chaque faille (score CVSS) | 250 failles par passage au départ, puis les nouvelles |
| EPSS, de FIRST | Probabilité d'exploitation dans les 30 jours | Une fois par jour |

Le programme respecte `robots.txt` et s'annonce sous le nom `veille-cyber-france`.

**Sources écartées**

- Conditions d'utilisation : Fuites Infos interdit la reprise par un agrégateur, même depuis son flux RSS, sauf accord écrit (contact@fuitesinfos.fr). Elle est dans la liste `retirees` : ses articles sont effacés.
- Sources anglophones : Infosecurity Magazine interdit les robots de collecte, BleepingComputer limite la conservation à un usage personnel, DataBreaches.net et The Register refusent les robots, les conditions de France 24 et de The Next Web sont introuvables.
- Robots refusés : Ouest-France, La Gazette des communes, TICsanté, La Nouvelle République.
- Accès refusé : Le Télégramme, La Voix du Nord, actu.fr, Paris-Normandie, L'Union, Courrier picard, Nord Littoral.
- Flux introuvable ou illisible : Le Parisien, La Montagne, Banque des territoires, Corse-Matin, Var-Matin, La Provence.

## Le tri des incidents

Un article devient un incident s'il annonce une attaque ou une fuite, qu'il touche la France et qu'il ne s'agit pas d'un conseil, d'une étude ou d'un bilan. Sinon, il va dans le fil d'actualité s'il parle de cybersécurité.

- **Organisme** : reconnu dans la liste `organismes.json`, ou déduit du titre.
- **Regroupement** : les articles sur un même organisme, à moins de 30 jours d'écart, forment un seul incident.
- **Doublons** : à chaque passage, deux incidents au même nom, à une espace ou un accent près, sont réunis s'ils ont moins de 30 jours d'écart. L'ancien lien continue de marcher.
- **Lieu** : la ville ou le département cité. Sinon, le siège de l'organisme s'il est connu, montré par un point creux et exclu du classement des départements.
- **Secteur** : celui de l'organisme s'il est connu, sinon déduit des mots du titre, sinon cherché dans l'annuaire des entreprises.
- **Annuaire** : une société n'est retenue que si elle porte exactement ce nom et qu'aucune autre ne peut convenir (`collecte/annuaire.py`). Pour tout rechercher de nouveau, augmentez `VERSION` dans ce fichier.

| Statut | Presse | Fiche de Bonjour la fuite |
|---|---|---|
| Confirmé | L'organisme a reconnu l'incident ou prévenu les personnes | Une capture est jointe, en général le message envoyé aux clients |
| Revendiqué | Seul un pirate l'affirme | La fiche ou son lien parle d'un pirate ou d'un rançongiciel |
| Signalé | On ne peut pas trancher | Elle ne renvoie qu'à un article |

Les fiches que Bonjour la fuite juge douteuses sont écartées.

**Dates impossibles.** Un incident ne peut pas dater de demain. Un jour ou deux d'avance viennent d'un décalage horaire : la date devient celle du jour. Au-delà, c'est une faute d'année dans la source (« 28 décembre 2027 » lu le 1er janvier 2027) : le site recule d'un an.

**Ce que compte l'accueil.** L'histogramme a une barre par jour sur 7 et 30 jours, une barre par semaine sur 90 jours. La somme des barres est toujours le total affiché au-dessus. Un clic sur une barre, un secteur, un département ou une ville filtre exactement les incidents comptés. Le bouton rose annule le filtre. « Une attaque, plusieurs victimes » porte sur 90 jours ; la page de chaque prestataire, elle, remonte à 2024.

## Les méthodes d'attaque et les failles

Le code est dans `collecte/failles.py`.

**Lecture des articles.** Les titres disent rarement comment l'attaquant est entré. Le programme lit donc les articles liés aux incidents, les plus récents d'abord : 40 au plus par passage, 6 au plus par site, avec le délai demandé par chaque site. Il ne lit pas les sites qui refusent les robots ou qui réservent leurs droits de fouille de textes (protocole TDMRep). Il ne garde que la méthode, le numéro des failles et le lien de l'article.

**Méthodes reconnues** : faille logicielle, accès mal protégé, identifiants volés, hameçonnage, rançongiciel, site défiguré, saturation (DDoS), aspiration de données, prestataire piraté.

Le piège principal : presque tous les articles conseillent de se méfier de l'hameçonnage. Les phrases de conseil, de risque et d'hypothèse sont donc ignorées. « Selon le pirate » s'affiche quand seul l'attaquant l'affirme.

Deux autres pièges : un article qui raconte plusieurs piratages, et le rappel d'une attaque ancienne. Le programme suit donc l'organisme dont parle chaque phrase, range la méthode chez la bonne victime, écarte les phrases ambiguës et ignore les rappels du passé. Il ne lit que le corps de l'article, pas les encadrés ni les listes d'autres sujets.

Après un changement de règle, augmentez `VERSION_LECTURE` dans `failles.py` : tous les articles seront relus.

**Lien avec une faille**

| Mention | Sens |
|---|---|
| citée | L'article donne le numéro CVE dans une phrase sur la faille exploitée |
| rapprochée | L'article nomme le logiciel, et une faille de ce logiciel figure au catalogue KEV, pour l'année citée ou depuis moins d'un an |

Un rapprochement est une piste, pas une preuve.

**Les deux mesures**

- **Gravité** (CVSS), de 0 à 10 : les dégâts possibles. À partir de 9, la faille est critique.
- **Risque** (EPSS), en pourcentage : la probabilité que la faille soit exploitée dans les 30 prochains jours.

La base contient les failles exploitées, pas les centaines de milliers de CVE existantes : la plupart ne servent jamais à une attaque.

## Les attaquants et MITRE ATT&CK

Le code est dans `collecte/attaquants.py`.

**Le nom** vient des titres et des articles lus, ou de Ransomware.live. Il est toujours affiché avec sa source, car un pirate peut mentir. Seuls les pseudonymes et les noms de groupes sont repris : un nom de personne n'est jamais cherché. Pour faire reconnaître un nouveau nom partout, ajoutez-le à la liste `CONNUS`.

**Ransomware.live** sert seulement à compléter un incident déjà rapporté ailleurs, à moins de 60 jours d'écart. Une victime citée par un groupe seul n'est jamais ajoutée. Ses conditions interdisent de republier ses données brutes : les noms qui en viennent sont donc absents du fichier Excel.

**Le classement** (`attaquants.html`, une page par attaquant dans `attaquant/`, et un bloc sur l'accueil) porte sur douze mois.

- *Victimes* : le plus grand de deux comptes, les victimes françaises que le groupe revendique sur Ransomware.live (un nombre, jamais leurs noms) ou les incidents du registre. Ils se recoupent, donc on ne les additionne pas.
- *Personnes touchées* : la somme des nombres annoncés. Les chiffres au-delà de 70 millions sont écartés, car ils portent sur le monde entier.
- *Volume annoncé* : lignes de données et gigaoctets, lus dans les titres par `volume()`. Ils ne se comparent pas aux personnes et sont donc montrés à part.
- Un chiffre inconnu reste vide : il ne vaut pas zéro.
- Un même groupe écrit de plusieurs façons (« clop », « Cl0p ») est réuni par `cle_attaquant()`. Pour ajouter un cas : `ALIAS` et `LISIBLES` dans `collecte/attaquants.py`.

**La technique** est déduite de la méthode :

| Méthode | Technique |
|---|---|
| Faille logicielle | T1190 |
| Identifiants volés | T1078 |
| Hameçonnage | T1566 |
| Prestataire piraté | T1199 |
| Rançongiciel | T1486 |
| Site défiguré | T1491.002 |
| Saturation (DDoS) | T1498 |

« Accès mal protégé » et « aspiration de données » n'ont pas de technique : aucune ne convient vraiment. Les « techniques habituelles », dans le bloc des rançongiciels, décrivent un groupe et pas une attaque précise.

## Le français et l'anglais

Le français est la langue par défaut. Les pages anglaises sont dans `site/en/` et utilisent les mêmes programmes et les mêmes données. Le choix FR / EN est gardé dans le navigateur du visiteur.

- **Un texte de page** : modifiez le fichier français dans `site/` et son jumeau dans `site/en/`.
- **Un texte produit par un programme** : il est écrit dans les deux langues, sous la forme `t('français', 'anglais')`.
- **Une valeur des données** (secteur, méthode, type de donnée) : sa traduction est dans la liste `MOTS` de `site/langue.js`. Sans traduction, le français s'affiche.

Les titres français ne sont pas traduits. La version anglaise montre une phrase construite à partir des données, puis le titre d'origine.

Un article en anglais ne crée un incident que s'il cite la France et un organisme que le site connaît déjà. Dans `sources.json`, ces flux portent `"langue": "en"`.

## Les pages fabriquées

`collecte/pages.py` les écrit à chaque passage, en français et en anglais. Elles sont publiées, mais pas gardées dans le dépôt.

| Adresse | Contenu |
|---|---|
| `incident/<identifiant>.html` | Un incident : faits, sources, conseils, lien à partager |
| `prestataire/<nom>.html`, `prestataires.html` | Les clients touchés par un même prestataire |
| `bilan/<année-mois>.html`, `bilans.html` | Le bilan d'un mois, recalculé à chaque passage |
| `flux/secteur-…`, `departement-…`, `prestataire-….xml`, `flux.html` | Les flux RSS ciblés |

Les noms anglais viennent de `site/langue.js`, pour ne pas traduire deux fois. Les conseils sont dans `site/conseils.json`, utilisés aussi par la page « Suis-je concerné ? » (`site/concerne.html`), dont la recherche se fait entièrement dans le navigateur.

Dans les bilans, la comparaison avec les mois passés n'utilise que Bonjour la fuite : le site lit une cinquantaine de sources de plus depuis décembre 2026, et comparer les totaux serait trompeur.

**Le menu** est écrit à deux endroits : dans chaque page de `site/` et `site/en/`, et dans la fonction `page()` de `collecte/pages.py` pour les pages fabriquées. Un test vérifie que les deux sont identiques.

## Les sanctions de la CNIL

`collecte/sanctions.json` contient les amendes vérifiées sur cnil.fr. Une nouvelle amende annoncée par le flux de la CNIL s'ajoute seule à la liste, sans lien avec un incident. Pour la relier, copiez-la dans ce fichier avec l'identifiant de l'incident, visible dans l'adresse de sa page.

Règle à tenir : ne jamais nommer un organisme que la CNIL a choisi de ne pas nommer, même si la presse le fait.

## Les contacts et le courrier

`collecte/dpo.py` lit la liste des délégués à la protection des données (DPO) publiée par la CNIL et garde, dans `site/data/dpo.json`, le contact des organismes du registre. Dans le doute, il ne garde rien :

- **Adresse de service seulement.** `dpo@`, `rgpd@` ou `donnees-personnelles@` passent, `prenom.nom@` jamais. La CNIL rappelle que réutiliser une adresse personnelle engage nos propres obligations RGPD.
- **Un second indice en plus du nom.** Même SIREN, nom présent dans l'adresse du site ou de la messagerie, ou nom long et unique. Sans cela, « Laforêt » renverrait vers une boucherie.
- **Aucun choix au hasard.** Deux contacts possibles : aucun n'est montré.

Pour corriger ou retirer un contact, ajoutez dans `collecte/corrections.json` :

```json
"dpo": {
  "Nom affiché sur le site": {"nom": "NOM OFFICIEL", "ville": "PARIS", "mail": "dpo@exemple.fr"},
  "Organisme mal relié": null
}
```

Pour tout rechercher de nouveau après un changement de règle, augmentez `VERSION` dans `dpo.py`.

Le courrier est dans `site/concerne.js`. Il reste en français sur la version anglaise, car il s'adresse à un organisme français. Ce que le visiteur tape ne quitte pas son navigateur : même le nom cherché depuis l'accueil passe après le `#` de l'adresse, que le navigateur n'envoie pas.

## Les fichiers

| Fichier | Rôle |
|---|---|
| `collecte/collecte.py` | Lecture des sources, tri, chiffres, écriture des données |
| `collecte/failles.py` | Failles, gravité, méthodes d'attaque |
| `collecte/attaquants.py` | Noms des attaquants, techniques MITRE, Ransomware.live |
| `collecte/pages.py` | Pages d'incident, de prestataire, bilans, flux RSS |
| `collecte/annuaire.py` | Siège et secteur, par l'annuaire des entreprises |
| `collecte/dpo.py` | Contacts des délégués à la protection des données |
| `collecte/sanctions.json` | Amendes de la CNIL |
| `collecte/sources.json` | Liste des flux lus et des sources retirées |
| `collecte/organismes.json` | Organismes connus, leur secteur et leur siège |
| `collecte/corrections.json` | Vos corrections |
| `collecte/lieux.json` | Communes et départements, avec leur place sur la carte |
| `site/*.html`, `*.js`, `style.css` | Les pages |
| `site/en/` | Les pages en anglais |
| `site/langue.js` | Traductions et choix de la langue |
| `site/data/registre.json` | Tous les incidents |
| `site/data/incidents.json` | Les 100 derniers jours, pour l'accueil |
| `site/data/chiffres.json` | Statistiques et graphiques |
| `site/data/actualites.json` | Fil d'actualité, sur 30 jours |
| `site/data/failles.json` | Base des failles |
| `site/data/incidents.csv` | Le registre pour Excel |
| `site/data/annuaire.json` | Noms déjà cherchés dans l'annuaire |
| `site/data/dpo.json` | Contacts retenus |
| `site/conseils.json` | Conseils selon les données touchées |
| `outils/alerte.py` | Ouvre et ferme les tickets d'alerte |
| `outils/jour.py` | Dit si la copie du jour reste à faire |
| `outils/horloge.js` | Copie du programme installé chez Cloudflare |
| `tests/test_collecte.py` | Vérification des règles de tri |
| `.github/workflows/mise-a-jour.yml` | Étapes suivies par GitHub |
| `.github/workflows/surveillance.yml` | Vérifie que le site avance |
| `.github/dependabot.yml` | Propose les nouvelles versions des actions |
| `CHANGELOG.md` | Nouveautés de chaque version |
| `outils/versions.py`, `.github/workflows/versions.yml` | Créent les pages Releases |
| `SECURITY.md` | Comment signaler une faille |

`site/data/etat.json` (état des sources) et `site/feed.xml` (flux RSS) sont créés à chaque passage et publiés, mais pas gardés dans le dépôt.

Ne modifiez pas les fichiers de `site/data` : ils sont réécrits à chaque passage.

## Corriger le tri

Dans `collecte/corrections.json`, avec l'adresse d'un article de l'incident :

```json
"retirer": ["https://exemple.fr/article-hors-sujet"],
"modifier": {
  "https://exemple.fr/article": {
    "organisme": "Mairie de Lens",
    "lieu": "Lens",
    "secteur": "Collectivité",
    "statut": "Confirmé",
    "resume": "Une phrase qui remplace le titre.",
    "via": "Nom du prestataire",
    "personnes": 12000,
    "methodes": [{"nom": "Hameçonnage", "pirate": false, "source": "Le Monde", "url": "https://exemple.fr/article"}],
    "cves": [{"cve": "CVE-2026-12345", "lien": "citée", "source": "Le Monde", "url": "https://exemple.fr/article"}],
    "attaquants": [{"nom": "Qilin", "source": "Le Monde", "url": "https://exemple.fr/article"}]
  }
}
```

N'indiquez que ce qui change. Pour effacer une méthode fausse, écrivez `"methodes": []` ; pour une faille, `"cves": []` ; pour un attaquant, `"attaquants": []`.

Deux autres corrections, au même niveau que `"modifier"` :

```json
"detacher": {"https://exemple.fr/article": {"organisme": "La bonne victime", "lieu": "Paris"}},
"fusionner": [["identifiant-gardé", "identifiant-en-double"]]
```

`detacher` sort un article rangé chez la mauvaise victime. `fusionner` réunit deux incidents que leur nom ne rapproche pas.

Attention aux virgules : il en faut une entre deux lignes, jamais après la dernière.

## Ajouter ou retirer une source

Dans `collecte/sources.json`, une ligne par flux :

```json
{"nom": "Nom affiché", "url": "https://exemple.fr/rss", "site": "https://exemple.fr", "essai": true}
```

| Option | Effet |
|---|---|
| `"essai": true` | Si la source échoue, elle n'apparaît pas comme « en panne » sur le site |
| `"langue": "en"` | Articles en anglais, triés avec des règles à part |
| `"france": true` | La source ne parle que de cas français |
| `"titre_organisme": true` | Le titre du flux est seulement le nom de l'organisme |
| `"actualites_seules": true` | Alimente le fil, jamais les incidents |

Lisez d'abord les conditions d'utilisation du site. Pour effacer aussi les articles déjà repris d'une source, ajoutez son nom à la liste `retirees`.

## L'horloge Cloudflare

GitHub sait lancer une tâche à heure fixe, mais sans garantie : au lancement du site, rien n'est parti pendant plus de deux heures. Un petit programme chez Cloudflare, `veille-cyber-horloge`, demande donc à GitHub de lancer la collecte.

- Code : `outils/horloge.js`.
- Déclencheur : `13,43 * * * *`, dans **Workers & Pages**, `veille-cyber-horloge`, **Settings**, **Trigger events**.
- Secret : `CLE_GITHUB`, sur la même page, **Runtime variables and secrets**.

Le calendrier de GitHub reste en place comme secours. Si les deux partent ensemble, GitHub les met en file, sans conséquence.

**Renouveler la clé.** Elle expire à la date choisie à sa création. Dans GitHub : **Settings**, **Developer settings**, **Fine-grained tokens**, `veille-cyber-horloge`, **Regenerate token**. Copiez la nouvelle clé, puis remplacez la valeur de `CLE_GITHUB` chez Cloudflare.

## Les clés

| Nom | Où | Droit | Sans elle |
|---|---|---|---|
| `CLE_GITHUB` | Cloudflare | Lancer les Actions de ce seul dépôt | L'horloge s'arrête |
| `RADAR_API_TOKEN` | GitHub, **Settings**, **Secrets and variables**, **Actions** | Lecture de Cloudflare Radar | Le graphique des attaques web n'avance plus |
| `RANSOMWARE_LIVE_TOKEN` | Au même endroit | Lecture de Ransomware.live | Le site revient à l'ancienne adresse, sans le nom des groupes ni leurs techniques |

Une clé ne s'écrit jamais dans un fichier du dépôt : il est public. En cas de doute, supprimez-la et créez-en une autre.

## Sécurité du dépôt

**Dans les fichiers**

| Protection | Pourquoi |
|---|---|
| Étapes séparées, sans droit par défaut | L'étape qui lit des sites extérieurs ne peut ni écrire dans le dépôt ni publier |
| Actions désignées par leur empreinte | Une version piratée ne peut pas remplacer celle qu'on utilise. Dependabot propose les mises à jour |
| Clés données à la seule étape de collecte | Le reste ne les voit pas |
| Adresses filtrées | Un flux piégé ne peut pas faire lire une adresse interne, et une clé ne suit jamais une redirection |
| Textes des sources échappés partout | Un titre malveillant reste du texte. Un test le vérifie |
| Règle de contenu stricte (CSP) | Le navigateur refuse tout programme qui ne vient pas du site |
| Cases du fichier Excel neutralisées | Un titre ne peut pas devenir une formule |

**Dans les réglages GitHub**

| Réglage | Effet |
|---|---|
| Règle « Protéger main » | La branche principale ne peut être ni supprimée ni réécrite : l'historique est à l'abri |
| Actions limitées à celles de GitHub, avec empreinte obligatoire | Aucun programme d'un inconnu ne peut tourner ici |
| Droits en lecture seule par défaut | Une étape n'obtient un droit que si son fichier le demande |
| Accord obligatoire pour les contributeurs extérieurs | Une proposition de modification ne lance rien sans vous |
| CodeQL | GitHub cherche des failles dans le code à chaque modification |
| Dependabot | Prévient quand une action utilisée a une faille |
| Détection des clés | GitHub refuse un envoi qui contient une clé connue |
| Signalement privé | On peut vous prévenir d'une faille sans la rendre publique |

**À faire de votre côté**

- Gardez la double authentification de votre compte GitHub : elle protège tout le reste.
- Donnez une date de fin à la clé `CLE_GITHUB` et limitez-la à ce dépôt, avec le seul droit « Actions ».
- N'acceptez pas une modification proposée par un inconnu sans la lire.

## Les alertes

| Alerte | Quand | Comment |
|---|---|---|
| Bandeau orange sur le site | Données de plus de 3 heures | Affiché aux visiteurs |
| Ticket « des sources sont en panne » | Source muette depuis 3 jours | Ticket GitHub, donc e-mail. Il se ferme seul |
| Ticket « le site ne se met plus à jour » | Données de plus de 3 heures | `surveillance.yml`, toutes les 3 heures. Il relance aussi la collecte |
| Échec d'une étape | Croix rouge dans **Actions** | E-mail de GitHub, si vos notifications sont actives |

La surveillance dépend du calendrier de GitHub, qui peut avoir du retard.

## Les versions

`CHANGELOG.md` est la référence. Pour publier une version :

1. ajoutez en haut du fichier, sous l'introduction, un titre `## 1.7.0 - 2027-02-15`, une phrase de résumé, puis les listes « Ajouté », « Modifié », « Corrigé », « Retiré » ou « Sécurité » utiles ;
2. envoyez-le en dernier, après les autres fichiers de la version.

`.github/workflows/versions.yml` crée alors l'étiquette `v1.7.0` et sa page Releases. Il ne touche jamais à une version déjà publiée. Le numéro s'affiche aussi sur la page « À propos ».

Deuxième chiffre pour une nouveauté, troisième pour une correction, premier pour un changement en profondeur. Les données n'ont pas de version. La ligne `<!-- commit: … -->` ne sert qu'à désigner un ancien état du dépôt.

## Quand quelque chose ne va pas

| Ce que vous voyez | Que faire |
|---|---|
| « Mis à jour il y a » plusieurs heures | Onglet **Actions**. Si rien ne part, l'horloge ou sa clé est en cause : chez Cloudflare, `veille-cyber-horloge`, **Observability** |
| Erreur 401 dans l'horloge | La clé GitHub a expiré : renouvelez-la |
| Une croix rouge dans **Actions** | Ouvrez la ligne rouge. Après une modification, c'est souvent une virgule ou un guillemet oublié. Le site en ligne ne change pas |
| Un cercle gris, « Canceled » | Normal : un lancement plus récent l'a remplacé |
| Une demande « Bump… » de Dependabot | Une nouvelle version d'une action. Si tout est vert, cliquez sur **Merge pull request** |
| Une source « en panne » | Attendez un jour. Si cela dure, son adresse a changé dans `sources.json` |
| Une erreur de tri | [Corriger le tri](#corriger-le-tri) |
| Votre modification n'apparaît pas | Attendez 10 minutes, puis rechargez la page |

Pour lancer une collecte à la main : **Actions**, **Mise à jour du site**, **Run workflow**.

## Limites connues

- Le site montre ce que les sources racontent, pas toutes les attaques.
- Un nombre de personnes peut venir du pirate et être exagéré.
- La méthode d'attaque est inconnue pour la plupart des incidents.
- La hausse des fuites depuis 2024 peut venir en partie d'un recensement plus complet.
- La date d'un incident est celle de sa publication, pas celle de l'attaque.
