"""Siège et secteur d'un organisme, cherchés par son nom dans l'annuaire public des entreprises.

API Recherche d'entreprises (État français, données Insee et autres, Licence Ouverte) : sans clé, 7 appels par seconde au plus.
Un nom ne suffit pas à identifier une société : au moindre doute, on ne retient rien.
"""
import json
import time
import urllib.parse

API = "https://recherche-entreprises.api.gouv.fr/search?etat_administratif=A&per_page=25&q="
PAR_PASSAGE = 120
VERSION = 1            # à augmenter pour tout rechercher de nouveau quand les règles changent
SECTION = {"A": "Industrie et services", "B": "Industrie et services", "C": "Industrie et services", "D": "Industrie et services", "E": "Industrie et services",
           "F": "Industrie et services", "G": "Commerce", "H": "Transport", "I": "Commerce", "J": "Numérique", "K": "Banque et assurance", "L": "Immobilier",
           "M": "Industrie et services", "N": "Industrie et services", "P": "Éducation", "Q": "Santé"}
TAILLES = ["NN", "00", "01", "02", "03", "11", "12", "21", "22", "31", "32", "41", "42", "51", "52", "53"]      # tranches d'effectif de l'Insee


def secteur(entreprise):
    code = entreprise.get("activite_principale") or ""
    if code.startswith(("64.2", "70.1")):      # une société de tête ne dit rien du métier du groupe
        return None
    if code.startswith(("58.1", "59", "60")):
        return "Médias"
    if code.startswith(("93.1", "94.9")):
        return "Sport et associations"
    return SECTION.get(entreprise.get("section_activite_principale"))


def choisir(resultats, cle):
    """La société qui porte exactement ce nom, ou None si plusieurs pourraient convenir."""
    exacts = [e for e in resultats if e.get("nom_raison_sociale") and cle(e["nom_raison_sociale"]) and e.get("siege")]
    taille = lambda e: TAILLES.index(e["tranche_effectif_salarie"]) if e.get("tranche_effectif_salarie") in TAILLES else 0
    avec = [e for e in exacts if taille(e) >= 2]
    communes = {e["siege"].get("libelle_commune") for e in avec}
    if not avec or len(communes) > 1:
        return None
    e = max(avec, key=taille)
    return e if len(exacts) == 1 or taille(e) >= TAILLES.index("21") else None      # un homonyme existe : il faut au moins 50 salariés


def completer(repertoire, incidents, rep, maintenant, charger, cle_organisme, dormir=time.sleep):
    """Cherche les organismes sans ville ou sans secteur, une fois chacun."""
    if repertoire.get("version") != VERSION:
        repertoire.clear()
        repertoire.update(version=VERSION, noms={})
    noms, n, pannes = repertoire["noms"], 0, 0
    for i in incidents:
        nom = i.get("organisme") or ""
        cle = cle_organisme(nom).replace(" ", "")
        if len(cle) < 4 or cle in noms or nom.startswith(("Un ", "Une ")) or (i.get("lieu") or i.get("siege")) and i["secteur"] != "Autre":
            continue
        if n >= PAR_PASSAGE or pannes >= 3:
            break
        n += 1
        dormir(0.25)
        try:
            rep_api = json.loads(charger(API + urllib.parse.quote(nom[:80])))
        except Exception:
            pannes += 1
            continue
        e = choisir(rep_api.get("results") or [], lambda x, cle=cle: cle_organisme(x).replace(" ", "") == cle)
        noms[cle] = {"vu": maintenant.date().isoformat()}
        if e:
            noms[cle].update(nom=e["nom_raison_sociale"][:80], siren=e.get("siren"), commune=e["siege"].get("libelle_commune"), secteur=secteur(e))
    return n


def poser(i, repertoire, rep, cle_organisme):
    """Complète l'incident, sans jamais remplacer ce qu'une source ou une personne a dit."""
    f = repertoire.get("noms", {}).get(cle_organisme(i.get("organisme")).replace(" ", ""))
    if not f or not f.get("nom"):
        return
    if i["secteur"] == "Autre" and f.get("secteur"):
        i["secteur"] = f["secteur"]
    if not i.get("lieu") and not i.get("siege"):
        v = rep.commune(f.get("commune") or "")
        if v:
            i["siege"] = {"lieu": v["nom"], "x": v["x"], "y": v["y"], "dep": rep.codes.get(v["dep"]), "annuaire": True}
