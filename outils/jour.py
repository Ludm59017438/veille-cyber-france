"""Écrit « enregistrer=oui » si les données du dépôt datent d'un autre jour. Lancé par mise-a-jour.yml."""
import datetime as dt
import json
from pathlib import Path

registre = json.loads((Path(__file__).resolve().parent.parent / "site/data/registre.json").read_text(encoding="utf-8"))
aujourdhui = dt.datetime.now(dt.timezone.utc).date().isoformat()
print("enregistrer=" + ("non" if (registre.get("maj") or "")[:10] == aujourdhui else "oui"))
