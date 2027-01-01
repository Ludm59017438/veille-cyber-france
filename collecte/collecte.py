"""Collecte de la veille : lit les flux, garde les incidents français, écrit les fichiers du site.

Lancé toutes les 30 minutes par .github/workflows/mise-a-jour.yml. Python seul, sans rien installer.
Lancer à la main :  python3 collecte/collecte.py
"""
import csv
import datetime as dt
import email.utils
import functools
import html
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

ICI = Path(__file__).resolve().parent
DATA = ICI.parent / "site" / "data"
PARIS = ZoneInfo("Europe/Paris")
UTC = dt.timezone.utc
GARDE_JOURS = 365      # durée de conservation d'un incident
MEME_INCIDENT = 30     # un article sur le même organisme dans ce délai rejoint l'incident
AGE_MAX_ARTICLE = 10   # un article plus vieux n'ouvre pas d'incident
DEPOT = os.environ.get("GITHUB_REPOSITORY", "")
AGENT = f"veille-cyber-france/1.0 (+https://github.com/{DEPOT})" if DEPOT else "veille-cyber-france/1.0"


# ---------- Outils ----------

def lire(chemin, defaut):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaut


def ecrire(chemin, donnees):
    """Écrit d'un coup, pour ne jamais laisser un fichier à moitié rempli."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(chemin)


def telecharger(url, limite=8_000_000, entetes=None):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*", **(entetes or {})})
    with urllib.request.urlopen(req, timeout=30) as rep:
        corps = rep.read(limite + 1)
    if len(corps) > limite:
        raise ValueError("réponse trop grosse")
    return corps


@functools.lru_cache(maxsize=100_000)
def plat(texte):
    """Minuscules, sans accents, apostrophes droites : « Hôpital » et « hopital » se valent."""
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'").replace("œ", "oe"))
    return "".join(c for c in texte if not unicodedata.combining(c)).lower()


def propre(texte, limite=300):
    texte = html.unescape(re.sub(r"<[^>]+>", " ", texte or ""))
    return re.sub(r"\s+", " ", texte).strip()[:limite]


def lien_sur(url):
    url = (url or "").strip()
    return url if re.match(r"^https?://[^\s<>\"']+$", url, re.I) else None


def date_de(valeur):
    valeur = (valeur or "").strip()
    for lecture in (email.utils.parsedate_to_datetime, lambda v: dt.datetime.fromisoformat(v.replace("Z", "+00:00"))):
        try:
            d = lecture(valeur)
            return d if d.tzinfo else d.replace(tzinfo=UTC)
        except (ValueError, TypeError, IndexError):
            continue
    return None


# ---------- Flux ----------

def lire_flux(corps):
    """Articles d'un flux RSS ou Atom : titre, lien, date, chapô."""
    corps = corps.strip()
    if b"<!ENTITY" in corps:
        raise ValueError("flux refusé : il déclare des entités XML")
    racine = ET.fromstring(corps)
    nom = lambda e: e.tag.rsplit("}", 1)[-1].lower() if isinstance(e.tag, str) else ""
    articles = []
    for e in racine.iter():
        if nom(e) not in ("item", "entry"):
            continue
        champs = {}
        for c in e:
            n = nom(c)
            if n == "link" and not (c.text or "").strip():
                if c.get("rel", "alternate") == "alternate":
                    champs.setdefault("link", c.get("href"))
            else:
                champs.setdefault(n, "".join(c.itertext()))
        titre = propre(champs.get("title"))
        lien = lien_sur(champs.get("link"))
        quand = date_de(champs.get("pubdate") or champs.get("published") or champs.get("updated") or champs.get("date"))
        if titre and lien and quand:
            articles.append({"titre": titre, "url": lien, "date": quand,
                             "chapo": propre(champs.get("description") or champs.get("summary"), 600),
                             "entete": propre((champs.get("description") or "").strip().split("\n")[0], 600),
                             "categorie": plat(propre(champs.get("category")))})
    if not articles:
        raise ValueError("aucun article lisible dans le flux")
    return articles


# ---------- Tri ----------

CYBER = re.compile(
    r"cyber-?\s?attaqu|cyber-?incident|pirat(?:age|es?\b|ees?\b|er\b)|\bhack|ransomware|rancongiciel|defigur|\bddos\b|deni de service"
    r"|(?:fuites?|vols?|violations?) (?:\w+ )?(?:de |des |d')(?:ses |leurs )?donnees|en fuite\b|donnees .{0,60}(?:vole|derobe|expose|compromis|dans la nature)"
    r"|(?:attaque|intrusion|incident) (?:informatique|de (?:cyber)?securite)|acces non autorise|\bfuite (?:revendiquee|potentielle|massive)"
    r"|accede aux (?:donnees|dossiers)|en fuite$")
# Ce qui parle de sécurité sans annoncer d'incident : conseils, études, justice, failles logicielles.
PAS_INCIDENT = re.compile(
    r"^(?:\[[^\]]*\] )?(?:comment|pourquoi|que faire|qui |quel|faut-il|peut-on)\b|\bconseils?\b(?! (?:regional|departemental|municipal))|\bguide\b|\bbilan\b|barometre|\betude\b"
    r"|\btops?\b|condamn|interpell|arrestation|\barrete|\bproces\b|garde a vue|mis en examen|vulnerabilit|\bcve-|correctif|\bfailles?\b"
    r"|sensibilis|exercice|\bformation|projet de loi|recrute|\bforums?\b|\barnaque|\bkit\b|selon (?:kaspersky|fortiguard|une etude)"
    r"|chiffres|\bhausse des\b|se proteger|protegez|iptv|streaming|film pirate|telechargement")
ETRANGER = re.compile(
    r"etats-unis|americain|\busa\b|britanni|royaume-uni|\blondres\b|allemagne|allemand|espagn|itali|belg|bruxelles|suisse|geneve|lausanne"
    r"|canad|quebec|montreal|\bchin|russ|ukrain|japon|coree|\binde\b|indien|australi|pays-bas|neerland|polo[gn]|portug|bresil|mexi|iran|israel"
    r"|turqu|maroc|marocain|alger|tunisi|senegal|luxembourg|suede|norveg|danemark|finland|autrich|grec|\bgoogle\b|microsoft|\bapple\b|amazon|\bopenai\b|crypto\.com|datadog")
FRANCE = re.compile(r"\bfrance\b|francais|\.fr\b|\bministere\b|prefecture|\bchu\b|\bmairie\b|conseil (?:departemental|regional)|hexagone|cnil\b|anssi\b")

NON_CONFIRME = re.compile(r"(?:aucune?|pas|non|sans)\b[^.:;]{0,45}confirm\w*|a confirmer|confirmer\b")
CONFIRME = re.compile(r"confirm|reconnai|\balerte(?:nt)? (?:ses|les)|\binform\w+ (?:ses|les)|previen\w+|avertit|\bannonce")
REVENDIQUE = re.compile(r"revendi[qc]|affirme|pretend|\baurait|\bseraient?\b|pourrait|presum|mis en vente|a vendre")

SECTEURS = [
    ("Santé", r"hopital|hospitali|\bchu\b|clinique|sante|medica|laboratoire|pharma|ophtalmo|dentaire"),
    ("Éducation", r"lycee|universit|\becoles?\b|college|campus|etudiant|academie"),
    ("Collectivité", r"\bmairie|\bville de|commune|departement|\bregion\b|metropole|agglomeration|municipal|collectivite"),
    ("État", r"ministere|prefecture|\.gouv\.|impots|gendarmerie|police nationale|agence nationale"),
    ("Sport et associations", r"federation|association|\bclub\b|sapeurs-pompiers|\bstade\b|loge "),
    ("Banque et assurance", r"banque|assuranc|mutuelle|credit "),
    ("Transport", r"aeroport|transports?\b|stationnement|compagnie aerienne"),
    ("Médias", r"journal|magazine|\bradio\b|television"),
    ("Commerce", r"boutique|magasin|enseigne|e-commerce|hotel|restaurant"),
]


class Reperes:
    """Lieux et organismes connus, préparés une fois pour toutes."""

    def __init__(self, lieux, organismes):
        self.lieux = {}
        for nom, (x, y, pop, dep) in lieux["villes"].items():      # de la plus petite à la plus grande
            self.lieux[plat(nom)] = {"nom": nom, "x": x, "y": y, "pop": pop, "dep": dep}
        self.deps = {plat(n): {"nom": n, "x": x, "y": y, "pop": 0, "dep": ""} for n, (x, y) in lieux["departements"].items()}
        self.organismes = []
        for nom, secteur, autres in organismes["organismes"]:
            for a in {nom, *autres}:
                court = len(a) <= 7      # noms courts (Free, Caf, Orange) : la casse doit être exacte
                texte = a if court else plat(a)
                self.organismes.append((re.compile(r"(?<![\w-])" + re.escape(texte) + r"(?![\w-])"), court, nom, secteur, len(a)))
        self.organismes.sort(key=lambda o: -o[4])

    def organisme(self, texte, entier=False):
        """entier : le texte est déjà un nom ; « GEODIS, groupe SNCF » n'est pas la SNCF."""
        brut, p = texte.replace("’", "'"), plat(texte)
        for motif, court, nom, secteur, taille in self.organismes:
            if motif.search(brut if court else p) and not (entier and taille < 0.5 * len(re.sub(r"\([^)]*\)", "", p).strip())):
                return nom, secteur
        return None


INSTITUTION = re.compile(
    r"(?:mairie|ville|villes|commune|hopital|hospitalier\w*|chu|ch|clinique|lycee\s?(?:[\w'-]+ ){0,3}|college|universite|metropole|agglomeration|aeroport|office|pompiers|departement|conseil \w+|prefecture)"
    r" (?:de la |de l'|de |du |des |d'|a )?$")
# Noms de communes qui sont aussi des mots, des marques ou des prénoms : il faut « ville de… » devant.
AMBIGUS = {"orange", "die", "free", "france", "suite", "contes", "sens", "tours", "nord", "les", "la", "le", "bourse", "vif", "cadre", "us", "y", "eu",
           "paris-l'hopital", "marine", "martin", "sauve", "ham", "ger", "pin", "bois", "fleury", "carrefour", "auchan", "marchais", "saint-louis", "vienne", "france-travail"}


def trouver_lieu(titre, rep):
    """La ville ou le département nommé dans le titre, seulement si la tournure le dit assez clairement."""
    texte = titre.replace("’", "'")
    mots = [(m.start(), m.end()) for m in re.finditer(r"[^\s,:;!?()«»\"]+", texte)]
    candidats = []
    for i in range(len(mots)):
        for n in range(4, 0, -1):
            if i + n > len(mots):
                continue
            debut, fin = mots[i][0], mots[i + n - 1][1]
            bout = texte[debut:fin]
            if re.match(r"[dl]'", bout) and len(bout) > 2:
                debut += 2
                bout = bout[2:]
            bout = bout.rstrip(".'")
            if not bout[:1].isupper():
                continue
            cle, avant = plat(bout), plat(texte[:debut])
            tete = not avant.strip() or avant.rstrip().endswith("]")
            deux_points = texte[debut + len(bout):].lstrip().startswith(":")
            inst = bool(INSTITUTION.search(avant))
            dep = rep.deps.get(cle)
            if dep and dep["nom"] != "Paris" and ((tete and deux_points) or re.search(r"(?:en|dans l[ae']s?|departement (?:de l[a']|du|des?|de)|conseil departemental (?:de l[a']|du|des?|de)) ?$", avant)):
                candidats.append((4, n, dep))
                continue
            v = rep.lieux.get(cle)
            if not v:
                continue
            if inst:
                candidats.append((5, n, v))
            elif cle in AMBIGUS:
                continue
            elif re.search(r"\ba $", avant) and v["pop"] >= 3000:
                candidats.append((3, n, v))
            elif texte[:debut].endswith("(") and v["pop"] >= 3000:
                candidats.append((3, n, v))
            elif tete and deux_points and v["pop"] >= 10000:
                candidats.append((3, n, v))
            elif re.search(r"(?:\bde |\bd')$", avant) and v["pop"] >= 3000:
                candidats.append((2, n, v))
            elif re.search(r"(?:pirate|attaque|vise|touche|cible|paralyse) $", avant) and v["pop"] >= 5000:
                candidats.append((2, n, v))
            elif v["pop"] >= 100000:
                candidats.append((1, n, v))
    return max(candidats, key=lambda c: (c[0], c[1]))[2] if candidats else None


ATTAQUE = (r"(?:cyber-?attaques?|piratages?|fuites? (?:massive |potentielle )?de données(?: personnelles)?|vols? de données|violations? de données|"
           r"intrusions?|attaques? informatiques?|ransomwares?|rançongiciels?|incidents? de (?:cyber)?sécurité)")
VERBES = (r"(?:est |a été |sont |ont été |serait |aurait été )?(?:de nouveau |encore |à nouveau )?(?:victimes?|touchée?s?|piratée?s?|visée?s?|ciblée?s?|frappée?s?|paralysée?s?|"
          r"confirment?|alerte(?:nt)?|annonce(?:nt)?|informe(?:nt)?|subi(?:t|ssent)|reconna[iî](?:t|ssent)|prévien(?:t|nent)|avertit|redoute|suspend)\b")
COUPE = r"(?= ?[:,;(«!?]| – | — |\.\s|$| après\b| qui\b| dont\b| avec\b| le \d| ce \w+di\b| : )"


VAGUES = {"etat", "l'etat", "la france", "france", "bercy", "entreprises", "collectivites", "plusieurs villes", "hopitaux"}


def nettoyer_organisme(nom):
    nom = re.sub(r"\s*\((?:via|chez|mairie)\b[^)]*\)", "", nom, flags=re.I)
    nom = re.sub(r"^(?:\[[^\]]*\]\s*)", "", nom).strip(" .«»\"'-–—:")
    nom = re.sub(r"^(?:les? clients? d(?:e|u)|le site (?:internet |web )?d(?:e |u |es ))\s*", "", nom, flags=re.I)
    nom = re.sub(r"^(?:l[’']|la |le |les )(?=(?:mairie|ville|commune|clinique|hôpital|chu|lycée|université|département|région|métropole|fédération|fabricant|hébergeur|cuisiniste)\b)", "", nom, flags=re.I)
    nom = re.sub(r"^(?:fabricant|hébergeur|cuisiniste|groupe|géant)\s+(?=[A-Z])", "", nom, flags=re.I)
    return nom[:1].upper() + nom[1:] if 2 <= len(nom) <= 70 else None


def trouver_organisme(titre, rep, titre_organisme=False):
    """(nom, secteur) de l'organisme touché. None si le titre ne le dit pas clairement."""
    if titre_organisme:
        nom = nettoyer_organisme(titre)
        return rep.organisme(nom or "", entier=True) or (nom, None)
    t = re.sub(r"^\[[^\]]*\]\s*", "", titre.replace("’", "'"))
    avant, sep, suite = t.partition(" :")
    nom = None
    if sep and len(avant) <= 70 and not CYBER.search(plat(avant)) and not re.search(r"donnees|identite|securite", plat(avant)):
        nom = avant
    elif sep and not CYBER.search(plat(avant)):
        t = suite.strip()      # « Données personnelles : la mairie de… » : le nom est après les deux-points
    if not nom:
        m = re.search(ATTAQUE + r"\s+(?:\w+ ){0,2}?(?:de l'|de la |du |des |de |d'|à l'|à la |à |au |aux |chez |contre |visant |touchant |sur )(l'|la |le |les )?([A-ZÉÈÎ0-9a-z][^:,;(«!?]{1,60}?)" + COUPE, t, re.I)
        if m and re.search(r"[A-ZÉÈÎ]", m.group(2)) and not re.match(r"(?:données|ses|leurs|son|clients)\b", m.group(2), re.I):
            nom = m.group(2)
            nom = re.split(r"\s+" + VERBES, nom)[0]
    if not nom:
        m = re.match(r"([^:,;(«!?]{2,70}?)\s+" + VERBES, t)
        if m and not CYBER.search(plat(m.group(1))):
            nom = m.group(1)
    if not nom:      # « Datadog, géant de la surveillance, frappé par… »
        m = re.match(r"([A-ZÉÈÎ][\w.&' -]{1,40}), [^:,]{3,60}, " + VERBES, t)
        nom = m and m.group(1)
    if nom and plat(nom) in VAGUES:
        nom = None
    nom = nettoyer_organisme(nom) if nom else None
    connu = rep.organisme(nom, entier=True) if nom else rep.organisme(t)
    return connu or (nom, None)


def cle_organisme(nom):
    c = re.sub(r"\([^)]*\)", "", plat(nom or ""))
    c = re.sub(r"\b(?:mairie|ville|commune|municipalite|departement)\b|\b(?:de|du|des|la|le|les|d|l|sas|sa|sarl|groupe|france)\b|[^a-z0-9]+", " ", c)
    return " ".join(c.split())


def cle_incident(organisme, lieu):
    """Ce qui identifie la victime : son nom, sinon la ville citée."""
    return cle_organisme(organisme) or cle_organisme(lieu)


STATUT_SOURCE = {"confirmed": "Confirmé", "claimed": "Revendiqué", "unconfirmed": "Revendiqué", "credible": "Signalé"}


def statut(titre):
    p = NON_CONFIRME.sub(" ", plat(titre))
    if CONFIRME.search(p):
        return "Confirmé"
    return "Revendiqué" if REVENDIQUE.search(p) else "Signalé"


def secteur_de(texte):
    p = plat(texte)
    return next((nom for nom, motif in SECTEURS if re.search(motif, p)), "Autre")


def analyser(article, source, rep):
    """L'incident décrit par un article, ou None s'il n'en annonce pas un qui touche la France."""
    titre, p = article["titre"], plat(article["titre"])
    liste = source.get("titre_organisme")
    if liste and article.get("categorie") in ("false", "fake", "denied", "refuted", "debunked"):
        return None
    if not liste and (not CYBER.search(p) or PAS_INCIDENT.search(p)):
        return None
    lieu = trouver_lieu(titre, rep)
    nom, secteur = trouver_organisme(titre, rep, liste)
    connu = secteur is not None
    chapo = plat(article.get("chapo", ""))
    if not (lieu or connu):
        if ETRANGER.search(p) or (liste and ETRANGER.search(chapo[:300])):
            return None
        if not source.get("france") and not FRANCE.search(chapo if liste else p):
            return None
    return {"organisme": nom, "lieu": lieu, "secteur": secteur or secteur_de((nom or "") + " " + titre),
            "statut": STATUT_SOURCE.get(article.get("categorie"), "Revendiqué" if "revendi" in chapo else "Signalé") if liste else statut(titre)}


COLLE = re.compile(
    r"(?<=[\w»)]) (?=(?:Le|La|Les|Un|Une|Des|Du|Dans|Selon|Après|Même|Nouvelle?s?|Spécialisée?|Ce|Cette|Ironie|Décidément|INTERVIEW|[LD][’'][A-ZÉ]\w+) )"
    r"|(?<!\b[dDlL]e)(?<!\bdu)(?<!\bdes)(?<!\bla)(?<!\bles)(?<!\bchez)(?<!\bet)(?<!\bà)(?<!\bpar)(?<!\bpour)(?<=[a-zà-ÿ0-9»)]) "
    r"(?=[A-ZÉÈ][\w’'.&+-]+(?:,| informe| confirme| et [a-z]| de [a-z]| d['’][a-z]))")


def premiere_phrase(texte, nom=""):
    """Le titre placé en tête du chapô, sans la suite de l'article collée derrière."""
    while nom and plat(texte).startswith(plat(nom) + " : "):
        texte = texte[len(nom) + 3:]
    phrase = re.split(r"\s*(?:…|\.\.\.|[.!?] |Mise à jour|Mis à jour|\[Mise)", texte)[0]
    # Une majuscule en pleine phrase, sans ponctuation avant : la suite de l'article est collée au titre.
    suite = COLLE.search(phrase, 35)
    if suite:
        phrase = phrase[:suite.start()]
    return phrase if len(phrase) <= 150 else phrase[:150].rsplit(" ", 1)[0] + "…"


# ---------- Regroupement ----------

VIDES = set("le la les un une des de du d l et ou en au aux a pour par sur dans avec sans est sont apres que qui ses son sa cyberattaque fuite donnees piratage victime personnelles clients".split())


def mots_de(titre):
    return {m for m in re.findall(r"[a-z0-9]+", plat(titre)) if len(m) > 2 and m not in VIDES}


def proches(a, b):
    a, b = mots_de(a), mots_de(b)
    return len(a & b) >= 3 and len(a & b) / len(a | b) >= 0.5


FORCE = {"Signalé": 0, "Revendiqué": 1, "Confirmé": 2}


def ajouter(incidents, article, source, trouve):
    """Rattache l'article à un incident connu, ou en ouvre un."""
    jour = article["date"].astimezone(PARIS).date().isoformat()
    vu = article["date"]
    cle = cle_incident(trouve["organisme"], trouve["lieu"] and trouve["lieu"]["nom"])
    for i in incidents:
        ecart = abs((vu - date_de(i["dernier"])).days)
        meme = cle and cle == cle_incident(i.get("organisme"), i.get("lieu")) and ecart <= MEME_INCIDENT
        if meme or (ecart <= 4 and any(proches(article["titre"], a["titre"]) for a in i["articles"])):
            i["articles"].append({"titre": article["titre"], "source": source["nom"], "url": article["url"], "date": jour})
            i["dernier"] = max(i["dernier"], vu.astimezone(UTC).isoformat(timespec="seconds"))
            i["date"] = min(i["date"], jour)
            if FORCE[trouve["statut"]] > FORCE[i["statut"]]:
                i["statut"] = trouve["statut"]
            if not i.get("lieu") and trouve["lieu"]:
                poser_lieu(i, trouve["lieu"])
            if i["secteur"] == "Autre":
                i["secteur"] = trouve["secteur"]
            i["organisme"] = i.get("organisme") or trouve["organisme"]
            return i
    i = {"id": re.sub(r"[^a-z0-9]+", "-", plat(trouve["organisme"] or article["titre"]))[:50].strip("-") + "-" + jour,
         "date": jour, "dernier": vu.astimezone(UTC).isoformat(timespec="seconds"), "organisme": trouve["organisme"],
         "secteur": trouve["secteur"], "statut": trouve["statut"],
         "articles": [{"titre": article["titre"], "source": source["nom"], "url": article["url"], "date": jour}]}
    if trouve["lieu"]:
        poser_lieu(i, trouve["lieu"])
    incidents.append(i)
    return i


def poser_lieu(incident, lieu):
    incident.update(lieu=lieu["nom"], x=lieu["x"], y=lieu["y"])


def corriger(incidents, corrections, rep):
    """Applique corrections.json : ce qu'une personne a décidé l'emporte toujours."""
    retires = set(corrections.get("retirer", []))
    gardes = []
    for i in incidents:
        adresses = {a["url"] for a in i["articles"]}
        if i["id"] in retires or adresses & retires:
            continue
        for cle in adresses | {i["id"]}:
            c = corrections.get("modifier", {}).get(cle, {})
            i.update({k: v for k, v in c.items() if k in ("organisme", "secteur", "statut", "resume")})
            if "lieu" in c:
                for k in ("lieu", "x", "y"):
                    i.pop(k, None)
                v = rep.lieux.get(plat(c["lieu"])) or rep.deps.get(plat(c["lieu"]))
                if v:
                    poser_lieu(i, v)
        gardes.append(i)
    return gardes


# ---------- Chiffres ----------

MOIS = ("janv", "fevr", "mars", "avri", "mai", "juin", "juil", "aout", "sept", "octo", "nove", "dece")


def mois_de(valeur):
    """« 2026-05 », « 15/05/2026 », « 05/2026 », « mai 2026 » donnent « 2026-05 »."""
    v = plat(valeur.strip())
    m = re.match(r"(\d{4})[-/. ](\d{1,2})(?!\d)", v)
    if m:
        an, mo = m.group(1), int(m.group(2))
    elif m := re.match(r"(?:\d{1,2}[-/. ])?(\d{1,2})[-/. ](\d{4})(?!\d)", v):
        an, mo = m.group(2), int(m.group(1))
    elif m := re.match(r"(?:\d{1,2}[- ])?([a-z]{3,9})\.?[-/ ](\d{4}|\d{2})$", v):
        an = m.group(2) if len(m.group(2)) == 4 else "20" + m.group(2)
        mo = next((n for n, d in enumerate(MOIS, 1) if d.startswith(m.group(1)[:4]) or m.group(1).startswith(d)), 0)
    else:
        return None
    return f"{an}-{mo:02d}" if 1 <= mo <= 12 and "2018" <= an <= "2100" else None


def cnil_par_mois(texte):
    """Notifications par mois. La colonne de date se reconnaît à son contenu ; un fichier incompris est refusé."""
    debut = texte[:20_000]
    separateur = max(";,\t|", key=debut.count)
    lignes = [l for l in csv.reader(io.StringIO(texte), delimiter=separateur) if any(c.strip() for c in l)]
    essai = lignes[1:200]
    largeur = max((len(l) for l in essai), default=0)
    notes = [sum(bool(mois_de(l[n])) for l in essai if len(l) > n) for n in range(largeur)]
    if not notes or max(notes) < 0.8 * len(essai):
        raise ValueError("date introuvable, début du fichier : " + " / ".join(propre(" ; ".join(l), 50) for l in lignes[:2]))
    col = notes.index(max(notes))      # la première colonne de dates : celle de la notification
    mois = Counter(mois_de(l[col]) for l in lignes[1:] if len(l) > col)
    illisibles = mois.pop(None, 0)
    if sum(mois.values()) < 1000 or illisibles > 0.05 * len(lignes):
        raise ValueError("dates illisibles dans le fichier CNIL")
    return dict(sorted(mois.items()))


def maj_cnil(chiffres, maintenant, charger=telecharger):
    bloc = chiffres.setdefault("cnil", {})
    if bloc.get("verifie") == maintenant.date().isoformat():
        return
    fiche = json.loads(charger("https://www.data.gouv.fr/api/1/datasets/5cd42a86634f4147a23df1be/"))
    res = max((r for r in fiche["resources"] if r.get("format") == "csv"), key=lambda r: r.get("last_modified") or "")
    if res["url"] != bloc.get("fichier"):
        corps = charger(res["url"], limite=80_000_000)
        if corps[:2] in (b"\xff\xfe", b"\xfe\xff"):
            texte = corps.decode("utf-16")
        else:
            try:
                texte = corps.decode("utf-8-sig")
            except UnicodeDecodeError:
                texte = corps.decode("cp1252")
        mois = cnil_par_mois(texte)
        bloc.update(mois=dict(list(mois.items())[-12:]), fichier=res["url"])
    bloc["verifie"] = maintenant.date().isoformat()


def totaux_rancongiciels(victimes, maintenant):
    """Ne garde que des nombres. Le nom des victimes n'est jamais écrit : ce sont des menaces, souvent fausses."""
    groupes, semaines, annee = Counter(), Counter(), 0
    lundi = maintenant.date() - dt.timedelta(days=maintenant.weekday())
    for v in victimes:
        quand = date_de(str(v.get("discovered") or v.get("published") or ""))
        if not quand or quand > maintenant + dt.timedelta(days=1):
            continue
        j = quand.date()
        annee += j.year == maintenant.year
        if (maintenant.date() - j).days < 90:
            groupes[str(v.get("group_name") or v.get("group") or "inconnu")[:40]] += 1
        n = (lundi - (j - dt.timedelta(days=j.weekday()))).days // 7
        if 0 <= n < 13:
            semaines[n] += 1
    return {"annee": maintenant.year, "total_annee": annee, "total_90j": sum(groupes.values()),
            "groupes_90j": [{"nom": g, "n": n} for g, n in groupes.most_common(6)],
            "semaines": [{"lundi": (lundi - dt.timedelta(weeks=n)).isoformat(), "n": semaines[n]} for n in range(12, -1, -1)]}


def maj_rancongiciels(chiffres, maintenant, charger=telecharger):
    avant = date_de(chiffres.get("rancongiciels", {}).get("maj"))
    if avant and maintenant - avant < dt.timedelta(hours=2):
        return
    jeton = os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    if jeton:
        brut = charger("https://api-pro.ransomware.live/victims/?country=FR", limite=30_000_000, entetes={"X-API-KEY": jeton})
    else:
        brut = charger("https://api.ransomware.live/v2/countryvictims/FR", limite=30_000_000)
    victimes = json.loads(brut)
    if isinstance(victimes, dict):
        victimes = victimes.get("victims") or victimes.get("data") or []
    if not isinstance(victimes, list) or not victimes:
        raise ValueError("réponse inattendue")
    chiffres["rancongiciels"] = {**totaux_rancongiciels(victimes, maintenant), "maj": maintenant.isoformat(timespec="seconds")}


# ---------- Programme ----------

def flux_sortant(incidents, chemin, adresse):
    lignes = []
    for i in incidents[:50]:
        a = i["articles"][0]
        titre = (i.get("organisme") + " : " if i.get("organisme") else "") + (i.get("resume") or a["titre"])
        lignes.append(f"<item><title>{escape(titre)}</title><link>{escape(a['url'])}</link><guid isPermaLink=\"false\">{escape(i['id'])}</guid>"
                      f"<pubDate>{email.utils.format_datetime(date_de(i['dernier']))}</pubDate><description>{escape(i['statut'] + ', ' + a['source'])}</description></item>")
    Path(chemin).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Veille cyber France</title>'
                            f"<link>{escape(adresse)}</link><description>Incidents cyber signalés en France</description><language>fr</language>"
                            + "".join(lignes) + "</channel></rss>\n", encoding="utf-8")


def principal(maintenant=None, charger=telecharger):
    maintenant = maintenant or dt.datetime.now(UTC)
    config = lire(ICI / "sources.json", {})
    rep = Reperes(lire(ICI / "lieux.json", {}), lire(ICI / "organismes.json", {}))
    corrections = lire(ICI / "corrections.json", {})
    incidents = lire(DATA / "incidents.json", {"incidents": []})["incidents"]
    chiffres = lire(DATA / "chiffres.json", {})
    connus = {a["url"] for i in incidents for a in i["articles"]}
    etat = {"maj": maintenant.isoformat(timespec="seconds"), "sources": [], "alerte": None}

    def essai(nom, site, action):
        ligne = {"nom": nom, "site": site, "ok": True}
        try:
            ligne.update(action() or {})
        except Exception as e:       # une source en panne ne doit jamais arrêter les autres
            ligne.update(ok=False, erreur=f"{type(e).__name__} : {e}"[:160])
        print(("ok    " if ligne["ok"] else "PANNE ") + nom, ligne.get("lus", ""), ligne.get("erreur", ""))
        etat["sources"].append(ligne)

    for s in config["sources"]:
        def lecture(s=s):
            articles = lire_flux(charger(s["url"]))
            nouveaux = 0
            for a in sorted(articles, key=lambda a: a["date"]):
                age = maintenant - a["date"]
                if a["url"] in connus or age > dt.timedelta(days=AGE_MAX_ARTICLE) or age < -dt.timedelta(days=1):
                    continue
                trouve = analyser(a, s, rep)
                if trouve:
                    if s.get("titre_organisme") and a["chapo"]:      # le titre n'est qu'un nom : on montre le début du chapô
                        nom = nettoyer_organisme(a["titre"]) or a["titre"]
                        a["titre"] = nom + " : " + premiere_phrase(a["entete"] or a["chapo"], nom)
                    ajouter(incidents, a, s, trouve)
                    connus.add(a["url"])
                    nouveaux += 1
            return {"lus": len(articles), "nouveaux": nouveaux}
        essai(s["nom"], s["site"], lecture)

    def alertes():
        derniere = max(lire_flux(charger(config["alertes"]["url"])), key=lambda a: a["date"])
        if maintenant - derniere["date"] < dt.timedelta(days=14):
            etat["alerte"] = {"titre": derniere["titre"], "url": derniere["url"], "date": derniere["date"].astimezone(PARIS).date().isoformat()}
    essai(config["alertes"]["nom"], config["alertes"]["site"], alertes)
    essai("CNIL", "https://www.data.gouv.fr/datasets/5cd42a86634f4147a23df1be", lambda: maj_cnil(chiffres, maintenant, charger))
    essai("Ransomware.live", "https://www.ransomware.live", lambda: maj_rancongiciels(chiffres, maintenant, charger))

    limite = (maintenant - dt.timedelta(days=GARDE_JOURS)).date().isoformat()
    incidents = [i for i in corriger(incidents, corrections, rep) if i["date"] >= limite]
    incidents.sort(key=lambda i: (i["date"], i["dernier"]), reverse=True)
    ecrire(DATA / "incidents.json", {"incidents": incidents, "cascades": corrections.get("cascades", [])})
    ecrire(DATA / "chiffres.json", chiffres)
    ecrire(DATA / "etat.json", etat)
    proprio, _, nom = DEPOT.partition("/")
    flux_sortant(incidents, DATA.parent / "feed.xml", f"https://{proprio.lower()}.github.io/{nom}/" if nom else "https://example.org/")
    pannes = sum(not s["ok"] for s in etat["sources"])
    print(f"{len(incidents)} incidents, {pannes} source(s) en panne")
    if pannes == len(etat["sources"]):
        sys.exit("Aucune source ne répond : rien n'est publié, l'ancien site reste en ligne.")


if __name__ == "__main__":
    principal()
