"""Ouvre un ticket GitHub quand quelque chose ne va plus, et le ferme quand tout est rentré dans l'ordre.

python3 outils/alerte.py retard    le site en ligne n'avance plus : relance aussi la collecte
python3 outils/alerte.py sources   des sources sont en panne depuis trois jours
Un seul ticket à la fois par sujet : pas de courrier en double.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

TITRES = {"retard": "Alerte : le site ne se met plus à jour", "sources": "Alerte : des sources sont en panne"}
RETARD, PANNE = dt.timedelta(hours=3), dt.timedelta(days=3)


def sans_risque(texte):
    """Un nom de source reste du texte : pas de mention ni de lien fabriqué dans le ticket."""
    return re.sub(r"[^\w .,()&'-]", " ", str(texte))[:80]


def message_retard(maj, maintenant):
    age = maintenant - dt.datetime.fromisoformat(maj)
    if age < RETARD:
        return None
    return (f"Les données en ligne ont {int(age.total_seconds() // 3600)} heures. La collecte vient d'être relancée.\n\n"
            "Si ce ticket reste ouvert, la cause la plus probable est la clé GitHub de l'horloge Cloudflare, qui expire : "
            "voir « L'horloge Cloudflare » dans docs/FONCTIONNEMENT.md.")


def message_sources(pannes, maintenant):
    vieilles = sorted((depuis[:10], nom) for nom, depuis in pannes.items() if maintenant - dt.datetime.fromisoformat(depuis) >= PANNE)
    if not vieilles:
        return None
    return ("Ces sources ne répondent plus depuis au moins trois jours :\n\n" + "\n".join(f"- {sans_risque(nom)}, depuis le {d}" for d, nom in vieilles)
            + "\n\nLeur adresse a peut-être changé : voir « Ajouter ou retirer une source » dans docs/FONCTIONNEMENT.md. Ce ticket se fermera tout seul.")


def gh(*a):
    return subprocess.run(["gh", *a, "--repo", os.environ["GITHUB_REPOSITORY"]], check=True, capture_output=True, text=True).stdout


def tenir_ticket(titre, message):
    ouverts = [t for t in json.loads(gh("issue", "list", "--state", "open", "--author", "app/github-actions", "--json", "number,title", "--limit", "50")) if t["title"] == titre]
    if message and not ouverts:
        proprietaire = os.environ["GITHUB_REPOSITORY"].split("/")[0]
        gh("issue", "create", "--title", titre, "--body", f"@{proprietaire}\n\n{message}")
    elif not message:
        for t in ouverts:
            gh("issue", "close", str(t["number"]), "--comment", "Tout est rentré dans l'ordre.")


def principal(sujet):
    maintenant = dt.datetime.now(dt.timezone.utc)
    if sujet == "retard":
        adresse = f"{os.environ['SITE_EN_LIGNE']}data/etat.json?v={os.environ.get('GITHUB_RUN_ID', '0')}"
        with urllib.request.urlopen(adresse, timeout=30) as rep:
            message = message_retard(json.load(rep)["maj"], maintenant)
        if message:
            gh("workflow", "run", "mise-a-jour.yml", "--ref", "main")
    else:
        chiffres = json.loads((Path(__file__).resolve().parent.parent / "site/data/chiffres.json").read_text(encoding="utf-8"))
        message = message_sources(chiffres.get("pannes", {}), maintenant)
    print(message or "Rien à signaler.")
    tenir_ticket(TITRES[sujet], message)


if __name__ == "__main__":
    principal(sys.argv[1])
