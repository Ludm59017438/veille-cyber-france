# Fonctionnement du site

- [Vue d'ensemble](#vue-densemble)
- [Les sources](#les-sources)
- [Le tri des incidents](#le-tri-des-incidents)
- [Les méthodes d'attaque et les failles](#les-méthodes-dattaque-et-les-failles)
- [Les attaquants et MITRE ATT&CK](#les-attaquants-et-mitre-attck)
- [Le français et l'anglais](#le-français-et-langlais)
- [Les fichiers](#les-fichiers)
- [Corriger le tri](#corriger-le-tri)
- [Ajouter ou retirer une source](#ajouter-ou-retirer-une-source)
- [L'horloge Cloudflare](#lhorloge-cloudflare)
- [Les clés](#les-clés)
- [Quand quelque chose ne va pas](#quand-quelque-chose-ne-va-pas)
- [Limites connues](#limites-connues)

## Vue d'ensemble

```mermaid
flowchart LR
  H[Horloge Cloudflare<br>minutes 13 et 43] --> G[GitHub Actions]
  P[Modification d'un fichier] --> G
  G --> T[Tests] --> C[Collecte] --> D[site/data] --> S[GitHub Pages]
```

À chaque passage, GitHub :

1. vérifie les règles de tri (`tests/test_collecte.py`). Si un test échoue, tout s'arrête et le site en ligne ne change pas ;
2. lance `collecte/collecte.py`, qui lit les sources. Une source en panne n'arrête pas les autres ;
3. enregistre les nouvelles données dans le dépôt, sous le nom « Nouvelles données » ;
4. publie le dossier `site`.

Le site est fait de pages simples, sans base de données, sans cookie et sans appel à un service extérieur. Il n'y a pas d'intelligence artificielle : le tri suit des règles écrites dans le code.

## Les sources

| Source | Ce qu'on en tire | Rythme |
|---|---|---|
| Flux de presse et sites spécialisés (`collecte/sources.json`) | Incidents et fil d'actualité | Chaque passage |
| Bonjour la fuite | Historique depuis 2024, données touchées, sous-traitants | 6 heures |
| The Record, TechCrunch, SecurityWeek, Help Net Security, NCSC britannique | Articles en anglais : surtout le fil, parfois un incident | Chaque passage |
| Have I Been Pwned | Nombre de comptes touchés, pour des incidents déjà connus | Une fois par jour |
| CERT-FR | Alerte du bandeau et rubrique « Alertes » | Chaque passage |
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
- **Lieu** : la ville ou le département cité. Sinon, le siège de l'organisme s'il est connu, montré par un point creux et exclu du classement des départements.
- **Secteur** : celui de l'organisme s'il est connu, sinon déduit des mots du titre.

| Statut | Presse | Fiche de Bonjour la fuite |
|---|---|---|
| Confirmé | L'organisme a reconnu l'incident ou prévenu les personnes | Une capture est jointe, en général le message envoyé aux clients |
| Revendiqué | Seul un pirate l'affirme | La fiche ou son lien parle d'un pirate ou d'un rançongiciel |
| Signalé | On ne peut pas trancher | Elle ne renvoie qu'à un article |

Les fiches que Bonjour la fuite juge douteuses sont écartées.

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

## Les fichiers

| Fichier | Rôle |
|---|---|
| `collecte/collecte.py` | Lecture des sources, tri, chiffres, écriture des données |
| `collecte/failles.py` | Failles, gravité, méthodes d'attaque |
| `collecte/attaquants.py` | Noms des attaquants, techniques MITRE, Ransomware.live |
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
| `outils/horloge.js` | Copie du programme installé chez Cloudflare |
| `tests/test_collecte.py` | Vérification des règles de tri |
| `.github/workflows/mise-a-jour.yml` | Étapes suivies par GitHub |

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

## Quand quelque chose ne va pas

| Ce que vous voyez | Que faire |
|---|---|
| « Mis à jour il y a » plusieurs heures | Onglet **Actions**. Si rien ne part, l'horloge ou sa clé est en cause : chez Cloudflare, `veille-cyber-horloge`, **Observability** |
| Erreur 401 dans l'horloge | La clé GitHub a expiré : renouvelez-la |
| Une croix rouge dans **Actions** | Ouvrez la ligne rouge. Après une modification, c'est souvent une virgule ou un guillemet oublié. Le site en ligne ne change pas |
| Un cercle gris, « Canceled » | Normal : un lancement plus récent l'a remplacé |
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
