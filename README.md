# Veille cyber France

Les cyberattaques et fuites de données signalées en France : qui, où, quand, et quand on le sait, comment. Disponible en français et en [anglais](https://ludm59017438.github.io/veille-cyber-france/en/index.html). Le site se met à jour tout seul, environ toutes les 30 minutes, sans serveur ni abonnement.

**Site : https://ludm59017438.github.io/veille-cyber-france/**

| Page | Contenu |
|---|---|
| Accueil | Chiffres clés, carte, incidents récents, secteurs, méthodes d'attaque, attaquants, statistiques, actualité |
| [Registre](https://ludm59017438.github.io/veille-cyber-france/registre.html) | Tous les incidents depuis 2024, avec recherche et export pour Excel |
| [Suis-je concerné ?](https://ludm59017438.github.io/veille-cyber-france/concerne.html) | Chercher ses enseignes, banques ou clubs, et savoir quoi faire |
| [Bilans](https://ludm59017438.github.io/veille-cyber-france/bilans.html) | Un résumé par mois, et les amendes de la CNIL |
| [Prestataires](https://ludm59017438.github.io/veille-cyber-france/prestataires.html) | Les clients touchés par un même prestataire |
| [Flux RSS](https://ludm59017438.github.io/veille-cyber-france/flux.html) | Par secteur, département ou prestataire |
| [Failles](https://ludm59017438.github.io/veille-cyber-france/failles.html) | Les failles logicielles exploitées par des pirates, leur gravité, et les fuites françaises qui s'y rattachent |
| [À propos](https://ludm59017438.github.io/veille-cyber-france/a-propos.html) | La méthode, les limites et les crédits, pour les visiteurs |

## Comment ça marche, en bref

1. Une horloge chez Cloudflare demande à GitHub de lancer la collecte aux minutes 13 et 43.
2. GitHub exécute `collecte/collecte.py`, qui lit les sources, met à jour les données et fabrique les pages.
3. GitHub publie le dossier `site`, et garde une copie des données une fois par jour.

Tout est expliqué dans **[docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md)** : les sources, les règles de tri, les fichiers, les pannes, les clés, la sécurité. Pour signaler une faille : [SECURITY.md](SECURITY.md).

Les nouveautés de chaque version sont dans [CHANGELOG.md](CHANGELOG.md) et sur la page [Releases](https://github.com/Ludm59017438/veille-cyber-france/releases).

## Corriger une erreur

Ouvrez `collecte/corrections.json` sur GitHub, cliquez sur le crayon, modifiez, puis **Commit changes**. Le site suit en quelques minutes.

```json
"retirer": ["https://exemple.fr/article-hors-sujet"],
"modifier": {
  "https://exemple.fr/autre-article": {"organisme": "Mairie de Lens", "lieu": "Lens", "statut": "Confirmé"}
}
```

Vos corrections l'emportent toujours sur le tri automatique. [Toutes les possibilités](docs/FONCTIONNEMENT.md#corriger-le-tri).

## Essayer sur son ordinateur

Python 3.11 ou plus récent et Git suffisent, rien d'autre à installer.

```
python3 -m unittest discover -s tests
python3 collecte/collecte.py
python3 -m http.server -d site
```

## Crédits

Inspiré de [Swiss Cyber Watch](https://github.com/Bluewal/swiss-cyber-watch), de Lucien Pannatier. Fiches de fuites : [Bonjour la fuite](https://framagit.org/aeris/bonjour-la-fuite), d'aeris et ses contributeurs, licence MIT (texte dans `collecte/LICENCE-bonjour-la-fuite.txt`). Failles : catalogue KEV de la CISA (CC0), programme CVE, EPSS de FIRST. Techniques : ATT&CK®, © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation. Comptes touchés : [Have I Been Pwned](https://haveibeenpwned.com), CC BY 4.0. Alertes du NCSC : Open Government Licence v3. Siège et secteur : API Recherche d'entreprises (Licence Ouverte 2.0). Chiffres : CNIL (Licence Ouverte 2.0), [Ransomware.live](https://www.ransomware.live), Cloudflare Radar (CC BY-NC 4.0). Carte : [svg-maps](https://www.npmjs.com/package/@svg-maps/france.departments), CC BY 4.0, simplifiée et recolorée. Positions des villes : [GeoNames](https://www.geonames.org), CC BY 4.0. Code sous licence MIT.

Ransomware.live et Cloudflare Radar n'autorisent qu'un usage non commercial : le site doit rester sans publicité ni vente.
