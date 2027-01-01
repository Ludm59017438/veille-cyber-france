# Historique des versions

Ce fichier est la référence. Quand une nouvelle version y est ajoutée, GitHub crée tout seul l'étiquette et la page [Releases](https://github.com/Ludm59017438/veille-cyber-france/releases) correspondantes.

Les données, mises à jour deux fois par heure, n'ont pas de numéro de version : ce fichier ne suit que le code, les sources et les règles de tri.

**Numérotation** : le deuxième chiffre augmente pour une nouveauté, le troisième pour une correction, le premier si le site change en profondeur.

Les versions 1.0.0 à 1.5.0 ont été reconstituées le 1er janvier 2027 à partir de l'historique du dépôt. Elles datent toutes de ce jour, celui de la mise en ligne.

## 1.9.0 - 2027-01-01

Une page montre les attaquants les plus actifs et ceux qui touchent le plus de personnes.

### Ajouté

- Page « Attaquants », dans le menu : classement par nombre de victimes et par nombre de personnes touchées en France, sur douze mois, puis la liste de tous les attaquants connus.
- Une fiche par attaquant : incidents attribués, secteurs visés, données volées, méthodes et techniques habituelles.
- Les deux classements sur l'accueil, avec un lien vers chaque fiche.
- Le volume annoncé (lignes de données, gigaoctets) sur les pages d'incident.

### Modifié

- Un même groupe écrit de plusieurs façons, comme « clop » et « Cl0p », est maintenant compté une seule fois.
- Dans l'accueil, ce bloc remplace la courte liste « Attaquants les plus cités ».
- Menu anglais : « Monthly reports » devient « Reports ».

## 1.8.0 - 2027-01-01

Le bandeau du haut reste visible pendant la lecture, avec le même menu sur toutes les pages.

### Ajouté

- Le bandeau reste en haut de l'écran quand on fait défiler une page. Sur téléphone et petit écran, son menu tient sur une ligne qui défile du doigt. Sur un téléphone couché, il ne reste pas fixe, faute de place.
- La page ouverte est soulignée dans le menu.

### Modifié

- Le menu a les mêmes liens, dans le même ordre, sur toutes les pages, y compris celles des incidents, des prestataires et des bilans. Le nom du site ramène à l'accueil.

## 1.7.1 - 2027-01-01

Contrôle de qualité : chaque chiffre affiché correspond maintenant à ce qu'on obtient en cliquant dessus.

### Corrigé

- L'histogramme de l'accueil était le même sur 30 et 90 jours. Sur 90 jours, il montre maintenant une barre par semaine, et la somme des barres est toujours le total affiché.
- Un clic sur un secteur ou un département lançait une recherche dans le texte, qui donnait un autre nombre que celui annoncé. Il filtre maintenant exactement les incidents comptés.
- « Une attaque, plusieurs victimes » portait sur 60 jours sans le dire et coupait la liste à six noms. La période est écrite (90 jours), et chaque prestataire et chaque victime mène à sa page.
- Dans les fuites depuis 2024, le mois en cours est plus pâle et signalé comme incomplet.
- Un incident daté par erreur de décembre 2027 était compté sans être visible. Les dates à venir sont corrigées.
- Huit doublons réunis, dont l'Antai, la Commission de la carte de presse, le cadastre et les Eaux de l'Est.
- Environ 140 organismes sans secteur, ou rangés dans le mauvais, sont reclassés : VINCI Autoroutes n'est plus une banque.
- Une probabilité d'exploitation de 99,9 % s'affichait « 100 % ».
- Sur téléphone, la dernière date sous l'histogramme n'est plus coupée.

### Retiré

- Zapier, société étrangère sans lien cité avec la France.

## 1.7.0 - 2027-01-01

« Suis-je concerné ? » passe en tête et aide à écrire à l'organisme.

### Ajouté
- Un courrier prêt à envoyer, pour demander à un organisme si vos données font partie d'une fuite. Il se remplit dans le navigateur et rien n'est envoyé au site.
- Le contact du délégué à la protection des données, d'après la liste de la CNIL. Seules les adresses de service sont montrées, et seulement quand l'organisme est reconnu sans doute.
- Un bouton vers ce courrier sur chaque page d'incident.

### Modifié
- L'accueil s'ouvre sur la recherche « Un service que vous utilisez a-t-il été piraté ? ».

## 1.6.0 - 2027-01-01

Le site a un historique de ses versions.

### Ajouté
- Ce fichier, et la création automatique des pages Releases.
- Le numéro de version sur la page « À propos », avec un lien vers le détail.
- `corrections.json` peut aussi corriger les données touchées par un incident.

### Corrigé
- Régie Janin : « adresse postale » affichée à la place d'« e-mail ».

## 1.5.0 - 2027-01-01

<!-- commit: e7ca4bf -->

Des pages à partager, des données plus fiables et un dépôt mieux protégé.

### Ajouté
- « Suis-je concerné ? » : chercher une enseigne, voir ses fuites et savoir quoi faire. La recherche reste dans le navigateur.
- Une page par incident, par prestataire et par mois.
- Des flux RSS par secteur, département et prestataire.
- Les amendes de la CNIL liées à la sécurité, reliées aux fuites concernées.
- Le siège et le secteur des organismes, cherchés dans l'annuaire public des entreprises.
- Un bandeau quand les données ont plus de 3 heures, et un ticket quand une source est muette depuis 3 jours.

### Modifié
- Les données sont enregistrées dans le dépôt une fois par jour, et non plus à chaque passage.
- Les doublons sont réunis, et leurs anciens liens continuent de marcher.

### Corrigé
- Relecture de 67 incidents récents : 19 avaient une erreur, 18 ont été corrigées.
- Les revendications jugées crédibles par FrenchBreaches sont classées « Revendiqué », et non « Signalé ».

### Sécurité
- Étapes séparées, sans droit par défaut : celle qui lit les sites extérieurs ne peut pas écrire dans le dépôt.
- Actions limitées à celles de GitHub et désignées par leur empreinte.
- Branche principale protégée, CodeQL, Dependabot et signalement privé des failles.
- Adresses internes refusées, et clés jamais transmises lors d'une redirection.

## 1.4.0 - 2027-01-01

<!-- commit: fe8fdce -->

Le site parle anglais et nomme les attaquants.

### Ajouté
- Version anglaise, avec un sélecteur FR / EN. Le français reste la langue par défaut.
- Cinq sources en anglais : The Record, TechCrunch, SecurityWeek, Help Net Security et le NCSC britannique. Have I Been Pwned complète le nombre de comptes touchés.
- Nom des groupes d'attaquants quand une source le donne, et technique MITRE ATT&CK.
- Ransomware.live par son API PRO, pour compléter les incidents déjà connus.

### Corrigé
- Des attaquants étaient attribués au mauvais organisme, à cause des articles voisins et des rappels d'attaques passées.

## 1.3.0 - 2027-01-01

<!-- commit: 3ef19eb -->

Les failles utilisées, et une horloge fiable.

### Ajouté
- Page « Failles » : les failles exploitées recensées par la CISA, leur gravité CVSS et leur probabilité d'exploitation EPSS.
- Méthode d'attaque et failles citées, reliées aux incidents.
- Horloge Cloudflare, qui lance la mise à jour deux fois par heure.
- Documentation complète dans `docs/FONCTIONNEMENT.md`.

### Retiré
- La source Fuites Infos et ses articles : ses conditions interdisent la reprise par un agrégateur.

## 1.2.0 - 2027-01-01

<!-- commit: 5178177 -->

Un registre qui remonte à 2024.

### Ajouté
- Le recensement Bonjour la fuite, et un graphique des fuites depuis 2024.
- Onze flux d'actualité de plus.
- Le type et l'ampleur des violations déclarées à la CNIL.
- L'export du registre pour Excel.
- Le siège des organismes sur la carte, quand aucune ville n'est citée.

## 1.1.0 - 2027-01-01

<!-- commit: 91618fe -->

Plus d'informations en un coup d'œil.

### Ajouté
- Un tableau de bord en haut de page.
- Une page « Registre » avec tous les incidents.
- Qui est touché, par secteur et par département.
- Les attaques web visant la France, avec Cloudflare Radar.
- Le fil de l'actualité cyber.
- Seize flux d'actualité de plus.

## 1.0.0 - 2027-01-01

<!-- commit: 68423d6 -->

Première mise en ligne.

### Ajouté
- La carte et la liste des incidents, avec leur statut : confirmé, revendiqué ou signalé.
- Les attaques en cascade par un prestataire.
- Les violations déclarées à la CNIL et les revendications de rançongiciels.
- La mise à jour automatique par GitHub, sans intelligence artificielle ni cookie.
