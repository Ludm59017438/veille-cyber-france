# Veille cyber France

Les cyberattaques et fuites de données signalées en France par la presse : qui, où et quand. Le site se met à jour tout seul, environ toutes les 30 minutes, sans serveur ni abonnement.

## Comment ça marche

1. GitHub lance `collecte/collecte.py` deux fois par heure (onglet **Actions**).
2. Le programme lit les sources, garde les incidents français et les range dans `site/data`.
3. GitHub met le dossier `site` en ligne (**GitHub Pages**).

## Les fichiers à connaître

| Fichier | À quoi il sert |
|---|---|
| `collecte/sources.json` | La liste des sites lus. Une ligne par source. |
| `collecte/corrections.json` | Vos corrections : retirer un incident, changer une ville ou un statut, relier plusieurs victimes. |
| `collecte/organismes.json` | Les organismes que le site sait reconnaître, et la ville de leur siège. |
| `site/data/registre.json` | Tous les incidents depuis 2024. `incidents.json` n'en garde que les 100 derniers jours, pour l'accueil. |
| `site/a-propos.html` | La méthode et les mentions légales. |

Pour modifier un fichier : ouvrez-le sur GitHub, cliquez sur le crayon, puis sur **Commit changes**. Le site se met à jour dans les minutes qui suivent.

### Exemple de correction

Dans `collecte/corrections.json`, avec l'adresse de l'article concerné :

```json
"retirer": ["https://exemple.fr/article-hors-sujet"],
"modifier": {
  "https://exemple.fr/autre-article": {"organisme": "Mairie de Lens", "lieu": "Lens", "statut": "Confirmé"}
}
```

## Si quelque chose ne va pas

- **Une source est « en panne »** en bas du site : les autres continuent. Si cela dure, son adresse a sans doute changé dans `collecte/sources.json`.
- **Une croix rouge dans Actions** : le site en ligne ne change pas. Ouvrez la ligne rouge pour lire l'erreur ; après une modification, c'est souvent une virgule ou un guillemet oublié.

## Essayer sur son ordinateur

```
python3 collecte/collecte.py
python3 -m unittest discover -s tests
python3 -m http.server -d site
```

## Crédits

Inspiré de [Swiss Cyber Watch](https://github.com/Bluewal/swiss-cyber-watch), de Lucien Pannatier. Carte : [svg-maps](https://www.npmjs.com/package/@svg-maps/france.departments), CC BY 4.0, simplifiée et recolorée. Positions des villes : [GeoNames](https://www.geonames.org), CC BY 4.0. Fiches de fuites : [Bonjour la fuite](https://framagit.org/aeris/bonjour-la-fuite), d'aeris et ses contributeurs, licence MIT (texte dans `collecte/LICENCE-bonjour-la-fuite.txt`). Code sous licence MIT.
