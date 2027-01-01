"""Qui revendique l'attaque, et avec quelles techniques (référentiel MITRE ATT&CK).

Le site ne désigne jamais un coupable : il rapporte un pseudonyme ou un nom de groupe, avec la source qui le cite.
Aucun nom de personne n'est cherché ni gardé.
"""
import json
import re
import urllib.parse

from failles import CONSEIL, dans_le_passe, phrases, plat

API = "https://api-pro.ransomware.live"
# Une méthode du site donne une technique ATT&CK. Rien quand aucune ne convient vraiment.
TECHNIQUES = {"Faille logicielle": "T1190", "Identifiants volés": "T1078", "Hameçonnage": "T1566", "Prestataire piraté": "T1199",
              "Rançongiciel": "T1486", "Site défiguré": "T1491.002", "Saturation (DDoS)": "T1498"}
# Noms assez particuliers pour être reconnus partout dans une phrase.
CONNUS = ["0xRuby", "ShinyHunters", "Scattered Spider", "Scattered Lapsus$ Hunters", "Lapsus$", "LockBit", "Qilin", "Akira", "Cl0p", "Clop", "BlackCat", "ALPHV", "RansomHub",
          "8Base", "DragonForce", "SafePay", "Hunters International", "INC Ransom", "Space Bears", "Stormous", "FunkSec", "NoName057(16)", "KillNet", "Anonymous Sudan",
          "Dumpsec", "Near2tlg", "WorldLeaks", "Rhysida", "BianLian", "Black Basta", "Snatch", "Babuk2", "APT28", "APT29", "Fancy Bear", "Lazarus", "Sandworm", "Salt Typhoon", "Handala"]
ACTE = re.compile(r"revendi|affirm|pirat|hack|attaqu|publi|mis en vente|signe|defac|defigur|groupe|gang|collectif|ranc?on|vole|derobe|diffus")
DEVANT = r"(?:groupe|gang|collectif|rancongiciel|ransomware|pirates?|hackers?|cybercriminels?)(?: (?:de|du|dit|nomme|appele|connu sous le nom de|cybercriminel|russophone|pirate|hacker|rancongiciel|ransomware))* [\"'«“( ]*"
PSEUDO = re.compile(r"(?:sous le (?:pseudonyme|pseudo|nom)(?: de)?|se faisant appeler|se fait appeler|surnommé|pseudonyme)\s*[«\"“']?\s*([A-Za-z0-9][\w$.-]{3,24})")
BANALS = {"play", "royal", "trigona", "cloak", "apos", "chaos", "money", "message", "hotel", "france", "data", "team", "silent", "crypto", "global", "nova", "arcus", "cuba", "monti", "abyss", "trinity"}


def motifs(groupes):
    """[(nom, motif)] : les noms connus partout, ceux de Ransomware.live seulement après « groupe », « rançongiciel »…"""
    liste = [(n, re.compile(r"(?<![\w$])" + re.escape(plat(n)) + r"(?![\w$])")) for n in CONNUS]
    deja = {plat(n) for n in CONNUS}
    for g in groupes:
        p = plat(g)
        if len(p) >= 4 and p not in deja and re.fullmatch(r"[\w .$&-]+", p):
            devant = DEVANT if p not in BANALS else r"(?:groupe|gang|rancongiciel|ransomware) [\"'«“( ]*"
            liste.append((g, re.compile(devant + re.escape(p) + r"(?![\w$])")))
    return liste


def chercher(texte, liste, annee=None):
    trouves = []
    for phrase in phrases(texte):
        p = plat(phrase)
        if not ACTE.search(p) or CONSEIL.search(p) or dans_le_passe(p, annee):
            continue
        for nom, motif in liste:
            if motif.search(p) and nom not in trouves:
                trouves.append(nom)
        for pseudo in PSEUDO.findall(phrase):
            pseudo = pseudo.rstrip(".-")
            # Un pseudonyme a des chiffres ou des majuscules au milieu : « Dupont » n'en est pas un.
            if re.search(r"\d|[a-z][A-Z]|_", pseudo) and plat(pseudo) not in {plat(t) for t in trouves}:
                trouves.append(pseudo)
    return trouves


# Le même groupe écrit de plusieurs façons, et quelques noms plus lisibles.
ALIAS = {"cl0p": "clop", "lockbit3": "lockbit", "lockbit30": "lockbit", "lockbit5": "lockbit", "incransomware": "incransom"}
LISIBLES = {"thegentlemen": "The Gentlemen", "direwolf": "Dire Wolf"}


def cle_attaquant(nom):
    """« clop » et « Cl0p », « spacebears » et « Space Bears » : un seul attaquant."""
    k = re.sub(r"[^a-z0-9]", "", plat(nom))
    return ALIAS.get(k, k)


LISIBLES.update({cle_attaquant(n): n for n in reversed(CONNUS)})


def nom_lisible(nom):
    return LISIBLES.get(cle_attaquant(nom), nom)


def ajouter(i, noms, source, url):
    for nom in noms:
        if cle_attaquant(nom) and not any(cle_attaquant(a["nom"]) == cle_attaquant(nom) for a in i.setdefault("attaquants", [])):
            i["attaquants"].append({"nom": nom_lisible(nom), "source": source, "url": url})
    if not i.get("attaquants"):
        i.pop("attaquants", None)


def unifier(i):
    """Les noms gardés avant cette règle : une seule écriture, un seul exemplaire par incident."""
    vus = {}
    for a in i.get("attaquants", []):
        vus.setdefault(cle_attaquant(a["nom"]), {**a, "nom": nom_lisible(a["nom"])})
    if vus:
        i["attaquants"] = list(vus.values())


def des_titres(i, liste):
    for a in i["articles"]:
        ajouter(i, chercher(a["titre"] + ".", liste, i["date"][:4]), a["source"], a["url"])


# ---------- Ransomware.live ----------

def champ(d, *noms):
    return next((str(d[n]).strip() for n in noms if d.get(n)), "")


def relier(incidents, victimes, cle, date_de):
    """Ajoute le groupe aux incidents DÉJÀ connus par ailleurs. Une victime absente du registre n'est jamais ajoutée."""
    par_cle = {}
    for i in incidents:
        k = cle(i.get("organisme") or "")
        if len(k) >= 4:
            par_cle.setdefault(k.replace(" ", ""), []).append(i)
    relies = 0
    for v in victimes:
        quand = date_de(champ(v, "attackdate", "discovered", "published")[:10])
        groupe = champ(v, "group", "group_name")
        if not quand or not groupe:
            continue
        nom = champ(v, "victim", "post_title", "name")
        domaine = re.sub(r"^(?:https?://)?(?:www\.)?", "", champ(v, "domain", "website")).split("/")[0].rsplit(".", 1)[0]
        for k in {cle(re.sub(r"\.(?:com|fr|net|org|eu)$", "", nom.lower())).replace(" ", ""), re.sub(r"[^a-z0-9]", "", plat(domaine))} - {""}:
            for i in par_cle.get(k, []):
                if abs((date_de(i["date"]) - quand).days) <= 60:
                    ajouter(i, [groupe[:40]], "Ransomware.live", "https://www.ransomware.live/group/" + urllib.parse.quote(groupe.lower()))
                    relies += 1
    return relies


def techniques_du_groupe(fiche):
    """Les techniques d'une fiche de groupe, l'accès initial d'abord."""
    while isinstance(fiche, list):
        fiche = fiche[0] if fiche else {}
    if isinstance(fiche.get("group"), dict):
        fiche = fiche["group"]
    sortie = []
    for t in fiche.get("ttps") or []:
        tactique = champ(t, "tactic_name", "tactic", "name")
        for x in t.get("techniques") or []:
            n = re.search(r"T\d{4}(?:\.\d{3})?", champ(x, "technique_id", "id"))
            if n and not any(s["id"] == n.group() for s in sortie):
                sortie.append({"id": n.group(), "nom": champ(x, "technique_name", "name")[:70], "entree": "initial" in tactique.lower()})
    return sorted(sortie, key=lambda s: not s["entree"])


def resume(incidents):
    """Ce que le registre dit d'un attaquant. Un volume inconnu reste absent : il ne vaut pas zéro."""
    r = {"n": len(incidents), "dernier": max(i["date"] for i in incidents)}
    somme = sum(i.get("personnes", 0) for i in incidents)
    if somme:
        r["personnes"] = somme
    for k in ("lignes", "go"):
        v = sum(i.get("volume", {}).get(k, 0) for i in incidents)
        if v:
            r[k] = round(v, 1) if k == "go" else v
    return r


def bilan(incidents, depuis, groupes_an=()):
    """Les attaquants sur un an. groupes_an : le nombre de victimes que chaque groupe revendique sur Ransomware.live, sans leurs noms.

    Les deux comptes se recoupent : on garde le plus grand, jamais leur somme.
    """
    compte, avec_fiche = {}, {cle_attaquant(a["nom"]) for i in incidents for a in i.get("attaquants", [])}      # une fiche existe dès 2024, même sans rien cette année
    for i in sorted(incidents, key=lambda i: i["date"], reverse=True):
        if i["date"] >= depuis:
            for a in i.get("attaquants", []):
                compte.setdefault(cle_attaquant(a["nom"]), (a, []))[1].append(i)
    lignes = []
    for k, (a, l) in compte.items():
        r = resume(l)
        lignes.append({"cle": k, "nom": nom_lisible(a["nom"]), "fiche": True, **r, "registre": r["n"], "victimes": [{"nom": i.get("organisme") or i.get("lieu"), "date": i["date"], "id": i["id"]} for i in l[:5]], "source": a["source"], "url": a["url"]})
    par_cle = {x["cle"]: x for x in lignes}
    for g in groupes_an:
        k = cle_attaquant(g["nom"])
        if not k or k in ("inconnu", "unknown"):
            continue
        if k not in par_cle:
            par_cle[k] = {"cle": k, "nom": nom_lisible(g["nom"]), "fiche": k in avec_fiche, "n": 0, "registre": 0, "victimes": [], "source": "Ransomware.live", "url": "https://www.ransomware.live/group/" + urllib.parse.quote(g["nom"].lower())}
            lignes.append(par_cle[k])
        x = par_cle[k]
        x["revendiquees"] = x.get("revendiquees", 0) + g["n"]
        x["n"] = max(x["registre"], x["revendiquees"])
    return sorted(lignes, key=lambda x: (-x["n"], -x.get("personnes", 0), x["nom"].lower()))


def plus_gros(lignes):
    """Classement par volume. Personnes et lignes de données ne se comparent pas : les personnes d'abord, puis les lignes, puis le poids."""
    return sorted((x for x in lignes if x.get("personnes") or x.get("lignes") or x.get("go")), key=lambda x: (-x.get("personnes", 0), -x.get("lignes", 0), -x.get("go", 0)))
