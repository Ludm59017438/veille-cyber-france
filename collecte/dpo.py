"""Contact du délégué à la protection des données (DPO) d'un organisme, d'après la liste publiée par la CNIL.

Liste « Organismes ayant désigné un DPO », data.gouv.fr, Licence Ouverte, mise à jour chaque mois.
Deux règles, dans le doute on ne montre rien :
- jamais une adresse qui semble porter le nom d'une personne ;
- un nom identique ne suffit pas (« Laforêt » est aussi une boucherie) : il faut un second indice, voir confirme().
"""
import csv
import datetime as dt
import io
import json
import re
import urllib.parse

JEU = "https://www.data.gouv.fr/api/1/datasets/5c926a7a634f410578005c68/"
VERSION = 2            # à augmenter pour tout rechercher de nouveau quand les règles changent
TOUS_LES = dt.timedelta(days=7)
NOUVEAUX = dt.timedelta(hours=20)      # un organisme jamais cherché : au plus un téléchargement par jour (34 Mo)
COLONNES = {"siren": "SIREN organisme désignant", "nom": "Nom organisme désignant", "ville": "Ville organisme désignant", "mail": "Moyen contact DPO email", "url": "Moyen contact DPO url"}
FORTS = r"dpo|dpd|rgpd|gdpr|cnil|cil|privacy|donnees|vieprivee|dataprotection|confidentialite|libertes|acces|personnes"
MOTS = re.compile(r"informatique|confidentialite|personnelles|personnel|personnes|protection|correspondant|mutualises?|delegue[es]?|referents?|juridique|libertes|contact|donnees|privacy|enseigne"
                  r"|services?|clients?|groupe?|global|hotels|office|droits?|legal|prive[es]?|perso|acces|infos?|mutu|data|rgpd|gdpr|cnil|dpo|dpd|cil|mes|vos|nos|vie|des|de|du|la|et|my|fr")
RACCOURCIS = {"urlr.me", "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "cutt.ly", "rebrand.ly", "lnkd.in", "t.ly", "is.gd"}      # on ne sait pas où ils mènent
PUBLICS = {"gmail", "orange", "wanadoo", "free", "yahoo", "hotmail", "outlook", "laposte", "sfr", "live", "icloud", "protonmail"}


def lettres(texte, plat):
    return re.sub(r"[^a-z]+", "", plat(texte))


def generique(adresse, nom, plat):
    """dpo@, protection.donnees@, dpo-sephora@… mais pas prenom.nom@."""
    adresse = adresse.strip().lower()
    if not re.fullmatch(r"[a-z0-9._+-]{2,64}@[a-z0-9.-]+\.[a-z]{2,}", adresse):
        return False
    local, domaine = adresse.split("@")
    reste = lettres(local, plat)
    fort = re.search(FORTS, reste)
    connus = [lettres(x, plat) for x in [*re.findall(r"[^\W\d_]{3,}", nom), *domaine.split(".")[:-1]]]
    for n in nom.split("\n"):      # le sigle : « cng » pour Centre national de gestion
        connus.append("".join(m[0] for m in re.findall(r"[a-z]+", plat(n)) if m not in ("de", "du", "des", "la", "le", "les", "et", "l", "d")))
    for mot in sorted({c for c in connus if len(c) > 2}, key=len, reverse=True):
        reste = reste.replace(mot, " ")
    reste = MOTS.sub("", reste).replace(" ", "")
    return len(reste) <= 1 and bool(fort or re.fullmatch(r"(?:contact|info|legal|juridique|clients?|serviceclients?)", lettres(local, plat)))


def adresse_web(url):
    url = (url or "").strip()
    if url and not re.match(r"https?://", url, re.I):
        url = "https://" + url
    u = urllib.parse.urlsplit(url)
    if u.scheme.lower() not in ("http", "https") or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", (u.hostname or "")) or u.username or u.hostname in RACCOURCIS or len(url) > 300 or re.search(r"[\s\"'<>]", url):
        return None
    return url


def confirme(nom, ligne, domaines, siren, cle, plat):
    """Un second indice que c'est le bon organisme : même SIREN, nom présent dans le nom de domaine, ou nom long."""
    if siren and ligne["siren"].strip() == siren:
        return True
    mots = cle(nom).split()
    compact = "".join(mots)
    for d in domaines:
        etiquettes = d.lower().split(".")
        if len(compact) >= 4 and (etiquettes[-2] not in PUBLICS or etiquettes[-2] == lettres(nom, plat)) and compact in re.sub(r"[^a-z0-9]", "", "".join(etiquettes[:-1])):
            return True
    return len(mots) >= 3 and len(compact) >= 14


def choisir(nom, lignes, collectivite, siren, cle, plat):
    """Le contact à montrer, ou None si rien n'est sûr."""
    commune = lambda l: bool(re.match(r"(?:commune|ville|mairie) d", plat(l["nom"])))
    if collectivite and any(commune(l) for l in lignes):
        lignes = [l for l in lignes if commune(l)]
        siren = siren or lignes[0]["siren"].strip() if len(lignes) == 1 else siren      # une seule commune de ce nom
    elif not collectivite:
        lignes = [l for l in lignes if not commune(l)]
    trouves = {}
    for l in lignes:
        mail, url = l["mail"].strip(), adresse_web(l["url"])
        if not generique(mail, nom + "\n" + l["nom"], plat):
            mail = ""
        domaines = [mail.split("@")[1]] if mail else []
        if url:
            domaines.append(urllib.parse.urlsplit(url).hostname)
        if domaines and confirme(nom, l, domaines, siren, cle, plat):
            trouves.setdefault((mail.lower(), url), {"nom": l["nom"].strip()[:90], "ville": l["ville"].strip()[:50], **({"mail": mail.lower()} if mail else {}), **({"url": url} if url else {})})
    if len({c.get("mail") or c.get("url") for c in trouves.values()}) != 1:      # rien, ou deux contacts différents
        return None
    return next(iter(trouves.values()))


def chercher(noms, texte, sirens, collectivites, cle, plat):
    """{nom: contact ou None}, à partir du fichier de la CNIL."""
    par_cle = {}
    for n in noms:
        par_cle.setdefault(cle(n).replace(" ", ""), []).append(n)
    lignes = {}
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=";" if ";" in texte[:400] else ",")
    if not set(COLONNES.values()) <= {c.lstrip("\ufeff") for c in lecteur.fieldnames or []}:
        raise ValueError("les colonnes de la liste des DPO ont changé")
    lecteur.fieldnames = [c.lstrip("\ufeff") for c in lecteur.fieldnames]
    for l in lecteur:
        k = cle(l[COLONNES["nom"]]).replace(" ", "")
        if k in par_cle:
            lignes.setdefault(k, []).append({c: l[t] or "" for c, t in COLONNES.items()})
    return {n: choisir(n, lignes.get(k, []), n in collectivites, sirens.get(k), cle, plat) if len(k) > 2 else None for k, liste in par_cle.items() for n in liste}


def maj(base, incidents, repertoire, corrections, maintenant, charger, cle, plat):
    """Met à jour la base {liste, vu, noms}. Renvoie le nombre de contacts connus."""
    noms = {i["organisme"] for i in incidents if i.get("organisme") and not i["organisme"].startswith(("Un ", "Une "))}
    age = maintenant - dt.datetime.fromisoformat(base["vu"]) if base.get("vu") and base.get("version") == VERSION else None
    if age is None or age > TOUS_LES or (age > NOUVEAUX and noms - set(base["noms"])):
        jeu = json.loads(charger(JEU))
        fichier = next(r for r in jeu["resources"] if r.get("format") == "csv")
        texte = charger(fichier["url"], limite=90_000_000).decode("utf-8", "replace")
        sirens = {k: f["siren"] for k, f in repertoire.get("noms", {}).items() if f.get("siren")}
        collectivites = {i["organisme"] for i in incidents if i.get("organisme") and i["secteur"] == "Collectivité"}
        trouves = chercher(noms, texte, sirens, collectivites, cle, plat)
        base.clear()
        base.update(version=VERSION, vu=maintenant.isoformat(timespec="seconds"), liste=(fichier.get("last_modified") or "")[:10], noms=dict(sorted(trouves.items())))
    for nom, contact in corrections.get("dpo", {}).items():      # null pour retirer un contact faux
        base["noms"][nom] = contact
    return sum(bool(c) for c in base["noms"].values())
