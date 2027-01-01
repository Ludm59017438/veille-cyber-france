"""Crée les pages Releases de GitHub à partir de CHANGELOG.md. Lancé par .github/workflows/versions.yml.

Une version déjà publiée n'est jamais modifiée ni supprimée. Sans ligne « commit », une version désigne l'état actuel du dépôt.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
TITRE = re.compile(r"^## (\d+\.\d+\.\d+) - (\d{4}-\d{2}-\d{2})$", re.M)


def lire(texte):
    """Les versions, de la plus récente à la plus ancienne."""
    titres = list(TITRE.finditer(texte))
    versions = []
    for t, suivant in zip(titres, [*titres[1:], None]):
        corps = texte[t.end():suivant.start() if suivant else len(texte)]
        commit = re.search(r"<!-- commit: ([0-9a-f]{7,40}) -->", corps)
        notes = re.sub(r"<!--.*?-->\n*", "", corps, flags=re.S).strip()
        versions.append({"numero": t[1], "date": t[2], "commit": commit and commit[1], "notes": notes, "titre": f"{t[1]} : {notes.splitlines()[0].rstrip('.')}"})
    return versions


def commande(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout.strip()


def principal():
    depot = os.environ["GITHUB_REPOSITORY"]
    versions = lire(CHANGELOG.read_text(encoding="utf-8"))
    deja = set(commande("gh", "release", "list", "--repo", depot, "--limit", "1000", "--json", "tagName", "--jq", ".[].tagName").split())
    rates = []
    for v in reversed(versions):
        nom = "v" + v["numero"]
        if nom in deja:
            continue
        cible = commande("git", "rev-parse", v["commit"] or "HEAD")
        try:
            commande("gh", "release", "create", nom, "--repo", depot, "--target", cible, "--title", v["titre"], "--notes", v["notes"],
                     "--latest=" + ("true" if v is versions[0] else "false"))
            print("publiée :", nom)
        except subprocess.CalledProcessError as e:
            rates.append(nom)
            print("refusée :", nom, e.stderr.strip())
    if rates:
        sys.exit("À créer à la main : " + ", ".join(rates))


if __name__ == "__main__":
    principal()
