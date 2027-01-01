"""Pages écrites à l'avance : une par incident, par prestataire et par mois, plus les flux RSS ciblés.

Elles sont fabriquées à chaque passage dans site/, publiées, mais pas gardées dans le dépôt.
Tout texte venu des sources passe par h() : il ne peut jamais devenir du code.
"""
import ast
import datetime as dt
import email.utils
import html
import json
import re
import shutil
import unicodedata
import urllib.parse
from collections import Counter
from pathlib import Path

import attaquants

MOIS_FR = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
MOIS_EN = "January February March April May June July August September October November December".split()
SECTEURS = ["Santé", "Éducation", "Collectivité", "État", "Immobilier", "Banque et assurance", "Sport et associations", "Transport", "Médias", "Commerce", "Numérique", "Industrie et services"]
DEBUT_BILANS = "2024-01"


def h(v):
    return html.escape(str(v if v is not None else ""), quote=True)


def cle(texte):
    texte = unicodedata.normalize("NFKD", (texte or "").lower().replace("œ", "oe"))
    return re.sub(r"[^a-z0-9]+", "-", "".join(c for c in texte if not unicodedata.combining(c))).strip("-")[:70] or "x"


def lien(texte, url):
    return f'<a href="{h(url)}" rel="noopener">{h(texte)}</a>' if re.match(r"https?://", url or "") else h(texte)


class Langue:
    """Une langue de page : ses mots, ses dates, ses chemins. Les traductions viennent de site/langue.js, comme pour le reste du site."""

    def __init__(self, en, mots, attack):
        self.en, self.mots, self.attack = en, mots, attack

    def t(self, fr, en):
        return en if self.en else fr

    def mot(self, v):
        return self.mots.get(v, v) if self.en else v

    def n(self, v):
        return f"{v:,}".replace(",", "," if self.en else "\u202f")

    def jour(self, iso):
        a, m, j = map(int, iso[:10].split("-"))
        return f"{j} {MOIS_EN[m - 1]} {a}" if self.en else f"{'1er' if j == 1 else j} {MOIS_FR[m - 1]} {a}"

    def mois(self, ym):
        a, m = map(int, ym.split("-"))
        return f"{(MOIS_EN if self.en else MOIS_FR)[m - 1]} {a}"

    def grand(self, v):
        """13 300 000 : « 13,3 millions ». Exact en dessous du million."""
        if v < 1_000_000:
            return self.n(v)
        x, mot = (v / 1e9, "billion" if self.en else "milliard") if v >= 1e9 else (v / 1e6, "million")
        texte = f"{x:.1f}".rstrip("0").rstrip(".")
        return f"{texte} {mot}" if self.en else f"{texte.replace('.', ',')} {mot}{'s' if x >= 2 else ''}"

    def lignes(self, v):
        return self.grand(v) + (" records" if self.en else (" de" if v >= 1_000_000 else "") + " lignes de données")

    def poids(self, go):
        x, unite = (go / 1000, "T") if go >= 1000 else (go, "G")
        return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", "." if self.en else ",") + " " + unite + ("B" if self.en else "o")

    def euros(self, v):
        if v >= 1_000_000:
            x = f"{v / 1e6:.1f}".rstrip("0").rstrip(".")
            return f"€{x} million" if self.en else f"{x.replace('.', ',')} million{'s' if v >= 2e6 else ''} d'euros"
        return f"€{v:,}" if self.en else f"{self.n(v)} euros"


def lire_langue(site):
    """MOTS et ATTACK, lus dans langue.js pour ne pas traduire deux fois."""
    code = (Path(site) / "langue.js").read_text(encoding="utf-8")
    texte = r"""('(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")"""
    bloc = code[code.index("const MOTS = {"):code.index("const mot =")]
    mots = {ast.literal_eval(a): ast.literal_eval(b) for a, b in re.findall(texte + r":\s*" + texte, bloc)}
    bloc = code[code.index("const ATTACK = {"):code.index("const attackUrl")]
    attack = {ast.literal_eval(a): (ast.literal_eval(b), ast.literal_eval(c)) for a, b, c in re.findall(texte + r":\s*\[" + texte + r",\s*" + texte, bloc)}
    return mots, attack


def page(L, chemin, titre, description, corps, adresse, barres=False):
    """Le cadre commun. chemin : adresse de la page à partir de la racine de sa langue, « incident/x.html »."""
    fond = chemin.count("/")
    ici, racine = "../" * fond, "../" * (fond + L.en)
    autre = racine + chemin if L.en else ici + "en/" + chemin
    # Le même menu que dans les pages de site/. Une page d'incident relève du registre, un bilan des bilans.
    nav = [("concerne.html", L.t("Suis-je concerné ?", "Am I affected?")), ("index.html#journal", "Incidents"), ("index.html#analyse", L.t("Analyse", "Analysis")),
           ("index.html#chiffres", L.t("Chiffres", "Figures")), ("index.html#actualites", L.t("Actualités", "News")), ("attaquants.html", L.t("Attaquants", "Attackers")), ("failles.html", L.t("Failles", "Vulnerabilities")),
           ("registre.html", L.t("Registre", "Register")), ("bilans.html", L.t("Bilans", "Reports")), ("a-propos.html", L.t("À propos", "About"))]
    rubrique = {"incident": "registre.html", "bilan": "bilans.html", "attaquant": "attaquants.html"}.get(chemin.split("/")[0])
    marque = lambda u: ' aria-current="page"' if u == chemin else ' aria-current="true"' if u == rubrique else ""
    langues = (f'<a href="{h(autre)}" hreflang="fr" lang="fr" title="Version française">FR</a><strong>EN</strong>' if L.en
               else f'<strong>FR</strong><a href="{h(autre)}" hreflang="en" lang="en" title="English version">EN</a>')
    complet = adresse + ("en/" if L.en else "") + chemin
    style = "style-src 'self'; style-src-attr 'unsafe-inline'" if barres else "style-src 'self'"
    return f"""<!doctype html>
<html lang="{L.t('fr', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{h(titre)}</title>
<meta name="description" content="{h(description)}">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; {style}; font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<link rel="canonical" href="{h(complet)}">
<link rel="alternate" hreflang="{L.t('en', 'fr')}" href="{h(adresse + ('' if L.en else 'en/') + chemin)}">
<meta property="og:type" content="article"><meta property="og:site_name" content="Veille cyber France"><meta property="og:title" content="{h(titre)}">
<meta property="og:description" content="{h(description)}"><meta property="og:url" content="{h(complet)}"><meta property="og:image" content="{h(adresse)}partage.png"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{racine}icone.svg" type="image/svg+xml">
<link rel="stylesheet" href="{racine}style.css">
</head>
<body>
<header class="bande nuit tete"><div class="large"><a class="nom" href="{ici}index.html">Veille cyber France</a><nav aria-label="Menu">{''.join(f'<a href="{ici}{u}"{marque(u)}>{h(n)}</a>' for u, n in nav)}</nav><div class="langues">{langues}</div></div></header>
<main class="bande"><div class="large">
{corps}
</div></main>
<script src="{racine}langue.js" data-base="{racine}"></script>
</body>
</html>
"""


def nom_de(i, L):
    return i.get("organisme") or i.get("lieu") or L.t("Organisme non précisé", "Unnamed organisation")


def statut(i, L):
    return f'<span class="statut {cle(i["statut"])}">{h(L.mot(i["statut"]))}</span>'


def methodes(i, L):
    r = []
    for m in i.get("methodes", []):
        x = h(L.mot(m["nom"])) + (L.t(" (selon le pirate)", " (attacker’s claim)") if m.get("pirate") else "")
        if m.get("technique"):
            titre = L.attack.get(m["technique"], ("", ""))[0 if L.en else 1]
            x += ", " + lien(m["technique"], "https://attack.mitre.org/techniques/" + m["technique"].replace(".", "/") + "/") + (f" ({h(titre)})" if titre else "")
        r.append(x)
    return "<br>".join(r)


def resume(i, L):
    """Une phrase pour les partages et les moteurs de recherche."""
    morceaux = [L.t(f"Incident {i['statut'].lower()} le {L.jour(i['date'])}", f"{L.mot(i['statut'])} on {L.jour(i['date'])}")]
    if i.get("personnes"):
        morceaux.append(L.n(i["personnes"]) + L.t(" personnes", " people"))
    if i.get("donnees"):
        morceaux.append(L.t("données : ", "data: ") + ", ".join(L.mot(d) for d in i["donnees"]))
    if i.get("via"):
        morceaux.append(L.t("via ", "through ") + L.mot(i["via"]))
    return ". ".join(m[:1].upper() + m[1:] for m in morceaux) + "."


def conseils(L, donnees, tous):
    vus = [c for c in tous if not c["pour"] or set(c["pour"]) & set(donnees)]
    return "<ul class=\"conseils\">" + "".join(f"<li>{h(c['en' if L.en else 'fr'])} {lien(c['nom_en' if L.en else 'nom_fr'], c['lien'])}</li>" for c in vus) + "</ul>"


def ecrire_a(i, L):
    """Le nom passe après le #, que le navigateur n'envoie jamais au serveur."""
    nom = i.get("organisme") or ""
    if not nom or nom.startswith(("Un ", "Une ")):
        return ""
    return f'<p><a class="bouton" href="../concerne.html#nom={h(urllib.parse.quote(nom))}">{L.t("Lui demander si vous êtes concerné", "Ask them whether you are affected")}</a></p>'


def page_incident(i, L, par_nom, prestataires, tous_conseils, adresse, depot):
    nom = nom_de(i, L)
    siege = i.get("siege")
    faits = [(L.t("Date de publication", "Publication date"), h(L.jour(i["date"]))), (L.t("Secteur", "Sector"), h(L.mot(i["secteur"])) if i["secteur"] != "Autre" else "")]
    if i.get("lieu"):
        faits.append((L.t("Lieu", "Location"), h(i["lieu"] + (f" ({i['dep']})" if i.get("dep") and i["dep"] != i["lieu"] else ""))))
    elif siege:
        faits.append((L.t("Siège", "Headquarters"), h(siege["lieu"]) + (L.t(", d'après l'annuaire des entreprises, rapproché par le nom", ", from the French company directory, matched by name") if siege.get("annuaire") else "")))
    faits.append((L.t("Personnes", "People affected"), L.n(i["personnes"]) if i.get("personnes") else ""))
    v = i.get("volume", {})
    faits.append((L.t("Volume annoncé", "Claimed volume"), h(", ".join(([L.lignes(v["lignes"])] if v.get("lignes") else []) + ([L.poids(v["go"])] if v.get("go") else [])))))
    faits.append((L.t("Données touchées", "Data involved"), h(", ".join(L.mot(d) for d in i.get("donnees", [])))))
    if i.get("via"):
        n = len(prestataires.get(cle(i["via"]), []))
        faits.append((L.t("Prestataire en cause", "Supplier involved"), f'<a href="../prestataire/{cle(i["via"])}.html">{h(L.mot(i["via"]))}</a>'
                      + (L.t(f", {n} victimes connues", f", {n} known victims") if n > 1 else "")))
    faits.append((L.t("Méthode", "Method"), methodes(i, L)))
    faits.append((L.t("Failles", "Vulnerabilities"), "<br>".join(lien(c["cve"], "https://www.cve.org/CVERecord?id=" + c["cve"]) + (L.t(" (rapprochée)", " (possible match)") if c["lien"] != "citée" else "") for c in i.get("cves", []))))
    faits.append((L.t("Attribué à", "Attributed to"), "<br>".join(lien_attaquant(a["nom"], "../") + L.t(", selon ", ", according to ") + lien(a["source"], a["url"]) for a in i.get("attaquants", []))))
    if i.get("sanction"):
        s = i["sanction"]
        faits.append((L.t("Sanction de la CNIL", "Fine by the data regulator"), lien(L.euros(s["montant"]), s["url"]) + L.t(" le ", " on ") + L.jour(s["date"])))
    lignes = "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in faits if b)
    articles = "".join(f'<li><time datetime="{h(a["date"])}">{h(L.jour(a["date"]))}</time><span lang="{h(a.get("langue", "fr"))}">{lien(a["titre"], a["url"])}</span><small>{h(a["source"])}</small></li>'
                       for a in sorted(i["articles"], key=lambda a: a["date"]))
    autres = [x for x in par_nom.get(cle(i.get("organisme")), []) if x["id"] != i["id"]] if i.get("organisme") else []
    suite = ""
    if autres:
        suite = f"<h2>{L.t('Autres incidents du même organisme', 'Other incidents at this organisation')}</h2><ul class=\"liees\">" + "".join(
            f'<li><a href="{h(x["id"])}.html">{h(L.jour(x["date"]))}</a>, {h(L.mot(x["statut"]).lower())}' + (f", {L.n(x['personnes'])} " + L.t("personnes", "people") if x.get("personnes") else "") + "</li>" for x in autres[:12]) + "</ul>"
    avis = {"Confirmé": L.t("L'organisme a reconnu l'incident ou prévenu les personnes concernées.", "The organisation acknowledged the incident or notified the people affected."),
            "Revendiqué": L.t("Un pirate l'affirme. Rien ne prouve que ce soit vrai.", "An attacker claims it. This is not proof."),
            "Signalé": L.t("Une source en parle, sans qu'on puisse trancher.", "A source reports it, without confirmation.")}[i["statut"]]
    erreur = f"https://github.com/{depot}/issues/new?title=" + urllib.parse.quote(f"Erreur : {nom}, {i['date']}") if depot else ""
    titre = nom + L.t(" : ", ": ") + (L.t("fuite de données", "data breach") if i.get("donnees") else L.t("incident cyber", "cyber incident")) + f", {L.mois(i['date'][:7])}"
    corps = f"""<div class="texte"><p class="fil-ariane"><a href="../registre.html">{L.t('Registre', 'Register')}</a></p>
<h1>{h(nom)}</h1>
<p class="avis">{statut(i, L)} {h(avis)}</p>
<dl class="faits">{lignes}</dl>
<h2>{L.t('Ce que disent les sources', 'What the sources say')}</h2>
<ol class="chrono">{articles}</ol>
<h2>{L.t("Si vous êtes client ou usager", "If you are a customer or user")}</h2>
{ecrire_a(i, L)}{conseils(L, i.get('donnees', []), tous_conseils)}
{suite}
<p class="note">{L.t("Ce site rapporte ce que publient ses sources, sans le vérifier.", "This site reports what its sources publish, without verifying it.")}{' ' + lien(L.t('Signaler une erreur', 'Report a mistake'), erreur) if erreur else ''}</p></div>"""
    return page(L, f"incident/{i['id']}.html", titre, resume(i, L), corps, adresse)


def lien_attaquant(nom, vers):
    return f'<a href="{vers}attaquant/{attaquants.cle_attaquant(nom)}.html">{h(nom)}</a>'


AVIS_ATTAQUANT = ("Ces noms et ces volumes viennent de revendications ou d'articles. Un pirate peut mentir, gonfler ses chiffres ou s'attribuer l'attaque d'un autre. Seuls des pseudonymes et des noms de groupes sont repris, jamais l'identité d'une personne.",
                  "These names and volumes come from claims or articles. Attackers may lie, inflate their figures or take credit for someone else's attack. Only pseudonyms and group names are used, never a person's identity.")


def page_attaquant(nom, liste, L, adresse, rang, techniques):
    """La fiche d'un attaquant : tout ce que le registre lui attribue depuis 2024."""
    r, k = attaquants.resume(liste), attaquants.cle_attaquant(nom)
    s = "s" if r["n"] > 1 else ""
    texte = L.t(f"{r['n']} incident{s} attribué{s} à cet attaquant dans le registre depuis 2024.", f"{r['n']} incident{s} attributed to this attacker in the register since 2024.")
    premier = min(i["date"] for i in liste)
    compter = lambda valeurs: ", ".join(f"{L.mot(v)} ({n})" for v, n in Counter(valeurs).most_common(5))
    faits = [(L.t("Personnes touchées", "People affected"), h(L.grand(r["personnes"]) + L.t(", selon les annonces", ", as reported")) if r.get("personnes") else L.t("Aucun nombre annoncé", "No figure reported")),
             (L.t("Volume annoncé", "Claimed volume"), h(", ".join(([L.lignes(r["lignes"])] if r.get("lignes") else []) + ([L.poids(r["go"])] if r.get("go") else [])))),
             (L.t("Victimes revendiquées en un an", "Victims claimed in a year"), (L.n(rang["revendiquees"]) + L.t(" en France, d'après ", " in France, according to ") + lien("Ransomware.live", "https://www.ransomware.live/group/" + k)) if rang.get("revendiquees") else ""),
             (L.t("Activité connue", "Known activity"), h(L.jour(premier) if premier == r["dernier"] else L.t(f"du {L.jour(premier)} au {L.jour(r['dernier'])}", f"{L.jour(premier)} to {L.jour(r['dernier'])}"))),
             (L.t("Secteurs visés", "Sectors targeted"), h(compter(i["secteur"] for i in liste if i["secteur"] != "Autre"))),
             (L.t("Méthodes citées", "Methods reported"), h(compter(m["nom"] for i in liste for m in i.get("methodes", [])))),
             (L.t("Données volées", "Data taken"), h(compter(d for i in liste for d in i.get("donnees", [])))),
             (L.t("Techniques habituelles du groupe", "Usual techniques of this group"), ", ".join(lien(x["nom"] or x["id"], "https://attack.mitre.org/techniques/" + x["id"].replace(".", "/") + "/") for x in techniques[:6]))]
    corps = f"""<div class="texte"><p class="fil-ariane"><a href="../attaquants.html">{L.t('Attaquants', 'Attackers')}</a></p>
<h1>{h(nom)}</h1><p class="intro">{h(texte)}</p>
<dl class="faits">{''.join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in faits if b)}</dl>
<h2>{L.t('Incidents attribués', 'Attributed incidents')}</h2>{liste_incidents(liste, L, '../incident/')}
<p class="note">{h(L.t(*AVIS_ATTAQUANT))}</p></div>"""
    return page(L, f"attaquant/{k}.html", nom + L.t(" : attaques en France", ": attacks in France"), texte, corps, adresse)


def page_attaquants(lignes, connus, L, adresse):
    nom = lambda x, vers="": lien_attaquant(x["nom"], vers) if x["fiche"] else lien(x["nom"], x["url"])

    def classement(l, valeur, texte):
        haut = max((valeur(x) for x in l), default=1)
        return '<div class="lignes">' + "".join(f'<div><div><span>{nom(x)}</span><strong>{h(texte(x))}</strong></div><i style="width:{valeur(x) / haut * 100:.1f}%"></i></div>' for x in l) + "</div>"
    gros = attaquants.plus_gros(lignes)
    avec = [x for x in gros if x.get("personnes")][:10]
    sans = [x for x in gros if not x.get("personnes")][:8]
    vol = lambda x: ", ".join(([L.lignes(x["lignes"])] if x.get("lignes") else []) + ([L.poids(x["go"])] if x.get("go") else []))
    cellules = lambda x: [f'<th scope="row">{nom(x)}</th>'] + [f'<td data-t="{h(t)}">{v}</td>' for t, v in (
        (L.t("Victimes", "Victims"), L.n(x["n"])), (L.t("Dans le registre", "In the register"), L.n(x["registre"]) if x["registre"] else ""), (L.t("Personnes", "People"), h(L.grand(x["personnes"])) if x.get("personnes") else ""),
        (L.t("Volume", "Volume"), h(vol(x))), (L.t("Dernier incident", "Latest incident"), h(L.jour(x["dernier"])) if x.get("dernier") else ""))]
    titres = [L.t("Attaquant", "Attacker"), L.t("Victimes", "Victims"), L.t("Dans le registre", "In the register"), L.t("Personnes", "People"), L.t("Volume annoncé", "Claimed volume"), L.t("Dernier incident", "Latest incident")]
    corps = f"""<h1>{L.t('Les attaquants les plus actifs', 'The most active attackers')}</h1>
<p class="intro">{L.t(f"En France, sur douze mois. Un attaquant est nommé pour {L.n(connus.get('avec', 0))} des {L.n(connus.get('incidents', 0))} incidents du registre : ce classement montre ceux qui se font connaître, pas tous ceux qui attaquent.",
                      f"In France, over twelve months. An attacker is named for {L.n(connus.get('avec', 0))} of the {L.n(connus.get('incidents', 0))} incidents in the register, so this ranking shows those who make themselves known, not everyone who attacks.")}</p>
<div class="colonnes ecart">
<div><h2>{L.t('Le plus de victimes', 'Most victims')}</h2>{classement(lignes[:10], lambda x: x["n"], lambda x: L.n(x["n"]))}
<p class="note">{L.t("Victimes françaises revendiquées sur", "French victims claimed on")} {lien("Ransomware.live", "https://www.ransomware.live")}{L.t(", ou incidents du registre si leur nombre est plus grand. Une revendication n'est pas une preuve.", ", or incidents in the register when that number is higher. A claim is not proof.")}</p></div>
<div><h2>{L.t('Le plus de personnes touchées', 'Most people affected')}</h2>{classement(avec, lambda x: x["personnes"], lambda x: L.grand(x["personnes"])) if avec else ''}
<p class="note">{L.t("Somme des nombres de personnes annoncés, souvent par le pirate lui-même.", "Sum of the numbers of people reported, often by the attackers themselves.")}</p>
{f"<h3>{L.t('Sans nombre de personnes, mais avec un volume annoncé', 'No number of people, but a claimed volume')}</h3><ul class='liees'>" + ''.join(f'<li><strong>{nom(x)}</strong>, {h(vol(x))}</li>' for x in sans) + '</ul>' if sans else ''}</div></div>
<h2 class="apres">{L.t('Tous les attaquants connus', 'All known attackers')}</h2>
<div class="defile"><table class="reg att"><thead><tr>{''.join(f'<th scope="col">{h(t)}</th>' for t in titres)}</tr></thead><tbody>{''.join('<tr>' + ''.join(cellules(x)) + '</tr>' for x in lignes)}</tbody></table></div>
<p class="note">{h(L.t(*AVIS_ATTAQUANT))} {L.t("Une case vide veut dire que le chiffre n'est pas connu, pas qu'il est nul. Une ligne de données n'est pas une personne : une même personne peut en occuper plusieurs.", "An empty cell means the figure is unknown, not zero. A record is not a person: one person may account for several records.")}</p>"""
    return page(L, "attaquants.html", L.t("Les attaquants les plus actifs en France", "The most active attackers in France"), L.t("Pirates et groupes qui touchent le plus de victimes et de personnes en France, sur douze mois.", "Attackers and groups with the most victims and people affected in France, over twelve months."), corps, adresse, barres=True)


def liste_incidents(liste, L, vers):
    return '<ul class="liees">' + "".join(
        f'<li><a href="{vers}{h(i["id"])}.html"><strong>{h(nom_de(i, L))}</strong></a>, {h(L.jour(i["date"]))} {statut(i, L)}' + (f'<small class="donnees">{h(", ".join(L.mot(d) for d in i["donnees"]))}</small>' if i.get("donnees") else "") + "</li>" for i in liste) + "</ul>"


def page_prestataire(nom, victimes, propres, L, adresse):
    s, titre = len(victimes) > 1, L.mot(nom) + L.t(" : clients touchés", ": affected customers")
    texte = L.t(f"{len(victimes)} organisme{'s' if s else ''} victime{'s' if s else ''} d'un incident chez ce prestataire, selon les sources.",
                f"{len(victimes)} organisation{'s' if s else ''} affected by an incident at this supplier, according to our sources.")
    types = Counter(d for i in victimes for d in i.get("donnees", []))
    corps = f"""<div class="texte"><p class="fil-ariane"><a href="../prestataires.html">{L.t('Prestataires', 'Suppliers')}</a></p>
<h1>{h(L.mot(nom))}</h1><p class="intro">{h(texte)}</p>
{f"<p><strong>{L.t('Données citées', 'Data involved')}</strong> : {h(', '.join(L.mot(d) for d, _ in types.most_common()))}</p>" if types else ''}
{f"<h2>{L.t('Incident chez le prestataire lui-même', 'Incident at the supplier itself')}</h2>" + liste_incidents(propres, L, '../incident/') if propres else ''}
<h2>{L.t('Organismes touchés', 'Organisations affected')}</h2>{liste_incidents(victimes, L, '../incident/')}
<p class="note">{L.t("Un prestataire peut avoir connu plusieurs incidents : regardez les dates. La liste est incomplète, car beaucoup d'organismes ne nomment pas leur prestataire.", "A supplier may have had several incidents: check the dates. The list is incomplete, as many organisations do not name their supplier.")}
<a href="{'../' * (1 + L.en)}flux/prestataire-{cle(nom)}.xml">{L.t('Suivre ce prestataire par RSS', 'Follow this supplier by RSS')}</a></p></div>"""
    return page(L, f"prestataire/{cle(nom)}.html", titre, texte, corps, adresse)


def barres(valeurs, L, unite=""):
    """Un petit classement en barres, avec les styles de l'accueil."""
    haut = max((n for _, n in valeurs), default=1)
    return '<div class="lignes">' + "".join(f'<div><div><span>{h(L.mot(nom))}</span><strong>{L.n(n)}{unite}</strong></div><i style="width:{n / haut * 100:.1f}%"></i></div>' for nom, n in valeurs) + "</div>"


def mois_avant(ym, n=1):
    a, m = map(int, ym.split("-"))
    k = a * 12 + m - 1 - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def suivis(liste):
    """Les incidents venus de Bonjour la fuite : la seule base stable dans le temps, donc la seule qui permette de comparer."""
    return sum(bool(i.get("ref") or i.get("refs")) for i in liste)


def page_bilan(ym, par_mois, sanctions, L, adresse, maintenant):
    liste = par_mois[ym]
    encours = ym == maintenant.date().isoformat()[:7]
    etats = Counter(i["statut"] for i in liste)
    avant, an = suivis(par_mois.get(mois_avant(ym), [])), suivis(par_mois.get(mois_avant(ym, 12), []))
    ici = suivis(liste)
    phrase = L.t(f"{L.n(len(liste))} incident{'s' if len(liste) > 1 else ''}, dont {etats['Confirmé']} confirmé{'s' if etats['Confirmé'] > 1 else ''} et {etats['Revendiqué']} revendiqué{'s' if etats['Revendiqué'] > 1 else ''}.",
                 f"{L.n(len(liste))} incident{'s' if len(liste) != 1 else ''}, {etats['Confirmé']} confirmed and {etats['Revendiqué']} claimed.")
    compare = []
    if avant and not encours:
        compare.append(L.t(f"{avant} le mois d'avant", f"{avant} the month before"))
    if an and not encours:
        compare.append(L.t(f"{an} un an plus tôt", f"{an} a year earlier"))
    evolution = L.t(f"Pour comparer, le recensement Bonjour la fuite en compte {ici}, contre ", f"For comparison, the Bonjour la fuite census lists {ici}, against ") + L.t(" et ", " and ").join(compare) + "." if compare else ""
    grosses = sorted((i for i in liste if i.get("personnes")), key=lambda i: -i["personnes"])[:10]
    presta = Counter(i["via"] for i in liste if i.get("via"))
    types = Counter(d for i in liste for d in i.get("donnees", []))
    avec = sum(bool(i.get("donnees")) for i in liste)
    blocs = []
    if grosses:
        blocs.append(f"<div><h2>{L.t('Plus grosses fuites annoncées', 'Largest reported breaches')}</h2><ol class=\"fuites\">" + "".join(
            f'<li><b>{L.n(i["personnes"])}</b><a href="../incident/{h(i["id"])}.html">{h(nom_de(i, L))}</a>, {h(L.mot(i["statut"]).lower())}</li>' for i in grosses) + "</ol></div>")
    secteurs = Counter(i["secteur"] for i in liste if i["secteur"] != "Autre").most_common(8)
    for titre, valeurs, unite in ((L.t("Secteurs touchés", "Sectors affected"), secteurs, ""),
                                  (L.t("Données touchées", "Data involved"), [(d, round(n / avec * 100)) for d, n in types.most_common(8)] if avec else [], L.t(" %", "%")),
                                  (L.t("Méthodes connues", "Known methods"), Counter(m["nom"] for i in liste for m in i.get("methodes", [])).most_common(6), "")):
        if valeurs:
            blocs.append(f"<div><h2>{titre}</h2>{barres(valeurs, L, unite)}</div>")
    if presta:
        blocs.append(f"<div><h2>{L.t('Prestataires en cause', 'Suppliers involved')}</h2><ul class=\"liees\">" + "".join(
            f'<li><a href="../prestataire/{cle(p)}.html">{h(L.mot(p))}</a>, {n} ' + L.t("victime" + ("s" if n > 1 else ""), "victim" + ("s" if n > 1 else "")) + "</li>" for p, n in presta.most_common(8)) + "</ul></div>")
    noms = Counter(a["nom"] for i in liste for a in i.get("attaquants", []))
    if noms:
        blocs.append(f"<div><h2>{L.t('Attaquants cités', 'Attackers named')}</h2><ul class=\"liees\">" + "".join(f"<li>{lien_attaquant(n, '../')}, {c} incident{'s' if c > 1 else ''}</li>" for n, c in noms.most_common(8)) + "</ul></div>")
    du_mois = [s for s in sanctions if s["date"][:7] == ym]
    if du_mois:
        blocs.append(f"<div><h2>{L.t('Sanctions de la CNIL', 'Fines by the data regulator')}</h2>{liste_sanctions(du_mois, L, '../incident/')}</div>")
    autres = [m for m in (mois_avant(ym), mois_avant(ym, -1)) if m in par_mois]
    corps = f"""<p class="fil-ariane"><a href="../bilans.html">{L.t('Bilans mensuels', 'Monthly reports')}</a></p>
<h1>{h(L.mois(ym).capitalize())}</h1>
<p class="intro">{h(phrase)} {h(evolution)}{' ' + L.t('Mois en cours : les chiffres vont encore changer.', 'Month in progress: figures will still change.') if encours else ''}</p>
<div class="colonnes ecart bilan">{''.join(blocs)}</div>
<h2 class="apres">{L.t('Tous les incidents du mois', 'All incidents this month')}</h2>{liste_incidents(liste, L, '../incident/')}
<p class="note">{L.t("Depuis décembre 2026, le site lit une cinquantaine de sources de plus : les totaux d'avant ne se comparent pas à ceux d'après.", "Since December 2026 this site has read about fifty more sources, so earlier totals cannot be compared with later ones.")}
{' · '.join(f'<a href="{m}.html">{h(L.mois(m))}</a>' for m in autres)}</p>"""
    return page(L, f"bilan/{ym}.html", L.t(f"Cyberattaques et fuites en France, {L.mois(ym)}", f"Cyberattacks and breaches in France, {L.mois(ym)}"), phrase, corps, adresse, barres=True)


def liste_sanctions(sanctions, L, vers):
    def nom(s):
        return f'<a href="{vers}{h(s["pages"][0])}.html">{h(s["organisme"])}</a>' if s.get("pages") else h(s["organisme"])
    return '<ul class="liees">' + "".join(f"<li><strong>{nom(s)}</strong>, {lien(L.euros(s['montant']), s['url'])}, {h(L.jour(s['date']))}</li>" for s in sanctions) + "</ul>"


def flux(chemin, titre, adresse_page, liste, adresse):
    x = lambda v: html.escape(str(v or ""), quote=False)
    lignes = []
    for i in liste[:50]:
        a = i["articles"][0]
        nom = i.get("organisme") or i.get("lieu") or ""
        suite = i.get("resume") or a["titre"]
        suite = suite if suite.startswith(nom) else f"{nom} : {suite}"
        lignes.append(f"<item><title>{x(suite)}</title><link>{x(adresse)}incident/{x(i['id'])}.html</link><guid isPermaLink=\"false\">{x(i['id'])}</guid>"
                      f"<pubDate>{email.utils.format_datetime(dt.datetime.fromisoformat(i['dernier']))}</pubDate><description>{x(i['statut'] + ', ' + a['source'])}</description></item>")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>' + x(titre) + f"</title><link>{x(adresse_page)}</link>"
                      f"<description>{x(titre)}</description><language>fr</language>" + "".join(lignes) + "</channel></rss>\n", encoding="utf-8")


def ecrire(site, incidents, chiffres, adresse, depot, maintenant, departements):
    site = Path(site)
    mots, attack = lire_langue(site)
    tous_conseils = json.loads((site / "conseils.json").read_text(encoding="utf-8"))["conseils"]
    langues = [Langue(False, mots, attack), Langue(True, mots, attack)]
    for base in (site, site / "en"):
        for d in ("incident", "prestataire", "bilan", "attaquant"):
            shutil.rmtree(base / d, ignore_errors=True)
            (base / d).mkdir(parents=True)
    shutil.rmtree(site / "flux", ignore_errors=True)
    par_nom, prestataires, par_mois, par_attaquant = {}, {}, {}, {}
    for i in incidents:
        if not re.fullmatch(r"[\w-]{1,90}", i["id"], re.A):      # l'identifiant devient un nom de fichier
            raise ValueError("identifiant d'incident inattendu : " + i["id"][:40])
        if i.get("organisme"):
            par_nom.setdefault(cle(i["organisme"]), []).append(i)
        if i.get("via"):
            prestataires.setdefault(cle(i["via"]), []).append(i)
        for a in i.get("attaquants", []):
            par_attaquant.setdefault(attaquants.cle_attaquant(a["nom"]), (a["nom"], []))[1].append(i)
        if i["date"][:7] >= DEBUT_BILANS:
            par_mois.setdefault(i["date"][:7], []).append(i)
    sanctions = chiffres.get("sanctions", [])
    for L in langues:
        base = site / "en" if L.en else site
        for i in incidents:
            (base / "incident" / f"{i['id']}.html").write_text(page_incident(i, L, par_nom, prestataires, tous_conseils, adresse, depot), encoding="utf-8")
            for ancien in i.get("anciens", []):      # un doublon réuni : son ancien lien mène au bon incident
                if re.fullmatch(r"[\w-]{1,90}", ancien, re.A) and not (base / "incident" / f"{ancien}.html").exists():
                    (base / "incident" / f"{ancien}.html").write_text(
                        f'<!doctype html><meta charset="utf-8"><title>Redirection</title><meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={h(i["id"])}.html"><a href="{h(i["id"])}.html">{h(nom_de(i, L))}</a>\n', encoding="utf-8")
        classes = sorted(prestataires.values(), key=lambda l: (-len(l), l[0]["via"].lower()))
        for l in classes:
            nom = l[0]["via"]
            (base / "prestataire" / f"{cle(nom)}.html").write_text(page_prestataire(nom, l, par_nom.get(cle(nom), []), L, adresse), encoding="utf-8")
        rangs = {x["cle"]: x for x in chiffres.get("attaquants", []) if x.get("cle")}
        habitudes = {attaquants.cle_attaquant(g["nom"]): g.get("techniques") or [] for g in chiffres.get("rancongiciels", {}).get("groupes_90j", [])}
        for k, (nom, l) in par_attaquant.items():
            (base / "attaquant" / f"{k}.html").write_text(page_attaquant(nom, l, L, adresse, rangs.get(k, {}), habitudes.get(k, [])), encoding="utf-8")
        (base / "attaquants.html").write_text(page_attaquants(list(rangs.values()), chiffres.get("attaquants_connus", {}), L, adresse), encoding="utf-8")
        for ym in par_mois:
            (base / "bilan" / f"{ym}.html").write_text(page_bilan(ym, par_mois, sanctions, L, adresse, maintenant), encoding="utf-8")

        corps = f"""<h1>{L.t('Les prestataires en cause', 'Suppliers involved')}</h1>
<p class="intro">{L.t("Quand un prestataire est piraté, tous ses clients peuvent l'être. Voici ceux que les sources nomment, avec leurs clients touchés depuis 2024.", "When a supplier is breached, all its customers may be too. These are the suppliers named by our sources, with the customers affected since 2024.")}</p>
<ul class="liees colonnes">{''.join(f'<li><a href="prestataire/{cle(l[0]["via"])}.html"><strong>{h(L.mot(l[0]["via"]))}</strong></a>, {len(l)} {L.t("victime" + ("s" if len(l) > 1 else ""), "victim" + ("s" if len(l) > 1 else ""))}<small class="donnees">{L.t("dernière le ", "latest on ")}{h(L.jour(max(i["date"] for i in l)))}</small></li>' for l in classes)}</ul>"""
        (base / "prestataires.html").write_text(page(L, "prestataires.html", L.t("Prestataires piratés en France", "Breached suppliers in France"), L.t("Les prestataires dont le piratage a touché plusieurs organismes français.", "Suppliers whose breach affected French organisations."), corps, adresse), encoding="utf-8")

        corps = f"""<h1>{L.t('Les bilans mensuels', 'Monthly reports')}</h1>
<p class="intro">{L.t("Un résumé par mois, écrit automatiquement : plus grosses fuites, secteurs, prestataires, attaquants et sanctions. Il se complète quand de nouvelles informations arrivent.", "One automatic summary per month: largest breaches, sectors, suppliers, attackers and fines. It is updated as new information comes in.")}</p>
<div class="colonnes ecart"><div><h2>{L.t('Mois par mois', 'Month by month')}</h2><ul class="liees">{''.join(f'<li><a href="bilan/{m}.html"><strong>{h(L.mois(m).capitalize())}</strong></a>, {L.n(len(par_mois[m]))} incident{"s" if len(par_mois[m]) > 1 else ""}</li>' for m in sorted(par_mois, reverse=True))}</ul></div>
<div><h2>{L.t('Amendes de la CNIL liées à la sécurité', 'Security-related fines by the data regulator')}</h2>{liste_sanctions(sanctions, L, 'incident/')}
<p class="note">{L.t("Seulement les décisions où la CNIL nomme l'organisme. La plupart de ses sanctions sont anonymes.", "Only decisions where the CNIL, the French data regulator, names the organisation. Most of its fines are anonymous.")} {lien(L.t('Toutes les sanctions sur cnil.fr', 'All fines on cnil.fr (in French)'), 'https://www.cnil.fr/fr/les-sanctions-prononcees-par-la-cnil')}</p></div></div>"""
        (base / "bilans.html").write_text(page(L, "bilans.html", L.t("Bilans mensuels des cyberattaques en France", "Monthly reports on cyberattacks in France"), L.t("Chiffres, plus grosses fuites et sanctions, mois par mois depuis 2024.", "Figures, largest breaches and fines, month by month since 2024."), corps, adresse), encoding="utf-8")

        vers = "../flux/" if L.en else "flux/"
        bloc = lambda titre, l: f'<h2>{titre}</h2><ul class="puces">' + "".join(f'<li><a href="{vers}{f}.xml">{h(n)}</a></li>' for f, n in l) + "</ul>"
        corps = f"""<h1>{L.t('Suivre seulement ce qui vous intéresse', 'Follow only what matters to you')}</h1>
<p class="intro">{L.t("Chaque lien est un flux RSS. Copiez son adresse dans un lecteur comme Feedly, Inoreader, Thunderbird ou Outlook : vous serez prévenu des nouveaux incidents, sans inscription ici.", "Each link is an RSS feed. Paste its address into a reader such as Feedly, Inoreader, Thunderbird or Outlook to hear about new incidents, with no sign-up here. Feed contents are in French.")}</p>
<p><a class="bouton" href="{'../' if L.en else ''}feed.xml">{L.t('Tous les incidents', 'All incidents')}</a></p>
{bloc(L.t('Par secteur', 'By sector'), [('secteur-' + cle(s), L.mot(s)) for s in SECTEURS])}
{bloc(L.t('Par département', 'By department'), [('departement-' + cle(d), d) for d in departements])}
<p class="note">{L.t("Un incident est rangé dans un département par la ville citée, sinon par le siège de l'organisme.", "An incident is assigned to a department by the town named, or else by the organisation's headquarters.")}</p>
{bloc(L.t('Par prestataire', 'By supplier'), [('prestataire-' + cle(l[0]['via']), L.mot(l[0]['via'])) for l in classes])}"""
        (base / "flux.html").write_text(page(L, "flux.html", L.t("Flux RSS par secteur, département et prestataire", "RSS feeds by sector, department and supplier"), L.t("Suivre les cyberattaques par secteur, département ou prestataire.", "Follow cyberattacks by sector, department or supplier."), corps, adresse), encoding="utf-8")

    flux(site / "feed.xml", "Veille cyber France", adresse, incidents, adresse)
    dep = lambda i: i.get("dep") or (i.get("siege") or {}).get("dep")
    for s in SECTEURS:
        flux(site / "flux" / f"secteur-{cle(s)}.xml", f"Veille cyber France, {s}", adresse + "flux.html", [i for i in incidents if i["secteur"] == s], adresse)
    for d in departements:
        flux(site / "flux" / f"departement-{cle(d)}.xml", f"Veille cyber France, {d}", adresse + "flux.html", [i for i in incidents if dep(i) == d], adresse)
    for k, l in prestataires.items():
        flux(site / "flux" / f"prestataire-{k}.xml", f"Veille cyber France, {l[0]['via']}", adresse + f"prestataire/{k}.html", l, adresse)
    return len(incidents)
