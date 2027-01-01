"""Failles logicielles (CVE) et méthodes d'attaque.

Trois sources officielles : le catalogue KEV de la CISA (failles dont l'exploitation est avérée), la base CVE (score de
gravité CVSS) et EPSS de FIRST (probabilité d'exploitation). Puis la lecture des articles liés aux incidents, pour savoir
comment l'attaquant est entré : on n'en garde que la méthode et les numéros CVE, jamais le texte.
"""
import datetime as dt
import html
import json
import re
import time
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urlparse

KEV = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
CVE_FICHE = "https://raw.githubusercontent.com/CVEProject/cvelistV5/main/cves/{an}/{lot}xxx/{cve}.json"
EPSS = "https://api.first.org/data/v1/epss?cve="
NUMERO = re.compile(r"\bCVE-(?:19|20)\d\d-\d{4,7}\b", re.I)
SCORES_PAR_PASSAGE = 250     # la base se remplit en quelques passages, les failles récentes d'abord
ARTICLES_PAR_PASSAGE = 40
PAR_SITE = 6                 # au plus par site et par passage
DUREE_LECTURE = 200          # secondes

GENRES = {
    "Injection de commandes": "77 78 88", "Exécution de code": "94 95 96 1336", "Injection SQL": "89", "Désérialisation": "502",
    "Lecture de fichiers interdits": "22 23 35 36 73 98", "Connexion contournée": "287 288 290 294 302 304 305 306 1390",
    "Droits mal vérifiés": "264 269 284 285 639 732 862 863 266 250 552", "Envoi de fichier piégé": "434", "Page piégée (XSS)": "79 80",
    "Requête détournée (SSRF)": "918", "Erreur de mémoire": "119 120 121 122 123 124 125 131 190 191 415 416 399 787 788 805 822 823 824 843 362 367",
    "Fuite d'information": "200 201 203 209 497 522 532", "Secret écrit dans le code": "259 321 798 1392", "Données mal contrôlées": "20 74 91 116 129 138 159 184 1284",
}
GENRE_CWE = {"CWE-" + n: nom for nom, liste in GENRES.items() for n in liste.split()}


def plat(texte):
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'").replace("œ", "oe"))
    return "".join(c for c in texte if not unicodedata.combining(c)).lower()


# ---------- Base des failles ----------

def score_de(fiche):
    """(score, version) : le score CVSS le plus récent de la fiche CVE, celui de l'éditeur d'abord."""
    boites = [fiche.get("containers", {}).get("cna", {})] + fiche.get("containers", {}).get("adp", [])
    for version in ("cvssV4_0", "cvssV3_1", "cvssV3_0", "cvssV2_0"):
        for b in boites:
            for m in b.get("metrics") or []:
                s = (m.get(version) or {}).get("baseScore")
                if isinstance(s, (int, float)) and 0 <= s <= 10:
                    return float(s), version[5:].replace("_", ".")
    return None, None


def adresse_cve(cve):
    _, an, n = cve.split("-")
    return CVE_FICHE.format(an=an, lot=n[:-3], cve=cve)


def maj_failles(base, cites, maintenant, charger, combien=SCORES_PAR_PASSAGE):
    """Met à jour la base. `cites` : numéros lus dans les articles, même absents du catalogue KEV."""
    jour = maintenant.date().isoformat()
    connues = {f["cve"]: f for f in base.get("failles", [])}
    avant = base.get("lecture_kev")
    if not avant or maintenant - dt.datetime.fromisoformat(avant) >= dt.timedelta(hours=6):
        kev = json.loads(charger(KEV, limite=20_000_000))["vulnerabilities"]
        if len(kev) < 500:
            raise ValueError("catalogue KEV incomplet")
        for v in kev:
            if NUMERO.fullmatch(v["cveID"]):
                genre = next((GENRE_CWE[c] for c in v.get("cwes") or [] if c in GENRE_CWE), None)
                connues.setdefault(v["cveID"], {"cve": v["cveID"]}).update(
                    editeur=v["vendorProject"].strip()[:60], produit=v["product"].strip()[:80], ajout=v["dateAdded"], genre=genre,
                    rancon=v.get("knownRansomwareCampaignUse") == "Known")
        base["lecture_kev"] = maintenant.isoformat(timespec="seconds")
    for cve in cites:
        connues.setdefault(cve, {"cve": cve})

    ordre = sorted(connues.values(), key=lambda f: (f["cve"] in cites, f.get("ajout") or "9999"), reverse=True)
    relire = (maintenant - dt.timedelta(days=5)).date().isoformat()
    # Une fiche sans score est relue au bout de cinq jours : il arrive souvent après la publication.
    a_lire = [f for f in ordre if "score" not in f or (f["score"] is None and f.get("lu", "") < relire and (f.get("ajout") or jour) > "2026")]
    echecs = 0
    for f in a_lire[:combien]:
        try:
            fiche = json.loads(charger(adresse_cve(f["cve"]), limite=3_000_000))
        except Exception:
            echecs += 1
            if echecs > 15:
                break
            f.update(score=None, lu=jour)
            continue
        f["score"], f["cvss"] = score_de(fiche)
        f["lu"] = jour
        cna = fiche.get("containers", {}).get("cna", {})
        f["publiee"] = (fiche.get("cveMetadata", {}).get("datePublished") or "")[:10]
        touche = next((a for a in cna.get("affected") or [] if a.get("product")), {})
        f.setdefault("editeur", str(touche.get("vendor") or "")[:60])
        f.setdefault("produit", str(touche.get("product") or "")[:80])

    if base.get("lecture_epss") != jour or any("epss" not in f for f in ordre[:100]):
        try:
            for n in range(0, len(ordre), 100):
                lot = {f["cve"]: f for f in ordre[n:n + 100]}
                for ligne in json.loads(charger(EPSS + ",".join(lot), limite=3_000_000))["data"]:
                    if ligne["cve"] in lot:
                        lot[ligne["cve"]]["epss"] = round(float(ligne["epss"]) * 100, 1)
                for f in lot.values():
                    f.setdefault("epss", None)
            base["lecture_epss"] = jour
        except Exception as e:      # EPSS est un complément : la base reste utile sans lui
            print("EPSS indisponible :", type(e).__name__)
    for f in connues.values():      # « PaperCut PaperCut NG » : l'éditeur n'est pas répété
        if plat(f.get("produit") or "").startswith(plat(f.get("editeur") or "-")):
            f["editeur"] = ""
    base["failles"] = sorted(connues.values(), key=lambda f: (f.get("ajout") or f.get("publiee") or "", f["cve"]), reverse=True)
    return {"lus": len(base["failles"])}


# ---------- Comment l'attaquant est entré ----------

# Conseils aux victimes, risques à venir, hypothèses : ces phrases parlent d'hameçonnage ou de faille sans dire que c'est la cause.
CONSEIL = re.compile(
    r"pourrai|risque|mefie|vigilan|attention\b|eviter|se proteger|recommand|conseil|\bsi vous|\bvos\b|\bvotre\b|\bvous\b|tentatives?\b|ciblees?\b|peuvent|\bpeut\b|souvent|generalement"
    r"|sensibilis|faciliter|permettrai|servir|exploitees? (?:dans|pour|a des fins|par des)|faux |fausses? |crainte|potentiel|eventuel|rappel|en general|certains pirates|les pirates utilisent")
NEGATION = re.compile(r"\baucune? (?:\w+ )?(?:faille|vulnerab|compte|identifiant|rancon)|n'(?:a|ont|est|etait|y a) (?:\w+ )?(?:pas|jamais|aucun)|ne (?:s'agit|semble|precise|dit|provient|resulte)|ni (?:une |de )?(?:faille|rancon)|sans (?:faille|exploiter)|ecarte|dement")
SELON_PIRATE = re.compile(r"(?:pirate|hacker|hackeur|0x\w+|vendeur)\b.{0,60}\b(?:affirm|revendiqu|expliqu|pretend)|(?:affirme|explique|pretend|assure)-t-il|\b(?:affirme|revendique|pretend|assure|declare|dit|explique)\b.{0,60}\b(?:avoir|etre)\b|selon (?:le|les|l') ?(?:pirate|hacker|attaquant|cybercriminel|auteur|vendeur|groupe)|dans sa revendication|(?:pirate|hacker|vendeur|auteur|groupe) (?:affirme|dit|pretend|explique|assure)")
VIA = r"(?:via|grace a|a l'aide d|au moyen d|en utilisant|en exploitant|a partir d|par le biais d|par l'intermediaire d|(?:a la )?suite (?:a|d)|apres|a cause d|en raison d|du(?:e)? a|resulte d|provient d|provoquee? par|caus\w+ par|victimes? d)"
FAILLE = r"(?:\bfailles?\b|vulnerabilit|injection sql|zero-day|\bidor\b|cve-\d{4})"
METHODES = [
    ("Faille logicielle", rf"exploit\w*.{{0,70}}{FAILLE}|{FAILLE}.{{0,60}}(?:exploite|a permis|ayant permis|utilisee|corrigee? apres|a l'origine)|{VIA}.{{0,30}}{FAILLE}"),
    ("Accès mal protégé", r"(?:\bapi\b|serveurs?|bases? de donnees|bucket|stockage|interface|sauvegarde|repertoire).{0,60}(?:non protege|non securise|sans (?:authentification|mot de passe|protection)|mal (?:configure|protege|securise)|laissee?s? (?:ouvert|accessible|sans)|librement accessible|en libre acces)|(?:mauvaise|erreur de|defaut de) configuration"),
    ("Identifiants volés", rf"{VIA}.{{0,35}}(?:identifiants|comptes?\b(?! a rebours)|mots? de passe|cles? d'acces|jetons?|session).{{0,35}}(?:vole|derobe|compromis|pirate|usurpe|detourne|administrateur|legitime|d'un (?:agent|salarie|employe|collaborateur|prestataire|utilisateur))"
        r"|(?:compromission|usurpation|piratage|detournement|vol|prise de controle) (?:d'un|d'une|du|de l'|de plusieurs|des) ?(?:\w+ )?(?:comptes?|identifiants|acces)\b.{0,40}(?:administrateur|agent|salarie|employe|collaborateur|utilisateur|partenaire|prestataire|interne|a l'origine|a permis|ayant permis)"
        r"|infostealer|credential stuffing|bourrage d'identifiants"),
    ("Hameçonnage", rf"{VIA}.{{0,35}}(?:hameconnage|phishing|ingenierie sociale|vishing)|(?:hameconnage|phishing|ingenierie sociale).{{0,40}}(?:a l'origine|a permis|ayant permis|reussie?)|(?:piege|trompe)e?s? par.{{0,30}}(?:mail|appel|phishing|hameconnage)"),
    ("Rançongiciel", r"(?:attaque|victime|touche|frappe|paralyse|cible)e?s?.{0,40}(?:rancongiciel|ransomware)|(?:rancongiciel|ransomware).{0,40}(?:a chiffre|a paralyse|a frappe|a touche|revendique)|demande de rancon|rancon (?:demandee|exigee|reclamee)|systemes? chiffres? par"),
    ("Site défiguré", r"\bdefac|defigur|page d'accueil .{0,30}(?:modifiee|remplacee|detournee)"),
    ("Saturation (DDoS)", r"(?:attaque|victime|cible).{0,30}(?:\bddos\b|deni de service)"),
    ("Aspiration de données", r"(?:\bscrap\w+|aspir(?:e|ees?|ation)).{0,50}(?:donnees|profils|comptes|fiches|\bapi\b)"),
]
METHODES = [(nom, re.compile(motif)) for nom, motif in METHODES]
ORDRE = [nom for nom, _ in METHODES] + ["Prestataire piraté"]
COURANTS = set("business analytics server manager management platform security software system systems network networks center enterprise cloud service services windows microsoft google apple android linux chrome "
               "multiple products product application applications client gateway mobile access control office data database framework plugin desktop browser engine router routers central console remote portal suite web email mail core kernel "
               "internet explorer adobe apache oracle cisco python france paris direct express project open source safe exchange unified communications support virtual machine player flash reader acrobat connect secure advanced endpoint protection".split())


class Texte(HTMLParser):
    """Les paragraphes de l'article, sans menus, encadrés, scripts, ni listes d'autres articles."""
    MUET = {"script", "style", "nav", "footer", "aside", "header", "form", "noscript", "svg", "button", "li"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.muet, self.dedans, self.titre, self.en_titre, self.reserve = 0, False, "", False, False
        self.articles, self.niveau, self.hors = [], 0, []      # un groupe de paragraphes par <article>, et ceux hors de tout <article>

    def handle_starttag(self, tag, attrs):
        if tag in self.MUET:
            self.muet += 1
        elif tag == "article":
            self.niveau += 1
            if self.niveau == 1:
                self.articles.append([])
        elif tag == "p":
            self.dedans = True
            (self.articles[-1] if self.niveau else self.hors).append("")
        elif tag == "title":
            self.en_titre = True
        elif tag == "meta":
            a = dict(attrs)
            if (a.get("name") or "").lower() == "tdm-reservation" and a.get("content") == "1":
                self.reserve = True

    def handle_endtag(self, tag):
        if tag in self.MUET:
            self.muet = max(0, self.muet - 1)
        elif tag == "article":
            self.niveau = max(0, self.niveau - 1)
        elif tag == "p":
            self.dedans = False
        elif tag == "title":
            self.en_titre = False

    def handle_data(self, data):
        if self.en_titre:
            self.titre += data
        elif self.dedans and not self.muet:
            groupe = self.articles[-1] if self.niveau else self.hors
            if groupe:
                groupe[-1] += data

    @property
    def morceaux(self):
        """Le plus long <article> de la page ; les autres sont souvent des vignettes vers d'autres sujets."""
        poids = lambda g: sum(map(len, g))
        principal = max(self.articles, key=poids, default=[])
        return principal if poids(principal) > 400 else self.hors + principal


MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
RAPPEL = re.compile(r"(?:attaques?|cyberattaques?|incidents?|piratages?|fuites?|victimes?|cas) (?:precedent|similaire|comparable|recents)|(?:d'autres|plusieurs autres|autres) (?:attaques|cyberattaques|entreprises|organisations|victimes|organismes|fuites)"
                    r"|ces derni(?:ers|eres) (?:mois|semaines)|serie (?:d'attaques|de (?:cyberattaques|piratages|fuites))|l'an dernier|l'annee derniere|a deja ete|deja ete (?:victime|pirate|vise)")


def sans_rappels(morceaux, jour):
    """Retire les paragraphes qui racontent d'autres attaques, et les phrases datées d'un autre mois."""
    mois = int(jour[5:7])
    permis = {MOIS[mois - 1], MOIS[mois - 2], MOIS[mois % 12]}
    gardes = []
    for m in morceaux:
        p = plat(m)
        if RAPPEL.search(p) or any(re.search(rf"\b(?:en|debut|fin|mi-|depuis|courant) ?{x}\b", p) for x in MOIS if x not in permis):
            continue
        gardes.append(m)
    return gardes


def phrases(texte):
    return [p for p in re.split(r"(?<=[.!?])\s+|\n+", re.sub(r"[ \t\u00a0\u202f]+", " ", texte)) if 15 < len(p) < 700]


def dans_le_passe(p, annee):
    """« avait déjà subi une attaque en mars 2023 » : un rappel, pas l'incident du jour. « Datant de 2022 » qualifie la faille."""
    if re.search(r"\bavait\b.{0,25}\bdeja\b|\bdeja (?:subi|ete|victime)|par le passe|precedente? (?:attaque|cyberattaque|piratage|fuite)", p):
        return True
    return bool(annee) and any(a != annee for a in re.findall(r"(?<!datant de )(?<!datees de )\ben (?:[a-z]+ )?(20[12]\d)\b", p))


def chercher_methodes(texte, annee=None):
    """{méthode: True si seul le pirate l'affirme} et les phrases qui parlent d'une faille exploitée."""
    trouve, failles = {}, []
    for phrase in phrases(texte):
        p = plat(phrase)
        if CONSEIL.search(p) or NEGATION.search(p) or dans_le_passe(p, annee):
            continue
        pirate = bool(SELON_PIRATE.search(p))
        for nom, motif in METHODES:
            if motif.search(p):
                trouve[nom] = trouve.get(nom, True) and pirate
                if nom == "Faille logicielle":
                    failles.append(phrase)
    return trouve, failles


def rapprocher(phrase, kev, jour):
    """Les failles connues du logiciel nommé dans la phrase. Un rapprochement, pas une preuve."""
    annees = set(re.findall(r"\b(20[12]\d)\b", phrase))
    mots = {m.lower() for m in re.findall(r"\b(?=\w*[A-Z])[A-Za-z0-9]{4,}\b", phrase)} - COURANTS
    limite = (dt.date.fromisoformat(jour) - dt.timedelta(days=365)).isoformat()
    bons = []
    for f in kev:
        noms = {m.lower() for m in re.findall(r"[A-Za-z0-9]{4,}", f.get("produit") or "")} - COURANTS
        if f.get("ajout") and noms & mots and (f["cve"][4:8] in annees if annees else f["ajout"] >= limite):
            bons.append(f["cve"])
    return sorted(bons) if len(bons) <= 4 else []


_reserve, _dernier = {}, {}


def reserve(url, charger):
    """Le site réserve-t-il ses droits de fouille de textes (protocole TDMRep) ?"""
    hote = "/".join(url.split("/")[:3])
    if hote not in _reserve:
        try:
            regles = json.loads(charger(hote + "/.well-known/tdmrep.json", limite=200_000))
            _reserve[hote] = any(r.get("tdm-reservation") == 1 for r in (regles if isinstance(regles, list) else [regles]))
        except Exception:
            _reserve[hote] = False
    return _reserve[hote]


def lisible(url):
    u = urlparse(url)
    return u.scheme == "https" and not re.search(r"(?:^|\.)(?:x|twitter|xcancel|linkedin|facebook|instagram|youtube|t|archive|mailchi)\.(?:com|me|be|ph|org|is)$|bonjourlafuite", u.netloc) \
        and not re.search(r"\.(?:pdf|png|jpe?g|webp|gif|zip|docx?)$", u.path, re.I)


def parle_de(organisme, page, url):
    """La page porte-t-elle bien sur cet organisme ? Un article qui en cite dix ne dit rien de chacun."""
    mots = [m for m in re.findall(r"[a-z0-9]{3,}", plat(organisme or "")) if m not in {"les", "des", "ville", "mairie", "groupe", "france", "departement", "commune", "service"}]
    cible = plat(page + " " + url.replace("-", " "))
    return bool(mots) and any(re.search(rf"\b{re.escape(m)}", cible) for m in mots)


def partager(titre, morceaux, organisme, nommes):
    """Range chaque phrase chez l'organisme dont elle parle : {None: l'incident lu, "ANTS": un autre}.

    Un article en traite souvent plusieurs. Une phrase sans nom suit le dernier organisme cité ; dans le doute, elle est écartée.
    """
    soi = set(nommes(organisme or "")) or {organisme}
    courant, parts = set(nommes(titre)), {}
    for phrase in phrases("\n".join(morceaux)):
        cites = set(nommes(phrase))
        if organisme and plat(organisme) in plat(phrase):
            cites |= soi
        courant = cites or courant
        if not courant or courant <= soi:
            parts.setdefault(None, []).append(phrase)
        elif len(courant) == 1:
            parts.setdefault(next(iter(courant)), []).append(phrase)
    return {qui: "\n".join(p) for qui, p in parts.items()}


VERSION_LECTURE = 5      # à augmenter pour relire tous les articles quand les règles changent


def lire_articles(incidents, base, maintenant, charger, autorise, delai, nommes=lambda t: [], qui_attaque=None, dormir=time.sleep, horloge=time.monotonic):
    """Lit les articles pas encore lus, les plus récents d'abord, et note la méthode et les CVE."""
    if base.get("version_lecture") != VERSION_LECTURE:
        for i in incidents:
            i.pop("methodes", None)
            i.pop("cves", None)
            i["attaquants"] = [a for a in i.get("attaquants", []) if a["source"] == "Ransomware.live"]
            if not i["attaquants"]:
                i.pop("attaquants")
            for a in i["articles"]:
                a.pop("lu", None)
        base["version_lecture"] = VERSION_LECTURE
    jour, debut, lus, par_site = maintenant.date().isoformat(), horloge(), 0, {}
    for i in sorted(incidents, key=lambda i: i["date"], reverse=True):
        for a in i["articles"]:
            if "lu" in a or a.get("langue") == "en" or not lisible(a["url"]):
                continue
            hote = urlparse(a["url"]).netloc
            if lus >= ARTICLES_PAR_PASSAGE or horloge() - debut > DUREE_LECTURE:
                return {"lus": lus}
            if par_site.get(hote, 0) >= PAR_SITE:
                continue
            par_site[hote] = par_site.get(hote, 0) + 1
            a["lu"] = 0
            if not autorise(a["url"], charger) or reserve(a["url"], charger):
                continue
            attente = _dernier.get(hote, -99) + max(2, delai(a["url"])) - horloge()
            if attente > 0:
                dormir(attente)
            try:
                corps = charger(a["url"], limite=4_000_000, entetes={"Accept": "text/html"}).decode("utf-8", "replace")
                page = Texte()
                page.feed(corps)
            except Exception:
                continue
            finally:
                _dernier[hote] = horloge()
            lus += 1
            if page.reserve or not parle_de(i.get("organisme") or i.get("lieu"), page.titre, a["url"]):
                continue
            a["lu"] = 1
            for qui, texte in partager(page.titre, sans_rappels(page.morceaux, i["date"]), i.get("organisme") or i.get("lieu"), nommes).items():
                cible = i
                if qui is None and qui_attaque:
                    qui_attaque(i, a, texte)
                if qui and not NUMERO.search(texte):      # une victime voisine n'est complétée que si l'article nomme la faille
                    continue
                if qui:
                    proches = [x for x in incidents if x.get("organisme") == qui and abs((dt.date.fromisoformat(x["date"]) - dt.date.fromisoformat(i["date"])).days) <= 15]
                    cible = proches[0] if proches else None
                if cible:
                    noter(cible, a, texte, base, jour)
    return {"lus": lus}


def noter(i, article, texte, base, jour):
    trouve, parle_faille = chercher_methodes(texte, i["date"][:4])
    for nom, pirate in trouve.items():
        deja = next((m for m in i.setdefault("methodes", []) if m["nom"] == nom), None)
        if deja:
            deja["pirate"] = deja["pirate"] and pirate
        else:
            i["methodes"].append({"nom": nom, "pirate": pirate, "source": article["source"], "url": article["url"]})
    for phrase in parle_faille:
        cites = {c.upper() for c in NUMERO.findall(phrase)}
        for cve, lien in [(c, "citée") for c in sorted(cites)] + ([] if cites else [(c, "rapprochée") for c in rapprocher(phrase, base.get("failles", []), jour)]):
            if not any(x["cve"] == cve for x in i.setdefault("cves", [])):
                i["cves"].append({"cve": cve, "lien": lien, "source": article["source"], "url": article["url"]})


def methodes_des_titres(i):
    """Ce que disent déjà les titres et le prestataire connu."""
    trouve, _ = chercher_methodes("\n".join([a["titre"] + "." for a in i["articles"]] + [i.get("resume") or ""]), i["date"][:4])
    a = i["articles"][0]
    if any(re.search(r"donnees touchees : .*ransomware", plat(x["titre"])) for x in i["articles"]):
        trouve["Rançongiciel"] = True      # la fiche reprend une revendication
    if i.get("via"):
        trouve.setdefault("Prestataire piraté", False)
    for nom, pirate in trouve.items():
        if not any(m["nom"] == nom for m in i.setdefault("methodes", [])):
            i["methodes"].append({"nom": nom, "pirate": pirate, "source": a["source"], "url": a["url"]})
    if i.get("methodes"):
        i["methodes"].sort(key=lambda m: ORDRE.index(m["nom"]) if m["nom"] in ORDRE else 99)
    else:
        i.pop("methodes", None)


def bilan(incidents, maintenant):
    an = (maintenant - dt.timedelta(days=365)).date().isoformat()
    recents = [i for i in incidents if i["date"] >= an]
    avec = [i for i in recents if i.get("methodes")]
    compte = {}
    for i in avec:
        for m in i["methodes"]:
            compte[m["nom"]] = compte.get(m["nom"], 0) + 1
    return {"incidents": len(recents), "avec": len(avec), "articles_lus": sum(a.get("lu") == 1 for i in incidents for a in i["articles"]),
            "methodes": [{"nom": n, "n": c} for n, c in sorted(compte.items(), key=lambda x: -x[1])]}
