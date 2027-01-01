import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collecte"))
import collecte as c

REP = c.Reperes(c.lire(c.ICI / "lieux.json", {}), c.lire(c.ICI / "organismes.json", {}))
FR, AUTRE = {"nom": "A", "france": True}, {"nom": "B"}
T0 = dt.datetime(2026, 12, 31, 12, tzinfo=c.UTC)


def voir(titre, source=FR):
    r = c.analyser({"titre": titre, "chapo": ""}, source, REP)
    return r and (r["organisme"], r["lieu"] and r["lieu"]["nom"], r["statut"])


class Tri(unittest.TestCase):
    def test_incidents(self):
        for titre, attendu in {
            "Ville de Yerres : fuite de données revendiquée, environ 36 000 personnes": ("Ville de Yerres", "Yerres", "Revendiqué"),
            "Cyberattaque de l’ANTS : 120 millions d’enregistrements revendiqués": ("France Titres (ANTS)", None, "Revendiqué"),
            "La Banque Populaire alerte ses clients après une cyberattaque": ("Banque populaire", None, "Confirmé"),
            "Cyberattaque à Bourges : le site de la mairie piraté, aucune fuite de données confirmée": ("Bourges", "Bourges", "Signalé"),
            "Jeunes sapeurs-pompiers de Suippes : fuite revendiquée, environ 466 personnes concernées": ("Jeunes sapeurs-pompiers de Suippes", "Suippes", "Revendiqué"),
            "Cartes d’identité, données personnelles : la mairie de La Ciotat victime d’une cyberattaque": ("Mairie de La Ciotat", "La Ciotat", "Signalé"),
        }.items():
            with self.subTest(titre):
                self.assertEqual(voir(titre), attendu)

    def test_source_de_noms(self):
        src = {"nom": "S", "titre_organisme": True}
        voir = lambda t, cat: c.analyser({"titre": t, "chapo": "Une fuite touche des clients français", "categorie": cat}, src, REP)
        self.assertEqual(voir("Fitness Park (Via Resamania)", "confirmed")["statut"], "Confirmé")
        self.assertEqual(voir("Ville de Bourges", "credible")["statut"], "Revendiqué")
        self.assertIsNone(voir("Ville de Bourges", "false"))
        self.assertEqual(voir("GEODIS - Groupe SNCF (via Basware)", "confirmed")["organisme"], "GEODIS - Groupe SNCF")
        self.assertEqual(voir("Hôtel 37 Lodge (Courbevoie, Paris La Défense)", "")["lieu"]["nom"], "Courbevoie")

    def test_premiere_phrase(self):
        self.assertEqual(c.premiere_phrase("Régie Janin : des données clients dérobées après le piratage de Neoteem La cyberattaque contre Neoteem", "Régie Janin"),
                         "des données clients dérobées après le piratage de Neoteem")
        self.assertEqual(c.premiere_phrase("Cyberattaque chez Canal+ : Le groupe confirme. Suite"), "Cyberattaque chez Canal+ : Le groupe confirme")

    def test_prestataire(self):
        for titre, organisme, attendu in (("Fitness Park (via Resamania)", "Fitness Park", "Resamania"),
                                          ("Alumni INSA Lyon (Via Eudonet / NetAnswer)", "Alumni INSA Lyon", "Eudonet"),
                                          ("Incident de sécurité chez iPaidThat : la Caisse d’Épargne alerte", "Caisse d'épargne", "iPaidThat"),
                                          ("Cyberattaque chez Monoprix : les données", "Monoprix", None),
                                          ("ENAC : piratage de son prestataire de recrutement", "ENAC", None)):
            with self.subTest(titre):
                self.assertEqual(c.prestataire(titre, organisme), attendu)

    def test_personnes(self):
        self.assertEqual(c.personnes("environ 36 000 personnes"), 36000)
        self.assertEqual(c.personnes("près de 4 millions d'usagers"), 4_000_000)
        self.assertIsNone(c.personnes("35 millions d'enregistrements"))

    def test_rubrique(self):
        self.assertEqual(c.rubrique({"titre": "Deux hackers interpellés à Lille"}, AUTRE), "Justice")
        self.assertEqual(c.rubrique({"titre": "Un adolescent arrêté après le piratage d'une banque"}, AUTRE), "Justice")
        self.assertEqual(c.rubrique({"titre": "Sanction de 5 millions d'euros contre un opérateur"}, {"nom": "CNIL", "actualites_seules": True}), "Justice")
        self.assertNotEqual(c.rubrique({"titre": "Cyberattaques : faut-il tout arrêter ?"}, AUTRE), "Justice")
        self.assertIsNone(c.rubrique({"titre": "Cinq applications pour le Nouvel An"}, AUTRE))

    def test_presse_generale(self):
        self.assertEqual(voir("IA : Le Français Mistral confirme avoir été victime d’une cyberattaque", AUTRE), ("Mistral AI", None, "Confirmé"))
        self.assertEqual(voir("Cyberattaque : Le site de la ville de Bourges piraté, le hacker interpelle Laurent Nuñez", AUTRE)[1], "Bourges")
        for titre in ("Cyberattaques : le gouvernement français prend une décision radicale pour protéger ses sites",
                      "Après Mistral et Google, Anthropic dans le viseur des pirates",
                      "Les bons réflexes à avoir en cas de fuite de données"):
            self.assertIsNone(voir(titre, AUTRE))

    def test_hors_sujet(self):
        for titre in ("Crypto.com, 2,9 millions d'adresses électroniques à vendre",
                      "Gemini : du code de Google dérobé lors d'une cyberattaque",
                      "GitHub Actions au ralenti ? GitHub corrigeait en urgence une faille de sécurité !",
                      "Cyberattaques en France : que disent vraiment les chiffres de 2026 ?",
                      "Guerre des forums pirates : DarkForums pris pour cible",
                      "Voiture électrique : quelle enseigne propose les meilleurs prix ?"):
            with self.subTest(titre):
                self.assertIsNone(voir(titre, AUTRE))

    def test_regroupement(self):
        incidents = []
        for titre in ("Le hacker 0xRuby pirate Bourges pour provoquer le ministre", "Cyberattaque à Bourges : le site de la mairie piraté",
                      "ANTS : une nouvelle cyberattaque confirmée", "Cyberattaque de France Titres : 120 millions de lignes revendiquées"):
            a = {"titre": titre, "chapo": "", "url": "https://x.fr/" + str(len(titre)), "date": T0}
            c.ajouter(incidents, a, FR, c.analyser(a, FR, REP))
        self.assertEqual([len(i["articles"]) for i in incidents], [2, 2])
        self.assertEqual(incidents[1]["statut"], "Confirmé")


class Donnees(unittest.TestCase):
    def test_flux(self):
        rss = b"""\n<?xml version="1.0"?><rss version="2.0"><channel><item><title>A &amp; B</title><link>https://a.fr/1</link>
        <pubDate>Thu, 31 Dec 2026 10:00:00 +0000</pubDate></item><item><title>X</title><link>javascript:alert(1)</link>
        <pubDate>Thu, 31 Dec 2026 10:00:00 +0000</pubDate></item></channel></rss>"""
        self.assertEqual([a["titre"] for a in c.lire_flux(rss)], ["A & B"])
        with self.assertRaises(ValueError):
            c.lire_flux(b'<!DOCTYPE r [<!ENTITY a "b">]><rss/>')

    def test_cnil(self):
        for d in ("2026-05", "15/05/2026", "05/2026", "2026-05-15", "mai 2026", "15/05/2026 10:22"):
            self.assertEqual(c.cnil_par_mois("Date de réception;Secteur\n" + f"{d};x\n" * 1200), {"2026-05": 1200})
        with self.assertRaises(ValueError):
            c.cnil_par_mois("Date;Secteur\n" + "n/a;x\n" * 1200)

    def test_cnil_lignes_entre_guillemets(self):
        texte = ("Extraction (nota : le 1er incident;;;\r\n" + '"Date de réception ;Secteur d\'activité de l\'organisme;Causes de l\'incident;""Données""";;;\r\n'
                 + '"2026-05;Santé;Vol;""Etat civil (ex : nom, sexe, âge, date de naissance, lieu)""";;;\r\n' * 1100 + '"2026-06;Finance;Perte;x";;;\r\n' * 300)
        d = {}
        self.assertEqual(c.cnil_par_mois(texte, d), {"2026-05": 1100, "2026-06": 300})
        self.assertEqual(d["secteurs"], [{"nom": "Santé", "n": 1100}, {"nom": "Finance", "n": 300}])
        self.assertEqual(d["causes"][0]["nom"], "Vol")

    def test_methodes(self):
        f = c.failles
        kev = [{"cve": "CVE-2022-43939", "produit": "Pentaho Business Analytics (BA) Server", "ajout": "2025-03-03"}, {"cve": "CVE-2026-1", "produit": "Exchange Server", "ajout": "2026-12-01"}]
        m, p = f.chercher_methodes("Le pirate affirme avoir exploité deux vulnérabilités datant de 2022 affectant Pentaho, une solution informatique.")
        self.assertEqual((m, f.rapprocher(p[0], kev, "2027-01-01")), ({"Faille logicielle": True}, ["CVE-2022-43939"]))
        for t in ("Ces données présentent un risque d'hameçonnage et de fraude.", "Méfiez-vous des messages qui exploitent une faille de votre téléphone.",
                  "Aucune faille n'a été exploitée selon l'entreprise.", "Des mots de passe ont été dérobés après l'attaque du 12 mars."):
            self.assertEqual(f.chercher_methodes(t)[0], {}, t)
        self.assertEqual(f.chercher_methodes("Le vol a eu lieu via le compte compromis d'un agent.")[0], {"Identifiants volés": False})

    def test_lecture_respectueuse(self):
        f = c.failles
        page = "<title>Ixina piratée</title><nav><p>Une faille exploitée ailleurs, sans rapport.</p></nav><p>L'attaquant a exploité la faille CVE-2026-12345 du site.</p>".encode()
        def charger(u, limite=0, entetes=None):
            if "tdmrep" in u:
                return b'[{"location":"/*","tdm-reservation":1}]' if "reserve" in u else (_ for _ in ()).throw(OSError())
            return page
        lot = [{"date": "2026-12-30", "organisme": "Ixina", "articles": [{"titre": "x", "source": s, "url": u}]} for s, u in (("A", "https://a.fr/1"), ("B", "https://reserve.fr/1"))]
        f.lire_articles(lot, {}, T0, charger, lambda u, ch: True, lambda u: 0, dormir=lambda s: None)
        self.assertEqual([x["cve"] for x in lot[0]["cves"]], ["CVE-2026-12345"])
        self.assertNotIn("methodes", lot[1])      # le site réserve ses droits : rien n'est lu

    def test_bonne_victime(self):
        f = c.failles
        page = ("<title>Parcoursup et ANTS piratés</title><p>0xRuby a mis en ligne des données de l'ANTS.</p>"
                "<p>Le pirate va jusqu'à expliquer la manière de faire : Pentaho exposé, via la faille CVE-2022-43939, puis serveur compromis.</p>"
                "<p>Parcoursup est aussi touché. Parcoursup avait déjà subi une attaque par déni de service en mars 2023.</p>").encode()
        def charger(u, limite=0, entetes=None):
            if "tdmrep" in u:
                raise OSError()
            return page
        lot = [{"date": "2026-12-31", "organisme": "Parcoursup", "articles": [{"titre": "x", "source": "Next", "url": "https://n.fr/parcoursup"}]},
               {"date": "2026-12-30", "organisme": "France Titres (ANTS)", "articles": []}]
        f.lire_articles(lot, {}, T0, charger, lambda u, ch: True, lambda u: 0, REP.nommes, dormir=lambda s: None)
        self.assertNotIn("cves", lot[0])
        self.assertNotIn("methodes", lot[0])
        self.assertEqual([(x["cve"], x["lien"]) for x in lot[1]["cves"]], [("CVE-2022-43939", "citée")])
        self.assertTrue(lot[1]["methodes"][0]["pirate"])

    def test_anglais(self):
        for titre, chapo, attendu in (("France confirms data breach at driving licence agency France Titres", "", ("France Titres (ANTS)", "Confirmé")),
                                      ("Hackers deface French National Assembly website", "", ("Assemblée nationale", "Signalé")),
                                      ("Louis Vuitton says customer data stolen", "The French luxury house", ("Louis Vuitton", "Confirmé")),
                                      ("Orange County hit by ransomware", "California officials said", None), ("Brazil's National Assembly hacked", "", None),
                                      ("Hacker arrested over French tax website breach", "", None)):
            r = c.analyser_en({"titre": titre, "chapo": chapo}, REP)
            self.assertEqual(r and (r["organisme"], r["statut"]), attendu, titre)
        self.assertEqual(c.rubrique_en({"titre": "Third VMware vCenter Flaw Flagged as Exploited"}), "Failles")
        self.assertIsNone(c.rubrique_en({"titre": "Dutch court bans sale of smart glasses"}))

    def test_attaquants(self):
        q = c.attaquants
        noms = q.motifs(["play", "lynx", "alduin"])
        for texte, attendu in (("Le pirate 0xRuby revendique l'attaque.", ["0xRuby"]), ("Le groupe de rançongiciel Play a publié les données.", ["play"]),
                               ("Le pirate, sous le pseudonyme « xKrypt99 », affirme avoir volé les données.", ["xKrypt99"]),
                               ("Le hacker Jean Dupont a été interpellé après l'attaque.", []), ("Un homme surnommé Martin a piraté le site.", []), ("Lynx RH victime d'un piratage.", [])):
            self.assertEqual(q.chercher(texte, noms), attendu, texte)

    def test_hors_sujet(self):
        """Ni l'encadré « articles récents », ni le rappel d'autres attaques ne comptent."""
        corps = "Galeries Lafayette alerte ses clients après une intrusion dans son système. " * 8
        page = (f"<title>Galeries Lafayette : fuite</title><article><p>{corps}</p><p>Les attaques précédentes ont aussi visé le commerce. En juillet, le groupe de rançongiciel Qilin a revendiqué le vol.</p></article>"
                "<section><ul><li><p>Kumulus Vape victime d'une cyberattaque après l'exploitation de deux failles PrestaShop.</p></li></ul></section>"
                "<section><p>Le hacker 0xRuby pirate Bourges pour provoquer le ministre.</p></section>").encode()
        lot = [{"date": "2026-12-31", "organisme": "Galeries Lafayette", "articles": [{"titre": "x", "source": "S", "url": "https://s.fr/galeries-lafayette"}]}]
        noms = c.attaquants.motifs([])
        def charger(u, limite=0, entetes=None):
            if "tdmrep" in u:
                raise OSError()
            return page
        c.failles.lire_articles(lot, {}, T0, charger, lambda u, ch: True, lambda u: 0, REP.nommes,
                                lambda i, a, texte: c.attaquants.ajouter(i, c.attaquants.chercher(texte, noms, "2026"), a["source"], a["url"]), dormir=lambda s: None)
        self.assertEqual(lot[0]["articles"][0]["lu"], 1)
        self.assertNotIn("attaquants", lot[0])
        self.assertFalse(lot[0].get("methodes"))

    def test_ransomware_live(self):
        q = c.attaquants
        lot = [{"date": "2026-12-20", "organisme": "Clinique Bizet", "articles": []}]
        victimes = [{"victim": "Clinique Bizet", "group": "qilin", "attackdate": "2026-12-28 10:00:00"}, {"victim": "Victime Inconnue", "group": "akira", "attackdate": "2026-12-28"}]
        self.assertEqual(q.relier(lot, victimes, c.cle_organisme, c.date_de), 1)
        self.assertEqual((len(lot), lot[0]["attaquants"][0]["nom"]), (1, "Qilin"))      # une victime absente du registre n'est jamais ajoutée
        fiche = {"group": "x", "ttps": [{"tactic_name": "Impact", "techniques": [{"technique_id": "T1486", "technique_name": "Data Encrypted for Impact"}]},
                                        {"tactic_name": "Initial Access", "techniques": [{"technique_id": "T1566", "technique_name": "Phishing"}]}]}
        self.assertEqual([t["id"] for t in q.techniques_du_groupe(fiche)], ["T1566", "T1486"])

    def test_hibp(self):
        lot = [{"date": "2026-12-20", "organisme": "Canal+", "articles": []}, {"date": "2026-12-20", "organisme": "Alltricks", "articles": []}]
        f = {"Name": "Alltricks", "Title": "Alltricks", "Domain": "alltricks.fr", "BreachDate": "2026-12-10", "AddedDate": "2026-12-22T00:00:00Z", "PwnCount": 1234567}
        self.assertEqual(c.completer_hibp(lot, [f, {**f, "IsFabricated": True}]), 1)
        self.assertEqual(c.personnes(lot[1]["articles"][0]["titre"]), 1234567)

    def test_score(self):
        fiche = {"containers": {"cna": {"metrics": [{"cvssV3_1": {"baseScore": 9}}]}, "adp": [{"metrics": [{"cvssV4_0": {"baseScore": 8.7}}]}]}}
        self.assertEqual(c.failles.score_de(fiche), (8.7, "4.0"))
        self.assertEqual(c.failles.score_de({}), (None, None))

    def test_bonjour_la_fuite(self):
        fiches = {
            "20241025-free": "---\nprocessor: Free\norganization_type: private_company\ndate: 2024-10-25\nvolume: 5,1 millions de personnes\ndata:\n- nom, prénom\n- IBAN\nlinks:\n- text: Source\n  href: https://a.fr/x\n- text: Source\n  href: \"/img/free.png\"\n",
            "20261201_saint_agreve": "---\nprocessor: Saint Agrève\norganization_type: private_company\ndate: 2026-12-01\ndata:\n- Ransomware\nlinks:\n- img/saint-agreve.png\n",
            "20261229_canal": "processor: Canal+\nsubcontractor: Isoskèle\ndate: 2026-12-29\ndata:\n- Nom\nlinks:\n- img/canal+.png\n",
            "x_doute": "processor: Truc\nstatus: untrusted\ndate: 2026-12-29\nlinks:\n- a\n",
            "x_orange": "processor: Alpine\ndate: 2026-12-14\nlinks:\n- img/a.png\n"}
        deja = [{"id": "c", "date": "2026-12-28", "dernier": "2026-12-28T10:00:00+00:00", "organisme": "Canal+", "secteur": "Médias", "statut": "Signalé",
                 "articles": [{"titre": "Canal+ piraté", "source": "A", "url": "https://a.fr", "date": "2026-12-28"}]}]
        self.assertEqual(c.integrer_fuites(deja, fiches, REP), (3, 0))
        self.assertEqual(c.integrer_fuites(deja, fiches, REP)[0], 0)      # rien en double au second passage
        par = {i["organisme"]: i for i in deja}
        self.assertEqual((par["Free"]["personnes"], par["Free"]["donnees"], par["Free"]["articles"][0]["url"]), (5_100_000, ["Nom et prénom", "IBAN ou carte bancaire"], "https://a.fr/x"))
        self.assertEqual(par["Saint Agrève"]["lieu"], "Saint-Agrève")
        self.assertEqual((par["Canal+"]["via"], par["Canal+"]["statut"], len(par["Canal+"]["articles"])), ("Isoskèle", "Confirmé", 2))
        self.assertEqual((par["Saint Agrève"]["statut"], par["Alpine"]["statut"]), ("Revendiqué", "Confirmé"))
        self.assertEqual(c.bilan_fuites(deja, T0)["mois"]["2024-10"], 1)

    def test_rancongiciels_sans_nom(self):
        r = c.totaux_rancongiciels([{"post_title": "SECRET SA", "website": "secret.fr", "group_name": "g", "discovered": "2026-12-29T07:26:20.491500+00:00"}], T0)
        self.assertNotIn("secret", json.dumps(r).lower())
        self.assertEqual((r["total_annee"], r["semaines"][-1]["n"]), (1, 1))


class Nouveautes(unittest.TestCase):
    def inc(self, nom, jour, **k):
        return {"id": c.plat(nom).replace(" ", "-") + "-" + jour, "date": jour, "dernier": jour + "T12:00:00+00:00", "organisme": nom, "secteur": "Autre", "statut": "Signalé",
                "articles": [{"titre": nom + " : fuite de données", "source": "S", "url": "https://a.fr/" + c.plat(nom).replace(" ", "") + jour + str(len(nom)), "date": jour}], **k}

    def test_doublons(self):
        l = [self.inc("Family Wall", "2026-12-09", ref="a"), self.inc("FamilyWall", "2026-12-09", ref="b", personnes=50), self.inc("FamilyWall", "2026-06-01")]
        self.assertEqual(c.fusionner(l, {}), 1)
        self.assertEqual(len(l), 2)
        self.assertEqual((l[0]["personnes"], l[0]["refs"], l[0]["anciens"]), (50, ["b"], ["familywall-2026-12-09"]))
        l = [self.inc("A un", "2026-12-09"), self.inc("B deux", "2026-12-10")]
        self.assertEqual(c.fusionner(l, {"fusionner": [["a-un-2026-12-09", "b-deux-2026-12-10"]]}), 1)
        self.assertEqual(c.fusionner(l, {"fusionner": [["a-un-2026-12-09", "b-deux-2026-12-10"]]}), 0)

    def test_victime_anonyme(self):
        self.assertEqual(c.trouver_organisme("Paris : Un grand cabinet d’avocats, qui compte Sarkozy parmi ses clients, victime d’une cyberattaque", REP)[0], "Un grand cabinet d'avocats")

    def test_statuts(self):
        self.assertEqual(c.statut("Interflora : un pirate affirme détenir des données"), "Revendiqué")
        self.assertEqual(c.statut("Sanofi : des pirates menacent de divulguer des données"), "Revendiqué")
        i = self.inc("X", "2026-12-09")
        i["articles"][0]["titre"] = "X alerte ses clients après une fuite"
        c.statut_des_titres(i)
        self.assertEqual(i["statut"], "Confirmé")

    def test_adresses(self):
        for bon in ("https://www.lemonde.fr/rss", "http://a.fr:8080/x"):
            self.assertTrue(c.adresse_permise(bon), bon)
        for mauvais in ("file:///etc/passwd", "http://localhost/", "http://127.0.0.1/", "http://169.254.169.254/latest", "http://10.0.0.1/", "http://[::1]/", "http://2130706433/", "ftp://a.fr/", "http://x.internal/"):
            self.assertFalse(c.adresse_permise(mauvais), mauvais)
        r = c.urllib.request.Request("https://api.exemple.fr/x", headers={"X-API-KEY": "secret"})
        with self.assertRaises(ValueError):      # une clé ne suit jamais une redirection
            c.Redirection().redirect_request(r, None, 302, "", {}, "https://ailleurs.fr/")

    def test_annuaire(self):
        cle = lambda n: c.cle_organisme(n).replace(" ", "") == "nexity"
        e = lambda nom, ville, taille: {"nom_raison_sociale": nom, "tranche_effectif_salarie": taille, "siege": {"libelle_commune": ville}, "activite_principale": "68.32A", "section_activite_principale": "L"}
        self.assertEqual(c.annuaire.choisir([e("NEXITY", "SAINT-OUEN", "32"), e("NEXITY", "MARSEILLE", "NN")], cle)["siege"]["libelle_commune"], "SAINT-OUEN")
        self.assertIsNone(c.annuaire.choisir([e("NEXITY", "LYON", "22"), e("NEXITY", "PARIS", "11")], cle))      # deux sociétés possibles
        self.assertIsNone(c.annuaire.choisir([e("NEXITY", "LYON", "01"), e("NEXITY", "PARIS", "NN")], cle))      # trop petite pour trancher
        self.assertEqual(REP.commune("MARSEILLE 13EME")["nom"], "Marseille")
        self.assertEqual(REP.commune("NEUILLY-SUR-SEINE")["nom"], "Neuilly-sur-Seine")

    def test_sanctions(self):
        k = {}
        fil = {"u": {"titre": "Violation de données : sanction de 2,5 millions d’euros à l’encontre de la société EXEMPLE", "source": "CNIL (actualités)", "url": "https://www.cnil.fr/fr/x", "date": "2027-02-01T00:00:00+00:00"},
               "v": {"titre": "Cookies : sanction de 7 millions d’euros à l’encontre de la société AUTRE", "source": "CNIL (actualités)", "url": "https://www.cnil.fr/fr/y", "date": "2027-02-01T00:00:00+00:00"}}
        l = [self.inc("Free", "2024-10-25")]
        l[0]["id"] = "20241025-free"
        c.maj_sanctions(k, fil, l)
        self.assertEqual([(s["organisme"], s["montant"]) for s in k["sanctions"] if s.get("auto")], [("EXEMPLE", 2500000)])
        self.assertEqual(l[0]["sanction"]["montant"], 15000000)

    def test_reprise(self):
        import tempfile
        avant = c.DATA
        with tempfile.TemporaryDirectory() as d:
            c.DATA = Path(d)
            try:
                c.ecrire(c.DATA / "registre.json", {"maj": "2027-01-02T00:00:00+00:00", "incidents": [1] * 10})
                en_ligne = lambda maj, n: lambda u, limite=0: json.dumps({"maj": maj, "incidents": [1] * n}).encode()
                self.assertFalse(c.reprendre("https://x.fr/", en_ligne("2027-01-01T00:00:00+00:00", 10)))      # plus vieux
                self.assertFalse(c.reprendre("https://x.fr/", en_ligne("2027-01-03T00:00:00+00:00", 3)))       # il manque des incidents
                self.assertTrue(c.reprendre("https://x.fr/", en_ligne("2027-01-03T00:00:00+00:00", 11)))
            finally:
                c.DATA = avant

    def test_pages_sans_code(self):
        import shutil
        import tempfile
        piege = "<script>alert(1)</script>"
        i = self.inc("Méchant " + piege, "2026-12-09", via=piege, donnees=["E-mail"])
        i["id"] = "piege-2026-12-09"
        i["articles"][0].update(titre=piege, url="javascript:alert(1)")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for f in ("langue.js", "conseils.json"):
                shutil.copy(c.ICI.parent / "site" / f, d / f)
            c.pages.ecrire(d, [i], {}, "https://x.fr/", "a/b", T0, ["Nord"])
            toutes = [f.read_text(encoding="utf-8") for f in d.rglob("*.html")] + [f.read_text(encoding="utf-8") for f in d.rglob("*.xml")]
            self.assertGreater(len(toutes), 15)
            self.assertFalse(any("<script>" in p or 'href="javascript' in p for p in toutes))
            c.ET.parse(d / "feed.xml")
            i["id"] = "../../dehors"
            with self.assertRaises(ValueError):
                c.pages.ecrire(d, [i], {}, "https://x.fr/", "a/b", T0, ["Nord"])

    def test_alertes(self):
        sys.path.insert(0, str(c.ICI.parent / "outils"))
        import alerte
        t = dt.datetime(2027, 1, 5, 12, tzinfo=c.UTC)
        self.assertIsNone(alerte.message_retard("2027-01-05T10:00:00+00:00", t))
        self.assertIn("5 heures", alerte.message_retard("2027-01-05T07:00:00+00:00", t))
        self.assertIsNone(alerte.message_sources({"A": "2027-01-04T00:00:00+00:00"}, t))
        self.assertIn("- A x", alerte.message_sources({"A@x": "2027-01-01T00:00:00+00:00"}, t))

    def test_versions(self):
        sys.path.insert(0, str(c.ICI.parent / "outils"))
        import versions
        l = versions.lire(versions.CHANGELOG.read_text(encoding="utf-8"))
        numeros = [tuple(map(int, v["numero"].split("."))) for v in l]
        self.assertEqual(numeros, sorted(set(numeros), reverse=True))      # de la plus récente à la plus ancienne, sans doublon
        self.assertEqual(c.version_du_site(), l[0]["numero"])
        self.assertTrue(all(v["notes"] and "<!--" not in v["notes"] and len(v["titre"]) < 120 for v in l))

    def test_contacts_dpo(self):
        entete = ";".join(c.dpo.COLONNES.values())
        lignes = ["1;AIR SERVICES;LYON;dpo@plombier.fr;", "2;LAFORET;EYSINES;contact@boucherie.fr;", "3;NEXITY;PARIS;dpo@nexity.fr;nexity.fr/contact", "4;FLOA;BORDEAUX;mathilde.bouillet@floa.com;",
                  "5;INDIGO;PARIS;dpo@indigo.world;", "6;INDIGO;LILLE;dpo@indigo-logiciels.com;", "7;COMMUNE DE LENS;LENS;dpomutu@cdg62.fr;", "8;LENS SARL;PAU;dpo@lens.fr;",
                  "9;SCREWFIX;TEMPLEMARS;protectiondesdonnees@kingfisher.com;", "10;FEDERATION FRANCAISE DE TIR;PARIS;dpo@autre.fr;javascript:alert(1)", "11;ACCOR;PARIS;dpo@accor.com;"]
        noms = ["Laforêt", "Nexity", "Floa", "Indigo", "Mairie de Lens", "Screwfix", "Fédération Française de Tir", "Inconnu", "Accor"]
        incidents = [{"organisme": n, "secteur": "Collectivité" if n.startswith("Mairie") else "Autre"} for n in noms]
        lus = []

        def charger(u, limite=0):
            lus.append(u)
            return json.dumps({"resources": [{"format": "csv", "url": "https://x.fr/l.csv", "last_modified": "2026-12-07T09:00:00"}]}).encode() if u == c.dpo.JEU else (entete + "\n" + "\n".join(lignes)).encode()
        base = {"noms": {}}
        n = c.dpo.maj(base, incidents, {"noms": {"screwfix": {"siren": "9"}}}, {"dpo": {"Accor": None}}, T0, charger, c.cle_organisme, c.plat)
        mails = {k: (v or {}).get("mail") for k, v in base["noms"].items()}
        self.assertEqual(mails, {"Laforêt": None, "Nexity": "dpo@nexity.fr", "Floa": None, "Indigo": None, "Mairie de Lens": "dpomutu@cdg62.fr", "Screwfix": "protectiondesdonnees@kingfisher.com",
                                 "Fédération Française de Tir": "dpo@autre.fr", "Inconnu": None, "Accor": None})
        self.assertEqual((n, base["noms"]["Nexity"]["url"], "url" in base["noms"]["Fédération Française de Tir"]), (4, "https://nexity.fr/contact", False))
        c.dpo.maj(base, incidents, {}, {}, T0 + dt.timedelta(hours=1), charger, c.cle_organisme, c.plat)      # pas de second téléchargement
        self.assertEqual(len(lus), 2)
        self.assertIsNone(c.dpo.adresse_web("https://urlr.me/abc"))
        for nominative in ("jean.dupont@x.fr", "marie.dpo@x.fr", "secretariat35@x.fr", "dpo@x", "dpo@x.fr?bcc=y"):
            self.assertFalse(c.dpo.generique(nominative, "X", c.plat), nominative)

    def test_reprise_sans_fichier_neuf(self):
        import tempfile
        avant = c.DATA
        with tempfile.TemporaryDirectory() as d:
            c.DATA = Path(d)
            try:
                def en_ligne(u, limite=0):
                    if "dpo" in u:
                        raise OSError("404")
                    return json.dumps({"maj": "2027-01-03T00:00:00+00:00", "incidents": [1]}).encode()
                self.assertTrue(c.reprendre("https://x.fr/", en_ligne))
            finally:
                c.DATA = avant


class Qualite(unittest.TestCase):
    def test_dates_a_venir(self):
        self.assertEqual(c.date_passee("2026-12-31", "2027-01-01"), "2026-12-31")
        self.assertEqual(c.date_passee("2027-01-02", "2027-01-01"), "2027-01-01")      # décalage horaire
        self.assertEqual(c.date_passee("2027-12-28", "2027-01-01"), "2026-12-28")      # faute d'année dans la source
        self.assertEqual(c.date_passee("2028-02-29", "2027-06-01"), "2027-02-28")

    def test_classement_des_attaquants(self):
        q = c.attaquants
        i = {"date": "2025-11-21", "attaquants": [{"nom": "clop", "source": "A", "url": "a"}, {"nom": "Cl0p", "source": "B", "url": "b"}]}
        q.unifier(i)
        self.assertEqual([(a["nom"], a["source"]) for a in i["attaquants"]], [("Cl0p", "A")])
        inc = lambda id, nom, **k: {"id": id, "date": "2026-12-01", "organisme": id, "secteur": "Autre", "attaquants": [{"nom": nom, "source": "S", "url": "u"}], **k}
        lot = [inc("a", "0xRuby", personnes=100, volume={"lignes": 5000}), inc("b", "0xRuby", personnes=50), inc("c", "qilin"), {**inc("d", "akira"), "date": "2024-01-01"}]
        r = q.bilan(lot, "2026-01-01", [{"nom": "qilin", "n": 9}, {"nom": "thegentlemen", "n": 8}, {"nom": "inconnu", "n": 99}, {"nom": "akira", "n": 1}])
        self.assertEqual([(x["nom"], x["n"], x["fiche"]) for x in r], [("Qilin", 9, True), ("The Gentlemen", 8, False), ("0xRuby", 2, True), ("Akira", 1, True)])      # le plus grand compte, jamais la somme
        self.assertEqual([x["nom"] for x in q.plus_gros(r)], ["0xRuby"])
        self.assertEqual((r[2]["personnes"], r[2]["lignes"]), (150, 5000))
        self.assertNotIn("personnes", r[0])      # inconnu n'est pas zéro

    def test_volumes(self):
        for titre, attendu in {"Cyberattaque de l’ANTS : 120 millions d’enregistrements revendiqués": {"lignes": 120_000_000}, "Un pirate affirme avoir volé 1,45 milliard de données": {"lignes": 1_450_000_000},
                               "met en vente 1,69 Go de données": {"go": 1.69}, "volé 1,7 To de documents": {"go": 1700}, "fuite de données (1.22Go, 13 446 enregistrements)": {"lignes": 13446, "go": 1.22},
                               "fuite de données (2.7 millions d’amendes)": {"lignes": 2_700_000}, "En 2026, données volées": {}, "273 000 clients touchés": {}}.items():
            with self.subTest(titre):
                self.assertEqual(c.volume([titre]), attendu)

    def test_meme_menu_partout(self):
        import re
        lire = lambda t: re.findall(r'<a href="(?:\.\./)*(?:index\.html)?([^"]*)"[^>]*>([^<]*)</a>', re.search(r"<nav.*?</nav>", t, re.S)[0])
        site = c.DATA.parent
        mots = c.pages.lire_langue(site)
        for en in (False, True):
            attendu = lire(c.pages.page(c.pages.Langue(en, *mots), "incident/x.html", "", "", "", "https://x/"))
            self.assertEqual(len(attendu), 10)
            for n in ("index", "concerne", "registre", "failles", "a-propos"):
                with self.subTest(n, en=en):
                    self.assertEqual(lire((site / ("en" if en else "") / f"{n}.html").read_text(encoding="utf-8")), attendu)

    def test_societe_des(self):
        self.assertEqual(c.cle_incident("Société des eaux de l’est", None), c.cle_incident("Eaux de l'Est", None))
        self.assertNotEqual(c.cle_incident("Société générale", None), c.cle_incident("Générale", None))

    def test_pages_des_prestataires(self):
        """langue.js et pages.py doivent donner le même nom de fichier."""
        import shutil, subprocess
        if not shutil.which("node"):
            self.skipTest("node absent")
        code = (c.DATA.parent / "langue.js").read_text(encoding="utf-8")
        ligne = next(l for l in code.splitlines() if l.startswith("const pagePrestataire"))
        noms = ["Isoskèle", "Essilor / BBGR", "Direction du Numérique (DINUM)", "L’œil & Cie", "x" * 90]
        js = "const EN=false,BASE='';" + ligne + "console.log(JSON.stringify(" + json.dumps(noms) + ".map(pagePrestataire)))"
        r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(r, [f"prestataire/{c.pages.cle(n)}.html" for n in noms])


if __name__ == "__main__":
    unittest.main()
