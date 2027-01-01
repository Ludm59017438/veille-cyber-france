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
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import attaquants  # noqa: E402  (collecte/attaquants.py)
import failles  # noqa: E402  (collecte/failles.py)
import annuaire  # noqa: E402  (collecte/annuaire.py)
import dpo  # noqa: E402  (collecte/dpo.py)
import pages  # noqa: E402  (collecte/pages.py)

DATA = ICI.parent / "site" / "data"
PARIS = ZoneInfo("Europe/Paris")
UTC = dt.timezone.utc
GARDE_JOURS = 3650     # durée de conservation dans le registre
ACCUEIL_JOURS = 100    # ce que charge la page d'accueil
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


def adresse_permise(url):
    """Seulement le web public : un flux piégé ne doit pas nous envoyer lire une adresse interne."""
    u = urllib.parse.urlsplit(url)
    hote = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or "." not in hote and ":" not in hote or hote.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        return ipaddress.ip_address(hote).is_global
    except ValueError:
        return not re.fullmatch(r"[\d.x]+", hote)      # 2130706433 ou 0x7f.1 : des adresses déguisées


class Redirection(urllib.request.HTTPRedirectHandler):
    """Ne suit une redirection que vers le web public, et jamais en emportant une clé."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not adresse_permise(newurl) or req.has_header("X-api-key") or req.has_header("Authorization"):
            raise ValueError("redirection refusée")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_ouvrir = urllib.request.build_opener(Redirection).open


def telecharger(url, limite=8_000_000, entetes=None):
    if not adresse_permise(url):
        raise ValueError("adresse refusée")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*", **(entetes or {})})
    with _ouvrir(req, timeout=30) as rep:
        if (entetes or {}).get("Accept") == "text/html" and rep.headers.get("tdm-reservation") == "1":
            raise ValueError("fouille de textes refusée par le site")
        corps = rep.read(limite + 1)
    if len(corps) > limite:
        raise ValueError("réponse trop grosse")
    return corps


_robots = {}


def autorise(url, charger):
    """Le site accepte-t-il qu'un robot lise cette adresse ? Un robots.txt absent vaut accord."""
    hote = "/".join(url.split("/")[:3])
    if hote not in _robots:
        regles = urllib.robotparser.RobotFileParser()
        try:
            regles.parse(charger(hote + "/robots.txt", limite=1_000_000).decode("utf-8", "replace").splitlines())
        except Exception:
            regles.parse([])
        _robots[hote] = regles
    return _robots[hote].can_fetch("veille-cyber-france", url)


def delai_robots(url):
    """Le temps que le site demande entre deux lectures, en secondes."""
    regles = _robots.get("/".join(url.split("/")[:3]))
    return min(30, float(regles.crawl_delay("veille-cyber-france") or 0)) if regles else 0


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
    r"|\btops?\b|condamn|interpellation|interpelles?\b(?! [a-z]+ [a-z]+ez\b)|arrestation|\barretes?\b|\bproces\b|garde a vue|mis en examen|ouvre une enquete|parquet|vulnerabilit|\bcve-|correctif|\bfailles?\b"
    r"|sensibilis|exercice|\bformation|projet de loi|recrute|\bforums?\b|\barnaque|\bkit\b|selon (?:kaspersky|fortiguard|une etude)"
    r"|chiffres|\bhausse des\b|se proteger|protegez|iptv|streaming|film pirate|telechargement")
# Dans la presse générale, ces tournures annoncent un papier d'ensemble, pas un incident précis.
ENSEMBLE = re.compile(r"cyberattaques\b|fuites de donnees\b|piratages\b|pourquoi|premier ministre|gouvernement|face a|dans le viseur|la france |vague de|que faire|bons reflexes|en cas de|comment |qui est ")
ETRANGER = re.compile(
    r"etats-unis|americain|\busa\b|britanni|royaume-uni|\blondres\b|allemagne|allemand|espagn|itali|belg|bruxelles|suisse|geneve|lausanne"
    r"|canad|quebec|montreal|\bchin|russ|ukrain|japon|coree|\binde\b|indien|australi|pays-bas|neerland|polo[gn]|portug|bresil|mexi|iran|israel"
    r"|turqu|maroc|marocain|alger|tunisi|senegal|luxembourg|suede|norveg|danemark|finland|autrich|grec|\bgoogle\b|microsoft|\bapple\b|amazon|\bopenai\b|crypto\.com|datadog")
FRANCE = re.compile(r"\bfrance\b|francais|\.fr\b|\bministere\b|prefecture|\bchu\b|\bmairie\b|conseil (?:departemental|regional)|hexagone|cnil\b|anssi\b")

NON_CONFIRME = re.compile(r"(?:aucune?|pas|non|sans)\b[^.:;]{0,45}confirm\w*|a confirmer|confirmer\b")
CONFIRME = re.compile(r"confirm|reconnai|\balerte(?:nt)? (?:ses|les)|\binform\w+ (?:ses|les)|previen\w+|avertit|\bannonce")
REVENDIQUE = re.compile(r"revendi[qc]|affirme|pretend|\baurai(?:en)?t\b|\bserai(?:en)?t\b|pourrai(?:en)?t|presum|mis en vente|met en vente|a vendre|menacent? de (?:divulguer|publier|diffuser)")

SECTEURS = [
    ("Santé", r"hopital|hospitali|\bchu\b|clinique|sante\b|medica|laboratoire|pharma|ophtalmo|dentaire|patients"),
    ("Éducation", r"lycee|universit|\becoles?\b|college|campus|etudiant|academie|eleves|parcoursup|formation"),
    ("Collectivité", r"\bmairie|\bville d[e']|commune\b|communal|departement|\bregion\b|metropole|agglomeration|municipal|collectivite"),
    ("État", r"ministere|prefecture|\.gouv\.|impots|gendarmerie|police nationale|agence nationale|chambre de commerce"),
    ("Immobilier", r"immobili|syndic|copropri|loyers|logement|bailleur"),
    ("Banque et assurance", r"banque|banc?aire|assuranc|mutuelle|credit |fraude|transactions"),
    ("Sport et associations", r"federation|association|\bclub\b|sapeurs-pompiers|\bstade\b|loge |salles? de sport|gymnast|licencies|sportive"),
    ("Transport", r"aeroport|transports?\b|stationnement|compagnie aerienne|logistique"),
    ("Médias", r"journal|magazine|\bradio\b|television|presse"),
    ("Commerce", r"boutique|magasin|enseigne|commerce|hotel|restaurant|livraison|jouets|fleurs|vente|bricolage|high-tech|alimentation|commandes"),
    ("Numérique", r"informatique|logiciel|hebergeur|plateforme|chat en ligne|editeur|numerique|en ligne|technolog"),
]
# Les noms de secteur des premières versions, ramenés à une seule liste.
SECTEUR_UNIQUE = {"Sport": "Sport et associations", "Télécoms": "Numérique", "Automobile": "Industrie et services",
                  "Entreprise": "Industrie et services", "Droit": "Industrie et services"}


class Reperes:
    """Lieux et organismes connus, préparés une fois pour toutes."""

    def __init__(self, lieux, organismes):
        self.lieux = {}
        for nom, (x, y, pop, dep) in lieux["villes"].items():      # de la plus petite à la plus grande
            self.lieux[plat(nom)] = {"nom": nom, "x": x, "y": y, "pop": pop, "dep": dep}
        self.codes = lieux.get("codes", {})
        self.sans_tiret = {k.replace("'", "-").replace(" ", "-"): v for k, v in self.lieux.items()}
        self.deps = {plat(n): {"nom": n, "x": x, "y": y, "pop": 0, "dep": ""} for n, (x, y) in lieux["departements"].items()}
        # Un même prestataire écrit de plusieurs façons
        self.prestataires = {cle_organisme(a).replace(" ", ""): n for a, n in organismes.get("prestataires", {}).items()}
        self.organismes = []
        self.noms_exacts = organismes.get("noms", {})
        self.noms = {plat(n): v for n, v in organismes.get("noms", {}).items()}
        self.sieges = {plat(n): self.lieux.get(plat(v)) for n, v in organismes.get("sieges", {}).items()}
        self.sieges.update({n: self.lieux.get(plat(v[1])) for n, v in self.noms.items() if v[1]})
        for nom, secteur, autres in organismes["organismes"]:
            for a in {nom, *autres}:
                court = len(a) <= 7      # noms courts (Free, Caf, Orange) : la casse doit être exacte
                texte = a if court else plat(a)
                self.organismes.append((re.compile(r"(?<![\w-])" + re.escape(texte) + r"(?![\w-])"), court, nom, secteur, len(a)))
        self.organismes.sort(key=lambda o: -o[4])

    def commune(self, nom):
        """« NEUILLY-SUR-SEINE », « MARSEILLE 13EME », « PARIS 17 » : l'écriture de l'annuaire des entreprises."""
        cle = re.sub(r" \d+(?:er|e|eme)?(?: arrondissement)?$", "", plat(nom)).replace("'", "-").replace(" ", "-")
        return self.sans_tiret.get(cle) or self.sans_tiret.get(re.sub(r"^st(e?)-", r"saint\1-", cle))

    def organisme(self, texte, entier=False):
        """entier : le texte est déjà un nom ; « GEODIS, groupe SNCF » n'est pas la SNCF."""
        brut, p = texte.replace("’", "'"), plat(texte)
        for motif, court, nom, secteur, taille in self.organismes:
            if motif.search(brut if court else p) and not (entier and taille < 0.5 * len(re.sub(r"\([^)]*\)", "", p).strip())):
                return nom, secteur
        return None

    def nommes(self, texte):
        """Tous les organismes connus cités dans le texte."""
        brut, p = texte.replace("’", "'"), plat(texte)
        return {nom for motif, court, nom, _, _ in self.organismes if motif.search(brut if court else p)}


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
          r"confirme(?:nt)?|alerte(?:nt)?|annonce(?:nt)?|informe(?:nt)?|subi(?:t|ssent)|reconna[iî](?:t|ssent)|prévien(?:t|nent)|avertit|redoute|suspend)\b")
COUPE = r"(?= ?[:,;(«!?]| – | — |\.\s|$| après\b| qui\b| dont\b| avec\b| le \d| ce \w+di\b| : )"


VAGUES = {"etat", "l'etat", "la france", "france", "bercy", "entreprises", "collectivites", "plusieurs villes", "hopitaux",
          "ia", "internet", "tech", "high-tech", "info", "justice", "insolite", "economie", "faits divers", "cybersecurite", "securite", "numerique", "video", "exclusif"}


def nettoyer_organisme(nom):
    nom = re.sub(r"\s*\((?:via|chez|mairie)\b[^)]*\)", "", nom, flags=re.I)
    nom = re.sub(r"^(?:\[[^\]]*\]\s*)", "", nom).strip(" .«»\"'-–—:")
    nom = re.sub(r"^(?:les? clients? d(?:e|u)|le site (?:internet |web )?d(?:e |u |es ))\s*", "", nom, flags=re.I)
    nom = re.sub(r"^(?:l[’']|la |le |les )(?=(?:mairie|ville|commune|clinique|hôpital|chu|lycée|université|département|région|métropole|fédération|fabricant|hébergeur|cuisiniste)\b)", "", nom, flags=re.I)
    nom = re.sub(r"^(?:le |la )?(?:français|française|start-up|spécialiste|éditeur) (?=[A-Z])", "", nom, flags=re.I)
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
    anonyme = re.match(r"\s*(Une? [^:,;(«!?]{4,60}?)(?=,|;|\s+" + VERBES + ")", suite) if sep and plat(avant) in {**rep.lieux, **rep.deps} else None
    if anonyme:      # « Paris : un grand cabinet d'avocats, … victime » : la victime n'est pas la ville
        return nettoyer_organisme(anonyme.group(1)), None
    if sep and plat(avant).strip("«» ") in VAGUES:
        t, sep = suite.strip(), ""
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


@functools.lru_cache(maxsize=50_000)
def cle_organisme(nom):
    c = re.sub(r"\([^)]*\)", "", plat(nom or "").replace("’", "'"))
    c = re.sub(r"^(?:la )?societe d(?:e|es|u) ", "", c)      # « Société des eaux de l'Est » et « Eaux de l'Est »
    c = re.sub(r"\b(?:mairie|ville|commune|municipalite|departement)\b|\b(?:de|du|des|la|le|les|d|l|sas|sa|sarl|groupe|france)\b|[^a-z0-9]+", " ", c)
    return " ".join(c.split())


def cle_incident(organisme, lieu):
    """Ce qui identifie la victime : son nom, sinon la ville citée."""
    return (cle_organisme(organisme) or cle_organisme(lieu)).replace(" ", "")      # « FamilyWall » et « Family Wall »


# FrenchBreaches écrit « Revendication crédible, non confirmée » pour credible, « Fuite confirmée chez un prestataire » pour potential_provider.
STATUT_SOURCE = {"confirmed": "Confirmé", "potential_provider": "Confirmé", "claimed": "Revendiqué", "unconfirmed": "Revendiqué", "credible": "Revendiqué"}


def statut_des_titres(i):
    """Un « Signalé » dont un titre dit « revendiqué » ou « confirme » était mal classé."""
    if i["statut"] == "Signalé":
        i["statut"] = max((statut(a["titre"]) for a in i["articles"] if a["source"] not in ("Bonjour la fuite", "Have I Been Pwned") and a.get("langue") != "en"),
                          key=FORCE.get, default="Signalé")


def statut(titre):
    p = NON_CONFIRME.sub(" ", plat(titre))
    if CONFIRME.search(p):
        return "Confirmé"
    return "Revendiqué" if REVENDIQUE.search(p) else "Signalé"


def secteur_de(texte):
    p = plat(texte)
    return next((nom for nom, motif in SECTEURS if re.search(motif, p)), "Autre")


# ---------- Sources en anglais ----------
# On reste prudent : l'article doit citer la France et un organisme que le site connaît déjà.

CYBER_EN = re.compile(r"\bbreach|\bhack|cyber-?\s?attack|ransomware|data (?:leak|theft)|stolen|\bleak|deface|\bddos\b|intrusion|extort")
PAS_INCIDENT_EN = re.compile(r"^(?:how|why|what|when|who|inside)\b|\bguide\b|\bstudy\b|survey|\breport:|\bbest\b|\bworst\b|in other news|roundup|arrest|sentenc|pleads|charged|extradit|\bflaws?\b|vulnerabilit|\bpatch|\bcve-|zero-day")
FRANCE_EN = re.compile(r"\bfrance(?:'s)?\b|\bfrench\b|\bparis\b")
CONFIRME_EN = re.compile(r"confirm|admit|disclos|notif|acknowledg|\bsays\b|\bsaid\b")
REVENDIQUE_EN = re.compile(r"\bclaim|alleged|purported")
SUJET_EN = re.compile(r"cyber|hack|breach|ransomware|malware|phishing|vulnerab|\bflaws?\b|\bcve-|zero-day|spyware|botnet|encrypt|cryptograph|data leak|exploit|stolen|backdoor|security")
RUBRIQUES_EN = [("Justice", r"arrest|sentenc|charged|plead|extradit|indict|\bcourt\b|\bjail|prison|\bfined?\b|takedown|seiz"),
                ("Failles", r"vulnerab|\bflaws?\b|\bcve-|\bpatch|zero-day|exploit"), ("Analyse", r"\bstudy\b|survey|report finds|^how\b|^why\b|^inside\b|\bworst\b|analysis")]
NOMS_EN = [(r"national assembly|french parliament", "Assemblée nationale"), (r"interior ministry|ministry of the interior", "Ministère de l'Intérieur"), (r"postal service|la poste", "La Poste"),
           (r"land registry|tax (?:website|authority|office|agency)|finance ministry", "Direction générale des finances publiques"), (r"id agency|passport.{0,20}\b(?:site|website|agency)|france titres|\bants\b", "France Titres (ANTS)"),
           (r"football federation", "Fédération française de football"), (r"unemployment agency|employment agency", "France Travail")]


def analyser_en(article, rep):
    p, tout = plat(article["titre"]), plat(article["titre"] + " " + article.get("chapo", ""))
    if not CYBER_EN.search(p) or PAS_INCIDENT_EN.search(p) or not FRANCE_EN.search(tout):
        return None
    connu = rep.organisme(article["titre"])
    if not connu and FRANCE_EN.search(p):
        nom = next((n for motif, n in NOMS_EN if re.search(motif, p)), None)
        connu = rep.organisme(nom) or (nom, "État") if nom else None
    if not connu:      # « Louis Vuitton » : un nom exact dont le siège est en France
        connu = next(((n, v[0]) for n, v in rep.noms_exacts.items() if v[1] and len(n) >= 6 and re.search(r"(?<!\w)" + re.escape(plat(n)) + r"(?!\w)", p)), None)
    if not connu:
        return None
    return {"organisme": connu[0], "lieu": None, "secteur": connu[1],
            "statut": "Revendiqué" if REVENDIQUE_EN.search(p) else "Confirmé" if CONFIRME_EN.search(p) else "Signalé"}


def rubrique_en(article):
    p = plat(article["titre"])
    if not SUJET_EN.search(p):
        return None
    return next((nom for nom, motif in RUBRIQUES_EN if re.search(motif, p)), "Actualité" if FRANCE_EN.search(p) else "International")


# ---------- Have I Been Pwned ----------

def completer_hibp(incidents, fuites):
    """Nombre de comptes touchés, pour les incidents DÉJÀ connus. Le site n'en tire pas une base à part : la licence l'interdit."""
    par_cle = {}
    for i in incidents:
        par_cle.setdefault(cle_organisme(i.get("organisme")).replace(" ", ""), []).append(i)
    n = 0
    for f in fuites:
        if f.get("IsFabricated") or f.get("IsSpamList") or f.get("IsMalware") or f.get("IsStealerLog") or f.get("IsSensitive") or f.get("IsRetired"):
            continue
        cles = {re.sub(r"[^a-z0-9]", "", plat(f.get("Title", ""))), re.sub(r"[^a-z0-9]", "", plat(f.get("Domain", "").rsplit(".", 1)[0]))} - {""}
        for i in {id(x): x for k in cles if len(k) >= 4 for x in par_cle.get(k, [])}.values():
            jour, url = f.get("BreachDate", "")[:10], "https://haveibeenpwned.com/Breach/" + str(f.get("Name"))
            if date_de(jour) and abs((date_de(i["date"]) - date_de(jour)).days) <= 75 and not any(a["url"] == url for a in i["articles"]):
                comptes = f"{int(f['PwnCount']):,}".replace(",", " ")
                i["articles"].append({"titre": f"{i['organisme']} : {comptes} comptes recensés", "source": "Have I Been Pwned", "url": url, "date": f.get("AddedDate", jour)[:10], "lu": 0})
                n += 1
    return n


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
    if not source.get("france") and not liste:
        if ENSEMBLE.search(p) or not (nom or lieu):
            return None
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


SUJET = re.compile(r"cyber|pirat|\bhack|faille|vulnerabilit|\bcve-|phishing|hameconnage|malware|rancon|ransomware|logiciel espion|fuites? de donnees"
                   r"|vols? de donnees|violations? de donnees|deni de service|zero-day|infostealer|botnet|chiffrement")
PAS_SUJET = re.compile(r"cerveau|iptv|streaming|film|serie|telechargement|cyberpunk|cyber ?monday|cybertruck|pirates? des caraibes|promo|bon plan")
RUBRIQUES = [
    ("Justice", r"condamn|interpellation|arrestation|\bproces\b|garde a vue|mis(?:e|es)? en examen|sanction|\bamende (?:de|record)|\bjuge|parquet|enquete|demantel|prison|tribunal"
                r"|detention|ecroue|extrad|inculp|plaide coupable|europol|interpol|\bfbi\b|mise en demeure|suspects?\b|plainte|gendarm|policiers|cybercriminels? arrete"),
    ("Failles", r"faille|vulnerabilit|\bcve-|correctif|zero-day|mise a jour de securite|patch"),
    ("Analyse", r"etude|barometre|bilan|rapport|chiffres|comment |pourquoi |analyse|tribune|retour d'experience|\bselon "),
]


def rubrique(article, source):
    """Classe un article cyber qui n'est pas un incident français. None s'il est hors sujet."""
    p = plat(article["titre"])
    regulateur = source.get("actualites_seules") and re.search(r"sanction|amende|mise en demeure|violation", p)
    if source.get("titre_organisme") or PAS_SUJET.search(p) or not (SUJET.search(p) or regulateur):
        return None
    # « arrêté » et « interpellé », avec leurs accents : sans eux, on les confond avec « arrêter » et « interpelle ».
    if regulateur or re.search(r"\b(?:arrêtée?s?|interpellée?s?)\b", article["titre"].lower()):
        return "Justice"
    for nom, motif in RUBRIQUES:
        if re.search(motif, p):
            return nom
    return "International" if ETRANGER.search(p) else "Actualité"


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
        autre = cle_incident(i.get("organisme"), i.get("lieu"))
        if meme or (ecart <= 4 and not (cle and autre) and any(proches(article["titre"], a["titre"]) for a in i["articles"])):
            i["articles"].append({"titre": article["titre"], "source": source["nom"], "url": article["url"], "date": jour, **({"langue": "en"} if source.get("langue") == "en" else {})})
            i["dernier"] = max(i["dernier"], vu.astimezone(UTC).isoformat(timespec="seconds"))
            i["date"] = min(i["date"], jour)
            if FORCE[trouve["statut"]] > FORCE[i["statut"]]:
                i["statut"] = trouve["statut"]
            if not i.get("lieu") and trouve["lieu"]:
                poser_lieu(i, trouve["lieu"])
            if i["secteur"] == "Autre":
                i["secteur"] = trouve["secteur"]
            i["organisme"] = i.get("organisme") or trouve["organisme"]
            if trouve.get("via"):
                i.setdefault("via", trouve["via"])
            return i
    i = {"id": re.sub(r"[^a-z0-9]+", "-", plat(trouve["organisme"] or article["titre"]))[:50].strip("-") + "-" + jour,
         "date": jour, "dernier": vu.astimezone(UTC).isoformat(timespec="seconds"), "organisme": trouve["organisme"],
         "secteur": trouve["secteur"], "statut": trouve["statut"],
         "articles": [{"titre": article["titre"], "source": source["nom"], "url": article["url"], "date": jour, **({"langue": "en"} if source.get("langue") == "en" else {})}]}
    if trouve["lieu"]:
        poser_lieu(i, trouve["lieu"])
    if trouve.get("via"):
        i["via"] = trouve["via"]
    incidents.append(i)
    return i


def poser_lieu(incident, lieu):
    incident.update(lieu=lieu["nom"], x=lieu["x"], y=lieu["y"])


NOMBRE = re.compile(r"(\d{1,3}(?:[ .\u00a0\u202f]\d{3})+|\d+(?:,\d+)?)\s*(millions?|milliers)?\s*(?:de |d['’])?(?:\w+ )?"
                    r"(?:personnes|clients|patients|usagers|abonnes|membres|licencies|utilisateurs|adherents|comptes|eleves|assures|agents|contacts|fiches|joueurs|abonnements|victimes|citoyens|allocataires|salaries|voyageurs|beneficiaires|candidats|donateurs|electeurs|internautes|profils|particuliers)\b")


def personnes(texte):
    """Le plus grand nombre de personnes annoncé, ou None."""
    trouves = []
    for n, unite in NOMBRE.findall(plat(texte)):
        v = float(re.sub(r"[ .\u00a0\u202f]", "", n).replace(",", "."))
        v *= 1_000_000 if unite.startswith("million") else 1000 if unite == "milliers" else 1
        if 20 <= v <= 70_000_000 and not (not unite and 1990 <= v <= 2100):
            trouves.append(int(v))
    return max(trouves, default=None)


LIGNES = re.compile(r"(\d{1,3}(?: \d{3})+|\d+(?:[.,]\d+)?)\s*(milliards?|millions?|milliers)?\s*(?:de |d['’])?(?:enregistrements|lignes|donnees|amendes|numeros de telephone)\b")
POIDS = re.compile(r"(\d+(?: \d{3})*(?:[.,]\d+)?)\s?\+?\s?(go|gb|to|tb)\b")


def volume(textes):
    """Le plus grand volume annoncé, hors nombre de personnes : {"lignes": 120000000, "go": 1.69}. Vide si rien n'est dit."""
    lignes, go = [], []
    for texte in textes:
        p = plat(texte)
        for n, unite in LIGNES.findall(p):
            v = float(n.replace(" ", "").replace(",", ".")) * (1e9 if unite.startswith("milliard") else 1e6 if unite.startswith("million") else 1e3 if unite else 1)
            if v >= 1000 and not (not unite and 1990 <= v <= 2100):
                lignes.append(round(v))
        for n, unite in POIDS.findall(p):
            v = float(n.replace(" ", "").replace(",", ".")) * (1000 if unite[0] == "t" else 1)
            if 0 < v <= 100_000:
                go.append(v)
    return {**({"lignes": max(lignes)} if lignes else {}), **({"go": max(go)} if go else {})}


def prestataire(titre, organisme):
    """« Fitness Park (via Resamania) », « piratage de son prestataire Basware », « cyberattaque chez Resamania »."""
    t = titre.replace("’", "'")
    m = (re.search(r"\((?:via|chez) ([^)/]{2,40})", t, re.I)
         or re.search(r"\bprestataire,? ([A-Z][\w.&-]+(?: [A-Z][\w.&-]+)?)", t)
         or re.search(r"\bvia ([A-Z][\w.&-]+)", t)
         or re.search(r"(?i:attaque|piratage|sécurité|incident) (?:de|chez|contre) ([A-Z]\w[\w.&-]+|i[A-Z]\w+)", t))
    if not m:
        return None
    nom = m.group(1).strip(" .,-")
    a, b = cle_organisme(nom), cle_organisme(organisme)
    return None if not a or not b or not nom[0].isalnum() or a in b or b in a or plat(nom) in VAGUES else nom


def enrichir(i, rep):
    """Ce qui se déduit des titres : secteur, département, nombre de personnes, prestataire."""
    titres = " . ".join([i.get("resume") or ""] + [a["titre"] for a in i["articles"]])
    i["secteur"] = SECTEUR_UNIQUE.get(i["secteur"], i["secteur"])
    if plat(i.get("organisme") or "") in rep.noms:
        i["secteur"] = rep.noms[plat(i["organisme"])][0]
    if i["secteur"] == "Autre":
        i["secteur"] = secteur_de((i.get("organisme") or "") + " " + titres)
    if i.get("lieu"):
        cle = plat(i["lieu"])
        v = rep.lieux.get(cle)
        i["dep"] = rep.deps[cle]["nom"] if cle in rep.deps and cle != "paris" else rep.codes.get(v["dep"]) if v else None
    elif rep.sieges.get(plat(i.get("organisme") or "")):      # aucune ville citée : on place l'organisme à son siège, et on le dit
        v = rep.sieges[plat(i["organisme"])]
        i["siege"] = {"lieu": v["nom"], "x": v["x"], "y": v["y"], "dep": rep.codes.get(v["dep"])}
    if i.get("lieu"):
        i.pop("siege", None)
    n = personnes(titres)
    if n and n > i.get("personnes", 0):
        i["personnes"] = n
    v = volume([a["titre"] for a in i["articles"] if a.get("langue") != "en"])
    if v:
        i["volume"] = v
    else:
        i.pop("volume", None)
    if i.get("via"):
        i["via"] = rep.prestataires.get(cle_organisme(i["via"]).replace(" ", ""), i["via"])
    if not i.get("via"):
        for a in i["articles"]:
            v = prestataire(a["titre"], i.get("organisme"))
            if v:
                i["via"] = v
                break


def reunir(a, b):
    """Verse l'incident b dans a. L'ancien identifiant est gardé : son lien continue de marcher."""
    vus = {x["url"] for x in a["articles"]}
    a["articles"] += [x for x in b["articles"] if x["url"] not in vus]
    a["date"], a["dernier"] = min(a["date"], b["date"]), max(a["dernier"], b["dernier"])
    if FORCE[b["statut"]] > FORCE[a["statut"]]:
        a["statut"] = b["statut"]
    if a["secteur"] == "Autre":
        a["secteur"] = b["secteur"]
    if b.get("personnes", 0) > a.get("personnes", 0):
        a["personnes"] = b["personnes"]
    if b.get("donnees"):
        a["donnees"] = [t for t, _ in DONNEES if t in {*a.get("donnees", []), *b["donnees"]}]
    for k, nom in (("methodes", "nom"), ("cves", "cve"), ("attaquants", "nom")):
        for x in b.get(k, []):
            if not any(y[nom] == x[nom] for y in a.setdefault(k, [])):
                a[k].append(x)
        if not a.get(k):
            a.pop(k, None)
    refs = [*a.get("refs", []), *filter(None, [b.get("ref")]), *b.get("refs", [])]
    if refs:
        a["refs"] = list(dict.fromkeys(refs))
    for k in ("via", "lieu", "x", "y", "dep", "resume"):
        if k in b and (k not in ("x", "y", "dep") or a.get("lieu") == b.get("lieu")):
            a.setdefault(k, b[k])
    a["anciens"] = list(dict.fromkeys([*a.get("anciens", []), b["id"], *b.get("anciens", [])]))


def date_passee(jour, aujourdhui):
    """Un incident ne peut pas dater de demain. « 2027-12-28 » lu le 1er janvier 2027 est une faute d'année ; un jour d'avance, un décalage horaire."""
    if jour <= aujourdhui:
        return jour
    d, limite = dt.date.fromisoformat(jour), dt.date.fromisoformat(aujourdhui)
    if (d - limite).days <= 2:
        return aujourdhui
    an_avant = f"{d.year - 1}{'-02-28' if jour[5:] == '02-29' else jour[4:]}"
    return an_avant if an_avant <= aujourdhui else aujourdhui


def dates_passees(incidents, aujourdhui):
    for i in incidents:
        i["date"] = date_passee(i["date"], aujourdhui)
        i["dernier"] = date_passee(i["dernier"][:10], aujourdhui) + i["dernier"][10:]
        for a in i["articles"]:
            a["date"] = date_passee(a["date"], aujourdhui)


def fusionner(incidents, corrections):
    """Réunit les doublons : même nom à une espace ou un accent près, ou paire désignée dans corrections.json."""
    retires, par_id = set(), {i["id"]: i for i in incidents}
    for garde, *autres in corrections.get("fusionner", []):
        for autre in autres:
            if garde in par_id and autre in par_id:
                reunir(par_id[garde], par_id.pop(autre))
                retires.add(autre)
    groupes = {}
    for i in incidents:
        if i["id"] not in retires and cle_organisme(i.get("organisme")):
            groupes.setdefault(cle_incident(i["organisme"], None), []).append(i)
    for groupe in groupes.values():
        groupe.sort(key=lambda i: i["date"])
        a = groupe[0]
        for b in groupe[1:]:
            if (date_de(b["date"]) - date_de(a["date"])).days <= MEME_INCIDENT:
                if len(b["articles"]) > len(a["articles"]):
                    a, b = b, a
                reunir(a, b)
                retires.add(b["id"])
            else:
                a = b
    incidents[:] = [i for i in incidents if i["id"] not in retires]
    return len(retires)


def detacher(incidents, corrections, rep):
    """Un article rangé chez la mauvaise victime ouvre son propre incident. corrections.json : "detacher": {adresse: {organisme, lieu…}}"""
    for url, c in corrections.get("detacher", {}).items():
        i = next((i for i in incidents if any(a["url"] == url for a in i["articles"])), None)
        if not i or i["organisme"] == c["organisme"] or len(i["articles"]) < 2:
            continue
        a = next(a for a in i["articles"] if a["url"] == url)
        i["articles"].remove(a)
        for k in ("methodes", "attaquants", "cves"):
            if k in i:
                i[k] = [m for m in i[k] if m.get("url") != url]
        i["date"] = min(x["date"] for x in i["articles"])
        nouveau = {"id": re.sub(r"[^a-z0-9]+", "-", plat(c["organisme"]))[:50].strip("-") + "-" + a["date"], "date": a["date"], "dernier": a["date"] + "T12:00:00+00:00",
                   "organisme": c["organisme"], "secteur": c.get("secteur", "Autre"), "statut": c.get("statut", statut(a["titre"])), "articles": [a]}
        if c.get("lieu") and rep.lieux.get(plat(c["lieu"])):
            poser_lieu(nouveau, rep.lieux[plat(c["lieu"])])
        incidents.append(nouveau)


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
            i.update({k: v for k, v in c.items() if k in ("organisme", "secteur", "statut", "resume", "via", "personnes", "dep", "donnees", "methodes", "cves", "attaquants")})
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


def repartition(lignes, mois_des_lignes, retenus, entete, motif, plusieurs=False):
    """Les valeurs les plus fréquentes d'une colonne, sur les mois retenus."""
    col = next((n for n, c in enumerate(entete) if re.search(motif, plat(c))), None)
    if col is None:
        return []
    compte = Counter()
    for l, m in zip(lignes, mois_des_lignes):
        if m in retenus and len(l) > col:
            # « Commerce ; réparation d''automobiles… » est un seul secteur : on garde sa première partie.
            brut = l[col].replace("''", "'")
            if plusieurs:      # plusieurs réponses séparées par des virgules, chacune avec ses exemples entre parenthèses
                valeurs = {propre(v, 90) for v in re.split(r";|,\s*(?=[A-ZÉÈÀÊ])", re.sub(r"\([^)]*\)?", "", brut))}
            else:
                valeurs = {propre(re.split(r"\s*;\s*", brut)[0], 90)}
            for v in valeurs:
                if v:
                    compte[v] += 1
    return [{"nom": v, "n": n} for v, n in compte.most_common(8)] if 2 <= len(compte) <= 400 and not any(mois_de(v) for v in compte) else []


def cnil_par_mois(texte, details=None):
    """Notifications par mois. La colonne de date se reconnaît à son contenu ; un fichier incompris est refusé."""
    debut = texte[:20_000]
    # Le séparateur est celui qui revient sur presque toutes les lignes ; les virgules du texte ne comptent pas.
    extrait = debut.splitlines()[1:40]
    separateur = next((x for x in ";\t|," if sum(l.count(x) >= 1 for l in extrait) > 0.8 * len(extrait)), ";")
    lignes = [l for l in csv.reader(io.StringIO(texte), delimiter=separateur) if any(c.strip() for c in l)]
    # Dans le fichier de la CNIL, une ligne entière peut tenir entre guillemets dans la première case : on la redécoupe.
    lignes = [next(csv.reader([l[0]], delimiter=separateur)) if separateur in l[0] and not any(c.strip() for c in l[1:]) else l for l in lignes]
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
    mois = dict(sorted(mois.items()))
    if details is not None:
        # Le fichier commence par des notes : l'en-tête est la ligne juste avant la première donnée datée.
        debut_donnees = next((n for n, l in enumerate(lignes) if n and len(l) > col and mois_de(l[col])), 1)
        entete = lignes[debut_donnees - 1]
        retenus, corps = set(list(mois)[-6:]), lignes[debut_donnees:]
        des_lignes = [mois_de(l[col]) if len(l) > col else None for l in corps]
        details.update(colonnes=[propre(c, 60) for c in entete],
                       secteurs=repartition(corps, des_lignes, retenus, entete, r"^secteur|activite"),
                       types=repartition(corps, des_lignes, retenus, entete, r"typologie", plusieurs=True),
                       causes=repartition(corps, des_lignes, retenus, entete, r"origine|cause"),
                       ampleur=repartition(corps, des_lignes, retenus, entete, r"nombre.*personne|personnes? (?:impact|concern)"))
    return mois


VERSION_CNIL = 10      # à augmenter pour relire le fichier quand son analyse change


def maj_cnil(chiffres, maintenant, charger=telecharger):
    bloc = chiffres.setdefault("cnil", {})
    if bloc.get("verifie") == maintenant.date().isoformat() and bloc.get("version") == VERSION_CNIL:
        return
    fiche = json.loads(charger("https://www.data.gouv.fr/api/1/datasets/5cd42a86634f4147a23df1be/"))
    res = max((r for r in fiche["resources"] if r.get("format") == "csv"), key=lambda r: r.get("last_modified") or "")
    if res["url"] != bloc.get("fichier") or bloc.get("version") != VERSION_CNIL:
        corps = charger(res["url"], limite=80_000_000)
        if corps[:2] in (b"\xff\xfe", b"\xfe\xff"):
            texte = corps.decode("utf-16")
        else:
            try:
                texte = corps.decode("utf-8-sig")
            except UnicodeDecodeError:
                texte = corps.decode("cp1252")
        details = {}
        mois = cnil_par_mois(texte, details)
        bloc.update(mois=dict(list(mois.items())[-12:]), fichier=res["url"], version=VERSION_CNIL, **details)
    bloc["verifie"] = maintenant.date().isoformat()


def totaux_rancongiciels(victimes, maintenant):
    """Ne garde que des nombres. Le nom des victimes n'est jamais écrit : ce sont des menaces, souvent fausses."""
    groupes, groupes_an, secteurs, semaines, annee, trente = Counter(), Counter(), Counter(), Counter(), 0, 0
    lundi = maintenant.date() - dt.timedelta(days=maintenant.weekday())
    for v in victimes:
        quand = date_de(str(v.get("discovered") or v.get("published") or ""))
        if not quand or quand > maintenant + dt.timedelta(days=1):
            continue
        j = quand.date()
        annee += j.year == maintenant.year
        trente += (maintenant.date() - j).days < 30
        if (maintenant.date() - j).days < 365:
            groupes_an[str(v.get("group_name") or v.get("group") or "inconnu")[:40]] += 1
        if (maintenant.date() - j).days < 90:
            groupes[str(v.get("group_name") or v.get("group") or "inconnu")[:40]] += 1
            activite = propre(str(v.get("activity") or v.get("sector") or ""), 40)
            if activite and plat(activite) not in ("not found", "unknown", "n/a", "none"):
                secteurs[activite] += 1
        n = (lundi - (j - dt.timedelta(days=j.weekday()))).days // 7
        if 0 <= n < 13:
            semaines[n] += 1
    return {"annee": maintenant.year, "total_annee": annee, "total_90j": sum(groupes.values()), "total_30j": trente,
            "groupes_90j": [{"nom": g, "n": n} for g, n in groupes.most_common(6)],
            "groupes_an": [{"nom": g, "n": n} for g, n in groupes_an.most_common(30)],
            "secteurs_90j": [{"nom": g, "n": n} for g, n in secteurs.most_common(6)],
            "semaines": [{"lundi": (lundi - dt.timedelta(weeks=n)).isoformat(), "n": semaines[n]} for n in range(12, -1, -1)]}


def maj_rancongiciels(chiffres, maintenant, charger=telecharger, incidents=()):
    avant = date_de(chiffres.get("rancongiciels", {}).get("maj"))
    jeton = os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    complet = "groupes_an" in chiffres.get("rancongiciels", {}) and (not jeton or any("techniques" in g for g in chiffres.get("rancongiciels", {}).get("groupes_90j", [])))
    if avant and maintenant - avant < dt.timedelta(hours=2) and complet:
        return
    if jeton:
        brut = charger("https://api-pro.ransomware.live/victims/?country=FR", limite=30_000_000, entetes={"X-API-KEY": jeton})
    else:
        brut = charger("https://api.ransomware.live/v2/countryvictims/FR", limite=30_000_000)
    victimes = json.loads(brut)
    if isinstance(victimes, dict):
        victimes = victimes.get("victims") or victimes.get("data") or []
    if not isinstance(victimes, list) or not victimes:
        raise ValueError("réponse inattendue")
    # Le groupe n'est noté que sur des incidents déjà rapportés par une autre source.
    print("incidents reliés à un groupe :", attaquants.relier(incidents, victimes, cle_organisme, date_de))
    anciennes = {g["nom"]: g["techniques"] for g in chiffres.get("rancongiciels", {}).get("groupes_90j", []) if g.get("techniques")}
    bloc = {**totaux_rancongiciels(victimes, maintenant), "maj": maintenant.isoformat(timespec="seconds")}
    for g in bloc["groupes_90j"] if jeton else []:
        if g["nom"] in anciennes and maintenant.hour != 4:      # les fiches de groupe changent peu : relues la nuit
            g["techniques"] = anciennes[g["nom"]]
            continue
        try:
            fiche = json.loads(charger(attaquants.API + "/groups/" + urllib.parse.quote(g["nom"].lower()), entetes={"X-API-KEY": jeton}))
            g["techniques"] = attaquants.techniques_du_groupe(fiche)[:6]
        except Exception as e:
            print("fiche du groupe illisible :", type(e).__name__)
    chiffres["rancongiciels"] = bloc


RADAR = ("https://api.cloudflare.com/client/v4/radar/attacks/layer7/top/locations/target"
         "?dateStart={}T00:00:00Z&dateEnd={}T00:00:00Z&limit=100&format=json")


def maj_radar(chiffres, maintenant, charger=telecharger):
    """Part des attaques web bloquées par Cloudflare dans le monde qui visaient la France, jour par jour."""
    jeton = os.environ.get("RADAR_API_TOKEN", "").strip()
    if not jeton:
        raise ValueError("clé Cloudflare absente")
    bloc = chiffres.setdefault("attaques_web", {"jours": {}})
    avant = date_de(bloc.get("maj"))
    aujourdhui = maintenant.date()
    jours = [aujourdhui - dt.timedelta(days=n) for n in range(90, 0, -1)]
    connus = {j: v for j, v in bloc["jours"].items() if j >= jours[0].isoformat()}
    manquants = [j for j in jours if j.isoformat() not in connus]
    if avant and maintenant - avant < dt.timedelta(hours=6) and not manquants:
        return
    # Les deux derniers jours sont relus : Cloudflare peut encore les corriger.
    for j in sorted({*manquants, *jours[-2:]}):
        rep = json.loads(charger(RADAR.format(j, j + dt.timedelta(days=1)), entetes={"Authorization": "Bearer " + jeton, "Accept": "application/json"}))
        if not rep.get("success"):
            raise ValueError("réponse refusée par Cloudflare Radar")
        fr = next((l for l in rep["result"]["top_0"] if l.get("targetCountryAlpha2") == "FR"), None)
        connus[j.isoformat()] = {"part": round(float(fr["value"]), 3) if fr else 0, "rang": int(fr["rank"]) if fr else None}
        bloc["jours"] = dict(sorted(connus.items()))      # gardé même si un appel suivant échoue
    bloc["maj"] = maintenant.isoformat(timespec="seconds")


# ---------- Bonjour la fuite ----------
# Base tenue à la main par aeris et ses contributeurs, licence MIT : https://framagit.org/aeris/bonjour-la-fuite

FUITE_DEPOT = "https://framagit.org/aeris/bonjour-la-fuite.git"
FUITE_SITE = "https://bonjourlafuite.eu.org/"
DONNEES = [
    ("E-mail", r"e-?mail|emafil|adresse de messagerie|courriel|adresse electronique"), ("Nom et prénom", r"\bnoms?\b|prenom|identite\b|etat civil"),
    ("Téléphone", r"telephon|mobile"), ("Adresse postale", r"adresses? postale|\badresses?\b(?! (?:e-?mai?l?|emaf|e?-?mails?|mail|ip|electronique|de (?:messagerie|courriel)))|code postal"),
    ("Date de naissance", r"naissance|\bage\b"), ("IBAN ou carte bancaire", r"\biban\b|\brib\b|banca|carte de paiement|mandat"),
    ("Mot de passe", r"mots? de passe|password"), ("Pièce d'identité", r"piece d'identite|carte d'identite|\bcni\b|passeport|permis de conduire|titre de sejour"),
    ("Numéro de sécurité sociale", r"securite sociale|\bnir\b"), ("Santé", r"sante\b(?!.*securite)|medica|ordonnance|patholog|handicap"),
    ("Commandes et contrats", r"commande|contrat|abonnement|achats|facture|reservation|souscription"),
]


def lire_yaml(texte):
    """Lit les fiches de Bonjour la fuite : des clés simples, des listes, et des liens sous la forme texte + adresse."""
    def nu(v):
        v = v.strip()
        return v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v
    fiche, cle = {}, None
    for ligne in texte.splitlines():
        if not ligne.strip() or ligne.strip() == "---" or ligne.lstrip().startswith("#"):
            continue
        m = re.match(r"([a-z_]+):\s*(.*)$", ligne)
        if m:
            cle = m.group(1)
            fiche[cle] = [] if not m.group(2).strip() else nu(m.group(2))
            if fiche[cle] in (">", "|", ">-", "|-"):
                fiche[cle] = ""
        elif cle and re.match(r"\s*- ", ligne):
            if isinstance(fiche[cle], list):
                fiche[cle].append(nu(re.sub(r"^\s*- ", "", ligne)))
        elif cle and re.match(r"\s+(?:href|text):", ligne) and isinstance(fiche[cle], list) and fiche[cle]:
            if "href:" in ligne:
                fiche[cle][-1] = nu(ligne.split("href:", 1)[1])
        elif cle and isinstance(fiche[cle], str):      # suite d'une valeur sur plusieurs lignes
            fiche[cle] = (fiche[cle] + " " + ligne.strip()).strip()
        elif cle and fiche[cle]:
            fiche[cle][-1] += " " + ligne.strip()
    return fiche


def types_de_donnees(liste):
    texte = " ; ".join(plat(x) for x in liste)
    return [nom for nom, motif in DONNEES if re.search(motif, texte)]


def telecharger_fuites(dossier):
    """Copie seulement les fiches, pas les images."""
    def git(*a):
        subprocess.run(["git", "-c", "core.symlinks=false", "-c", "core.hooksPath=/dev/null", *a], check=True, capture_output=True, timeout=180,
                       env={"PATH": os.environ.get("PATH", ""), "HOME": dossier, "GIT_TERMINAL_PROMPT": "0"})      # sans nos clés
    git("clone", "--depth", "1", "--filter=blob:none", "--sparse", FUITE_DEPOT, dossier)
    git("-C", dossier, "sparse-checkout", "set", "leaks")
    return {f.stem: f.read_text(encoding="utf-8") for f in sorted(Path(dossier, "leaks").glob("*.yml"))
            if not f.is_symlink() and f.stat().st_size < 200_000}


def integrer_fuites(incidents, fiches, rep):
    """Ajoute les fiches nouvelles : elles complètent un incident déjà connu, ou en ouvrent un."""
    refs = {i["ref"] for i in incidents if i.get("ref")} | {r for i in incidents for r in i.get("refs", [])}
    par_cle = {}
    for i in incidents:
        par_cle.setdefault(cle_incident(i.get("organisme"), i.get("lieu")), []).append(i)
    nouveaux = illisibles = 0
    for ref, texte in fiches.items():
        if ref in refs:
            continue
        f = lire_yaml(texte)
        nom, jour = propre(f.get("processor") if isinstance(f.get("processor"), str) else "", 90), str(f.get("date") or "")[:10]
        if not nom or not re.fullmatch(r"20\d\d-\d\d-\d\d", jour) or not date_de(jour):
            illisibles += 1
            continue
        if jour < "2024-01-01" or f.get("status") == "untrusted":      # fuite douteuse, selon ses propres auteurs
            continue
        donnees = [propre(x, 120) for x in f.get("data", [])] if isinstance(f.get("data"), list) else []
        liens = [x for x in f.get("links", []) if isinstance(x, str)] if isinstance(f.get("links"), list) else []
        url = next((u for u in map(lien_sur, liens) if u), None) or (FUITE_SITE + liens[0].lstrip("/") if liens else FUITE_SITE)
        # Sans précision, leurs fiches valent « confirmé ». On est plus prudent quand la preuve n'est qu'un article ou une revendication.
        preuves = plat(" ".join(liens + donnees))
        if f.get("status") == "claimed" or re.search(r"revendiqu|ransomware|rancongiciel|pirate-affirme", preuves):
            etat_fuite = "Revendiqué"
        elif f.get("status") == "confirmed" or any(not lien_sur(u) for u in liens):      # une capture du message de l'organisme
            etat_fuite = "Confirmé"
        else:
            etat_fuite = "Signalé"
        volume = propre(f.get("volume") if isinstance(f.get("volume"), str) else "", 80)
        nombre = personnes(volume) or (personnes(volume + " personnes") if re.fullmatch(r"[\d\s.,]+(?:millions?)?", volume) else None)
        connu = rep.organisme(nom, entier=True)
        organisme = connu[0] if connu else nettoyer_organisme(nom) or nom
        article = {"titre": organisme + " : " + ("données touchées : " + ", ".join(donnees[:4]) + ("…" if len(donnees) > 4 else "") if donnees else "fuite de données")
                   + (f" ({volume})" if volume else ""), "source": "Bonjour la fuite", "url": lien_sur(url) or FUITE_SITE, "date": jour}
        d = date_de(jour)
        proches_ = [i for i in par_cle.get(cle_incident(organisme, None), []) if abs((date_de(i["date"]) - d).days) <= 45] if cle_organisme(organisme) else []
        if proches_:
            i = min(proches_, key=lambda i: abs((date_de(i["date"]) - d).days))
            i["articles"].append(article)
            i.setdefault("refs", []).append(ref)
            if i["statut"] == "Signalé" or etat_fuite == "Confirmé":
                i["statut"] = etat_fuite
        else:
            genre = f.get("organization_type")
            secteur = connu[1] if connu else secteur_de(nom)
            if secteur == "Autre" and genre in ("association", "federation"):
                secteur = "Sport et associations"
            i = {"id": ref.replace("_", "-")[:70], "ref": ref, "date": jour, "dernier": jour + "T12:00:00+00:00", "organisme": organisme, "secteur": secteur,
                 "statut": etat_fuite, "articles": [article]}
            lieu = trouver_lieu(nom + " :", rep)
            sans_tiret = plat(re.sub(r"^(?:mairie|ville|commune) (?:de |d')", "", nom.replace("’", "'"), flags=re.I)).replace(" ", "-").replace("'", "-")
            if genre == "public_authority" or plat(nom).startswith(("saint", "mairie", "ville d", "commune")):
                exact = rep.sans_tiret.get(sans_tiret)
                lieu = exact or (None if plat(nom).startswith(("saint", "mairie", "commune")) else lieu)      # jamais une commune au nom voisin
                if exact and i["secteur"] == "Autre":
                    i["secteur"] = "Collectivité"
            elif lieu and plat(lieu["nom"]) == plat(nom):      # une marque peut porter le nom d'une ville
                lieu = None
            if lieu:
                poser_lieu(i, lieu)
            incidents.append(i)
            par_cle.setdefault(cle_incident(organisme, i.get("lieu")), []).append(i)
            nouveaux += 1
        types = types_de_donnees(donnees)
        if types:
            i["donnees"] = [t for t, _ in DONNEES if t in set(types) | set(i.get("donnees", []))]
        if nombre and nombre > i.get("personnes", 0):
            i["personnes"] = nombre
        tiers = propre(f.get("subcontractor") if isinstance(f.get("subcontractor"), str) else "", 60)
        if tiers and not i.get("via"):
            i["via"] = tiers
    return nouveaux, illisibles


def bilan_fuites(incidents, maintenant):
    """Les chiffres tirés du registre : fuites par mois, données volées, plus grosses fuites de l'année."""
    base = [i for i in incidents if i.get("ref") or i.get("refs")]
    if not base:
        return {}
    mois = Counter(i["date"][:7] for i in base if i["date"] >= "2024-09")
    an = (maintenant - dt.timedelta(days=365)).date().isoformat()
    recents = [i for i in base if i["date"] >= an]
    avec = [i for i in recents if i.get("donnees")]
    types = Counter(t for i in avec for t in i["donnees"])
    records = sorted((i for i in incidents if i["date"] >= an and i.get("personnes")), key=lambda i: -i["personnes"])[:8]
    a, m = 2024, 9
    suite = []
    while (a, m) <= (maintenant.year, maintenant.month):
        suite.append(f"{a}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return {"mois": {k: mois[k] for k in suite}, "total": len(base), "sur_un_an": len(recents), "avec_donnees": len(avec),
            "types": [{"nom": t, "n": n} for t, n in types.most_common()],
            "records": [{"nom": i.get("organisme") or i.get("lieu"), "n": i["personnes"], "date": i["date"], "statut": i["statut"], "id": i["id"], "url": i["articles"][0]["url"]} for i in records]}


# ---------- Programme ----------

def tableur(incidents, chemin):
    """Le registre en CSV, lisible par Excel (point-virgule, accents)."""
    def sur(v):
        v = str(v if v is not None else "")
        return "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r")) else v      # jamais une formule
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";")
    w.writerow(["date", "organisme", "lieu", "département", "secteur", "statut", "personnes", "prestataire", "données touchées", "attaquant", "méthode", "technique MITRE", "failles", "titre", "sources", "lien"])
    for i in incidents:
        w.writerow([sur(v) for v in (i["date"], i.get("organisme"), i.get("lieu"), i.get("dep"), i["secteur"], i["statut"], i.get("personnes"), i.get("via"), ", ".join(i.get("donnees", [])),
                                     ", ".join(a["nom"] for a in i.get("attaquants", []) if a["source"] != "Ransomware.live"),
                                     ", ".join(m["nom"] + (" (selon le pirate)" if m["pirate"] else "") for m in i.get("methodes", [])), ", ".join(m["technique"] for m in i.get("methodes", []) if m.get("technique")), ", ".join(c["cve"] + " (" + c["lien"] + ")" for c in i.get("cves", [])),
                                     i.get("resume") or i["articles"][0]["titre"], ", ".join(dict.fromkeys(a["source"] for a in i["articles"])), i["articles"][0]["url"])])
    Path(chemin).write_text(sortie.getvalue(), encoding="utf-8-sig", newline="")


REPRIS = ("registre", "chiffres", "actualites", "failles", "annuaire")
REPRIS_SI_PRESENT = ("dpo",)      # un fichier tout neuf n'est pas encore en ligne : son absence ne doit pas faire perdre le reste


def reprendre(adresse, charger=telecharger):
    """Repart des données en ligne si elles sont plus récentes que celles du dépôt, qui ne sont enregistrées qu'une fois par jour."""
    jeton = os.environ.get("GITHUB_RUN_ID", "0")
    lus = {}
    try:
        for nom in REPRIS:
            lus[nom] = json.loads(charger(f"{adresse}data/{nom}.json?reprise={jeton}", limite=30_000_000))
    except Exception as e:
        print("données en ligne illisibles, on garde celles du dépôt :", type(e).__name__)
        return False
    for nom in REPRIS_SI_PRESENT:
        try:
            lus[nom] = json.loads(charger(f"{adresse}data/{nom}.json?reprise={jeton}", limite=30_000_000))
        except Exception as e:
            print("pas encore en ligne :", nom, type(e).__name__)
    ici = lire(DATA / "registre.json", {"incidents": []})
    la = lus["registre"]
    if not isinstance(la.get("incidents"), list) or (la.get("maj") or "") <= (ici.get("maj") or "") or len(la["incidents"]) < 0.9 * len(ici["incidents"]):
        return False
    for nom, donnees in lus.items():
        ecrire(DATA / f"{nom}.json", donnees)
    print("données reprises du site en ligne :", la["maj"])
    return True


SANCTION = re.compile(r"sanction (?:de |d'un |d'une amende de )?(?:pres de )?([\d ,.]*)\s?(millions?|milliers)? ?(?:d'euros|euros)")


def maj_sanctions(chiffres, fil, incidents):
    """Les amendes de la CNIL pour un défaut de sécurité : la liste vérifiée, plus celles que son flux annonce."""
    connues = lire(ICI / "sanctions.json", {"sanctions": []})["sanctions"]
    trouvees = {s["url"]: s for s in chiffres.get("sanctions", []) if s.get("auto")}
    for a in fil.values():
        p = plat(a["titre"])
        m, nom = SANCTION.search(p), re.search(r"l['’]encontre d(?:e la société |e l['’]|es sociétés |e la |e |u |['’])([^.]+)$", a["titre"])
        if a["source"].startswith("CNIL") and m and nom and re.search(r"violation de donnees|securite", p):
            montant = float((m.group(1).replace(" ", "").replace(",", ".") or "1")) * {"m": 1e6}.get((m.group(2) or " ")[0], 1)
            trouvees[a["url"]] = {"organisme": nom.group(1).strip(), "date": a["date"][:10], "montant": int(montant), "url": a["url"], "auto": True}
    deja = {s["url"] for s in connues}
    liste = connues + [s for u, s in trouvees.items() if u not in deja]
    par_id = {x: i for i in incidents for x in (i["id"], *i.get("anciens", []))}
    for i in incidents:
        i.pop("sanction", None)
    for s in liste:
        cibles = [par_id[x] for x in s.get("incidents", []) if x in par_id]
        for i in cibles:
            i["sanction"] = {k: s[k] for k in ("date", "montant", "url")}
            i["statut"] = "Confirmé"      # la décision de la CNIL établit la fuite
        s["pages"] = [i["id"] for i in cibles]
    chiffres["sanctions"] = sorted(liste, key=lambda s: s["date"], reverse=True)


def version_du_site():
    """Le numéro en tête de CHANGELOG.md, affiché sur la page « À propos »."""
    try:
        m = re.search(r"^## (\d+\.\d+\.\d+) - ", (ICI.parent / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    except OSError:
        m = None
    return m and m.group(1)


def principal(maintenant=None, charger=telecharger, fuites=telecharger_fuites):
    maintenant = maintenant or dt.datetime.now(UTC)
    config = lire(ICI / "sources.json", {})
    rep = Reperes(lire(ICI / "lieux.json", {}), lire(ICI / "organismes.json", {}))
    corrections = lire(ICI / "corrections.json", {})
    # Le registre garde tout ; incidents.json n'est que sa partie récente, pour la page d'accueil.
    incidents = lire(DATA / "registre.json", None) or lire(DATA / "incidents.json", {"incidents": []})
    incidents = incidents["incidents"]
    aujourdhui = maintenant.astimezone(PARIS).date().isoformat()
    dates_passees(incidents, aujourdhui)
    detacher(incidents, corrections, rep)
    print("doublons réunis :", fusionner(incidents, corrections))
    # Sources retirées, parce que leurs conditions l'exigent : tout ce qui en venait disparaît aussi.
    retirees = set(config.get("retirees", []))
    for i in incidents:
        restent = [a for a in i["articles"] if a["source"] not in retirees]
        if len(restent) < len(i["articles"]):
            i["articles"] = restent
            for k in ("resume", "personnes"):
                i.pop(k, None)
    incidents = [i for i in incidents if i["articles"]]
    chiffres = lire(DATA / "chiffres.json", {})
    fil = {a["url"]: a for a in lire(DATA / "actualites.json", {"articles": []})["articles"] if a["source"] not in retirees}
    for a in fil.values():      # une règle de tri améliorée profite aussi aux articles déjà gardés
        if a["rubrique"] == "Actualité" and a.get("langue") != "en":
            a["rubrique"] = rubrique(a, {}) or "Actualité"
    connus = {a["url"]: i for i in incidents for a in i["articles"]}
    etat = {"maj": maintenant.isoformat(timespec="seconds"), "sources": [], "alerte": None, "version": version_du_site()}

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
            if not autorise(s["url"], charger):
                raise ValueError("le site refuse les robots (robots.txt)")
            articles = lire_flux(charger(s["url"]))
            nouveaux = 0
            for a in sorted(articles, key=lambda a: a["date"]):
                age = maintenant - a["date"]
                if s.get("titre_organisme") and a["url"] in connus:
                    dit = STATUT_SOURCE.get(a.get("categorie"))
                    if dit and FORCE[dit] > FORCE[connus[a["url"]]["statut"]]:      # la source a tranché depuis
                        connus[a["url"]]["statut"] = dit
                    v = prestataire(a["titre"], connus[a["url"]].get("organisme"))
                    if v:
                        connus[a["url"]].setdefault("via", v)
                if a["url"] in connus or age > dt.timedelta(days=AGE_MAX_ARTICLE) or age < -dt.timedelta(days=1):
                    continue
                anglais = s.get("langue") == "en"
                trouve = analyser_en(a, rep) if anglais else analyser(a, s, rep)
                if trouve and s.get("actualites_seules"):
                    trouve = None
                if not trouve:
                    genre = rubrique_en(a) if anglais else rubrique(a, s)
                    if genre:
                        fil.setdefault(a["url"], {"titre": a["titre"], "url": a["url"], "source": s["nom"], "rubrique": genre, **({"langue": "en"} if anglais else {}),
                                                  "date": a["date"].astimezone(UTC).isoformat(timespec="seconds")})
                if trouve:
                    brut = a["titre"]
                    if s.get("titre_organisme") and a["chapo"]:      # le titre n'est qu'un nom : on montre le début du chapô
                        nom = nettoyer_organisme(a["titre"]) or a["titre"]
                        a["titre"] = nom + " : " + premiere_phrase(a["entete"] or a["chapo"], nom)
                    trouve["via"] = None if anglais else prestataire(brut, trouve["organisme"])
                    connus[a["url"]] = ajouter(incidents, a, s, trouve)
                    fil.pop(a["url"], None)
                    nouveaux += 1
            return {"lus": len(articles), "nouveaux": nouveaux}
        essai(s["nom"], s["site"], lecture)

    def alertes():
        toutes = lire_flux(charger(config["alertes"]["url"]))
        derniere = max(toutes, key=lambda a: a["date"])
        for a in toutes:
            fil.setdefault(a["url"], {"titre": a["titre"], "url": a["url"], "source": "CERT-FR", "rubrique": "Alertes",
                                      "date": a["date"].astimezone(UTC).isoformat(timespec="seconds")})
        if maintenant - derniere["date"] < dt.timedelta(days=14):
            etat["alerte"] = {"titre": derniere["titre"], "url": derniere["url"], "date": derniere["date"].astimezone(PARIS).date().isoformat()}
    essai(config["alertes"]["nom"], config["alertes"]["site"], alertes)
    essai("CNIL", "https://www.data.gouv.fr/datasets/5cd42a86634f4147a23df1be", lambda: maj_cnil(chiffres, maintenant, charger))
    essai("Ransomware.live", "https://www.ransomware.live", lambda: maj_rancongiciels(chiffres, maintenant, charger, incidents))
    essai("Cloudflare Radar", "https://radar.cloudflare.com/security/fr", lambda: maj_radar(chiffres, maintenant, charger))

    def bonjour_la_fuite():
        bloc = chiffres.setdefault("fuites", {})
        avant = date_de(bloc.get("maj"))
        if bloc.get("version") != 2:      # règles de lecture changées : on relit toutes les fiches
            avant = None
            for i in incidents:
                i["articles"] = [a for a in i["articles"] if a["source"] != "Bonjour la fuite"]
                i.pop("ref", None)
                i.pop("refs", None)
            incidents[:] = [i for i in incidents if i["articles"]]
        if avant and maintenant - avant < dt.timedelta(hours=6):
            return {"lus": bloc.get("fiches", 0)}
        with tempfile.TemporaryDirectory() as dossier:
            fiches = fuites(dossier)
        if len(fiches) < 100:
            raise ValueError("trop peu de fiches lues")
        nouveaux, illisibles = integrer_fuites(incidents, fiches, rep)
        bloc.update(version=2, maj=maintenant.isoformat(timespec="seconds"), fiches=len(fiches), illisibles=illisibles)
        return {"lus": len(fiches), "nouveaux": nouveaux}
    essai("Bonjour la fuite", "https://bonjourlafuite.eu.org", bonjour_la_fuite)

    def hibp():
        bloc = chiffres.setdefault("hibp", {})
        if bloc.get("verifie") == maintenant.date().isoformat():
            return
        fuites = json.loads(charger("https://haveibeenpwned.com/api/v3/breaches", limite=20_000_000))
        bloc.update(verifie=maintenant.date().isoformat())
        return {"nouveaux": completer_hibp(incidents, fuites)}
    essai("Have I Been Pwned", "https://haveibeenpwned.com", hibp)

    groupes, jeton = [], os.environ.get("RANSOMWARE_LIVE_TOKEN", "").strip()
    if jeton:
        try:
            brut = json.loads(charger(attaquants.API + "/groups", entetes={"X-API-KEY": jeton}))
            brut = brut.get("groups", brut) if isinstance(brut, dict) else brut
            groupes = [attaquants.champ(g, "group", "name") for g in brut if isinstance(g, dict)]
            print("groupes connus :", len(groupes))
        except Exception as e:
            print("liste des groupes illisible :", type(e).__name__)
    noms_groupes = attaquants.motifs([g for g in groupes if g])

    base = lire(DATA / "failles.json", {})
    cites = lambda: {c["cve"] for i in incidents for c in i.get("cves", [])}
    essai("Failles (CISA, CVE, EPSS)", "https://www.cisa.gov/known-exploited-vulnerabilities-catalog", lambda: failles.maj_failles(base, cites(), maintenant, charger))
    try:
        lus = failles.lire_articles(incidents, base, maintenant, charger, autorise, delai_robots, rep.nommes,
                                    lambda i, a, texte: attaquants.ajouter(i, attaquants.chercher(texte, noms_groupes, i["date"][:4]), a["source"], a["url"]))
        print("articles lus :", lus["lus"])
    except Exception as e:      # un complément, qui ne doit pas bloquer la mise à jour
        print("lecture des articles interrompue :", type(e).__name__, e)
    if any("score" not in f for f in base.get("failles", []) if f["cve"] in cites()) or cites() - {f["cve"] for f in base.get("failles", [])}:
        try:
            failles.maj_failles(base, cites(), maintenant, charger, 20)
        except Exception as e:
            print("score des failles citées :", type(e).__name__)
    # Une source à l'essai qui ne répond pas est notée à part, sans encombrer la page.
    a_essai = {s["nom"] for s in config["sources"] if s.get("essai")}
    etat["essais_rates"] = [l for l in etat["sources"] if l["nom"] in a_essai and not l["ok"]]
    etat["sources"] = [l for l in etat["sources"] if l not in etat["essais_rates"]]

    limite = (maintenant - dt.timedelta(days=GARDE_JOURS)).date().isoformat()
    incidents = [i for i in corriger(incidents, corrections, rep) if i["date"] >= limite]
    dates_passees(incidents, aujourdhui)
    fusionner(incidents, corrections)
    repertoire = lire(DATA / "annuaire.json", {})
    try:
        print("noms cherchés dans l'annuaire :", annuaire.completer(repertoire, incidents, rep, maintenant, charger, cle_organisme))
    except Exception as e:      # un complément, qui ne doit pas bloquer la mise à jour
        print("annuaire des entreprises :", type(e).__name__, e)
    for i in incidents:
        enrichir(i, rep)
        statut_des_titres(i)
        annuaire.poser(i, repertoire, rep, cle_organisme)
        failles.methodes_des_titres(i)
        attaquants.des_titres(i, noms_groupes)
        attaquants.unifier(i)
        for m in i.get("methodes", []):
            m["technique"] = attaquants.TECHNIQUES.get(m["nom"])
    incidents = corriger(incidents, corrections, rep)
    incidents.sort(key=lambda i: (i["date"], i["dernier"]), reverse=True)
    if incidents:
        chiffres.setdefault("fuites", {}).update(bilan_fuites(incidents, maintenant))
    maj_sanctions(chiffres, fil, incidents)
    chiffres["methodes"] = failles.bilan(incidents, maintenant)
    for m in chiffres["methodes"]["methodes"]:
        m["technique"] = attaquants.TECHNIQUES.get(m["nom"])
    un_an = (maintenant - dt.timedelta(days=365)).date().isoformat()
    chiffres["attaquants"] = attaquants.bilan(incidents, (maintenant - dt.timedelta(days=365)).date().isoformat(), chiffres.get("rancongiciels", {}).get("groupes_an", []))
    chiffres["attaquants_connus"] = {"avec": sum(bool(i.get("attaquants")) and i["date"] >= un_an for i in incidents), "incidents": sum(i["date"] >= un_an for i in incidents)}
    mois_passe = (maintenant - dt.timedelta(days=30)).date().isoformat()
    connues = {f["cve"]: f for f in base.get("failles", [])}
    chiffres["failles"] = {
        "total": sum(bool(f.get("ajout")) for f in connues.values()), "rancon": sum(bool(f.get("rancon")) for f in connues.values()),
        "sur_30_jours": sum((f.get("ajout") or "") >= mois_passe for f in connues.values()),
        "recentes": [f for f in base.get("failles", []) if f.get("ajout")][:12],
        "citees": {c["cve"]: connues[c["cve"]] for i in incidents for c in i.get("cves", []) if c["cve"] in connues},
        "liees": [{"nom": i.get("organisme") or i.get("lieu"), "id": i["id"], "date": i["date"], "cves": i["cves"], "pirate": next((m["pirate"] for m in i.get("methodes", []) if m["nom"] == "Faille logicielle"), False)}
                  for i in incidents if i.get("cves")]}
    ecrire(DATA / "failles.json", base)
    debut = (maintenant - dt.timedelta(days=ACCUEIL_JOURS)).date().isoformat()
    ecrire(DATA / "annuaire.json", repertoire)
    contacts = lire(DATA / "dpo.json", {"noms": {}})
    try:
        print("contacts DPO :", dpo.maj(contacts, incidents, repertoire, corrections, maintenant, charger, cle_organisme, plat))
    except Exception as e:      # un complément, qui ne doit pas bloquer la mise à jour
        print("liste des DPO :", type(e).__name__, e)
    ecrire(DATA / "dpo.json", contacts)
    ecrire(DATA / "registre.json", {"maj": etat["maj"], "incidents": incidents})
    ecrire(DATA / "incidents.json", {"incidents": [i for i in incidents if i["date"] >= debut]})
    recents = (maintenant - dt.timedelta(days=30)).isoformat()
    uniques = {plat(a["titre"]): a for a in fil.values()}      # un même article repris par plusieurs journaux d'un groupe
    fil = sorted((a for a in uniques.values() if a["date"] >= recents and a["url"] not in connus), key=lambda a: a["date"], reverse=True)
    anglais = [a for a in fil if a.get("langue") == "en"][:90]      # le fil reste d'abord français
    ecrire(DATA / "actualites.json", {"articles": [a for a in fil if a.get("langue") != "en" or a in anglais][:290]})
    tableur(incidents, DATA / "incidents.csv")
    # Depuis quand chaque source est en panne : sert à l'alerte (.github/workflows).
    depuis = chiffres.get("pannes", {})
    chiffres["pannes"] = {l["nom"]: depuis.get(l["nom"], etat["maj"]) for l in etat["sources"] if not l["ok"]}
    ecrire(DATA / "chiffres.json", chiffres)
    ecrire(DATA / "etat.json", etat)
    proprio, _, nom = DEPOT.partition("/")
    pages.ecrire(DATA.parent, incidents, chiffres, f"https://{proprio.lower()}.github.io/{nom}/" if nom else "https://example.org/", DEPOT, maintenant, sorted({d["nom"] for d in rep.deps.values()}))
    pannes = sum(not s["ok"] for s in etat["sources"])
    print(f"{len(incidents)} incidents, {pannes} source(s) en panne")
    if pannes == len(etat["sources"]):
        sys.exit("Aucune source ne répond : rien n'est publié, l'ancien site reste en ligne.")


if __name__ == "__main__":
    if os.environ.get("SITE_EN_LIGNE"):
        reprendre(os.environ["SITE_EN_LIGNE"])
    principal()
