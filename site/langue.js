// Français par défaut ; les pages du dossier en/ sont en anglais et utilisent les mêmes programmes et les mêmes données.
'use strict';
const EN = document.documentElement.lang === 'en', LOC = EN ? 'en-GB' : 'fr-FR', BASE = document.currentScript.dataset.base ?? (EN ? '../' : '');
// La page d'un incident, dans la langue courante.
const pageIncident = (id) => (EN ? BASE + 'en/' : BASE) + 'incident/' + encodeURIComponent(id) + '.html';
// Même règle que cle_attaquant() dans collecte/attaquants.py. Les noms reçus sont déjà unifiés, d'où un seul alias.
const cleAttaquant = (nom) => { const k = nom.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]/g, ''); return k === 'cl0p' ? 'clop' : k; };
const pageAttaquant = (cle) => (EN ? BASE + 'en/' : BASE) + 'attaquant/' + cle + '.html';
// Même règle que cle() dans collecte/pages.py, qui nomme les fichiers.
const pagePrestataire = (nom) => (EN ? BASE + 'en/' : BASE) + 'prestataire/' + (nom.toLowerCase().replaceAll('œ', 'oe').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 70) || 'x') + '.html';
const t = (fr, en) => (EN ? en : fr);
// Les valeurs rangées dans les données sont en français : voici leur nom anglais.
const MOTS = {
  'Tous': 'All', 'Tout': 'All', 'Confirmé': 'Confirmed', 'Revendiqué': 'Claimed', 'Signalé': 'Reported',
  'Santé': 'Health', 'Éducation': 'Education', 'Collectivité': 'Local government', 'État': 'Central government', 'Immobilier': 'Real estate', 'Banque et assurance': 'Banking and insurance',
  'Sport et associations': 'Sports and non-profits', 'Transport': 'Transport', 'Médias': 'Media', 'Commerce': 'Retail', 'Numérique': 'Technology', 'Industrie et services': 'Industry and services', 'Autre': 'Other',
  'Faille logicielle': 'Software vulnerability', 'Accès mal protégé': 'Poorly secured access', 'Identifiants volés': 'Stolen credentials', 'Hameçonnage': 'Phishing', 'Rançongiciel': 'Ransomware',
  'Site défiguré': 'Website defacement', 'Saturation (DDoS)': 'Denial of service (DDoS)', 'Aspiration de données': 'Data scraping', 'Prestataire piraté': 'Supplier breach',
  'E-mail': 'Email', 'Nom et prénom': 'Full name', 'Téléphone': 'Phone number', 'Adresse postale': 'Postal address', 'Date de naissance': 'Date of birth', 'IBAN ou carte bancaire': 'Bank details or card',
  'Mot de passe': 'Password', "Pièce d'identité": 'ID document', 'Numéro de sécurité sociale': 'Social security number', 'Commandes et contrats': 'Orders and contracts',
  'Justice': 'Justice', 'Failles': 'Vulnerabilities', 'Analyse': 'Analysis', 'International': 'International', 'Actualité': 'News', 'Alertes': 'Alerts',
  'Injection de commandes': 'Command injection', 'Exécution de code': 'Code execution', 'Injection SQL': 'SQL injection', 'Désérialisation': 'Deserialization', 'Lecture de fichiers interdits': 'Path traversal',
  'Connexion contournée': 'Authentication bypass', 'Droits mal vérifiés': 'Broken access control', 'Envoi de fichier piégé': 'Malicious file upload', 'Page piégée (XSS)': 'Cross-site scripting (XSS)',
  'Requête détournée (SSRF)': 'Server-side request forgery (SSRF)', 'Erreur de mémoire': 'Memory corruption', "Fuite d'information": 'Information exposure', 'Secret écrit dans le code': 'Hard-coded secret', 'Données mal contrôlées': 'Improper input validation',
  'Santé humaine et action sociale': 'Health and social work', 'Hébergement et restauration': 'Accommodation and food', 'Administration publique': 'Public administration', "Activités financières et d'assurance": 'Finance and insurance',
  'Activités spécialisées, scientifiques et techniques': 'Professional, scientific and technical', 'Activités immobilières': 'Real estate', 'Information et communication': 'Information and communication', 'Enseignement': 'Education',
  'Industrie manufacturière': 'Manufacturing', 'Transports et entreposage': 'Transport and storage', 'Activités de services administratifs et de soutien': 'Administrative and support services', 'Autres activités de services': 'Other services', 'Construction': 'Construction', 'Arts, spectacles et activités récréatives': 'Arts and recreation',
  'Coordonnées': 'Contact details', 'Etat civil': 'Civil status', 'Données d’identification ou d’accès': 'Login or access data', 'Autres données': 'Other data', 'Informations financières et économiques': 'Financial and economic data', 'Documents officiels': 'Official documents',
  'Les données concernées ne sont pas connues pour le moment': 'Not known yet',
  'Piratage, logiciel malveillant (par exemple rançongiciel) et/ou hameçonnage': 'Hacking, malware (such as ransomware) or phishing', 'Données personnelles envoyées à un mauvais destinataire': 'Data sent to the wrong recipient',
  "Publication non volontaire d'informations": 'Unintended publication', 'Equipement perdu ou volé': 'Lost or stolen device', 'Données de la mauvaise personne affichées sur le portail du client': "Wrong person's data shown on a customer portal",
  'Entre 0 et 5 personnes': '0 to 5 people', 'Entre 6 et 50 personnes': '6 to 50 people', 'Entre 51 et 300 personnes': '51 to 300 people', 'Entre 301 et 5000 personnes': '301 to 5,000 people', 'Plus de 5000 personnes': 'More than 5,000 people',
  'Prestataire de stationnement': 'Parking services supplier', 'Organisme non précisé': 'Unnamed organisation',
  'CNIL (actualités)': 'CNIL (news)', 'Failles (CISA, CVE, EPSS)': 'Vulnerabilities (CISA, CVE, EPSS)', 'NCSC (Royaume-Uni)': 'NCSC (UK)',
};
const mot = (v) => (EN && MOTS[v]) || v;
// Référentiel MITRE ATT&CK : le nom officiel, en anglais, et une explication en français.
const ATTACK = {
  'T1190': ['Exploit Public-Facing Application', "exploitation d'un service exposé sur Internet"], 'T1078': ['Valid Accounts', 'usage de comptes valides'], 'T1566': ['Phishing', 'hameçonnage'],
  'T1199': ['Trusted Relationship', "passage par un partenaire de confiance"], 'T1486': ['Data Encrypted for Impact', 'chiffrement des données'], 'T1491.002': ['External Defacement', "défiguration d'un site public"], 'T1498': ['Network Denial of Service', 'saturation du réseau'],
};
const attackUrl = (id) => 'https://attack.mitre.org/techniques/' + id.replace('.', '/') + '/';

// Une phrase en anglais, construite à partir des données : les titres d'origine restent en français.
const platL = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function phraseAnglaise(i) {
  const noms = (i.methodes || []).map((m) => m.nom), titres = platL([i.resume, ...i.articles.map((a) => a.titre)].join(' '));
  const quoi = noms.includes('Rançongiciel') ? 'ransomware attack' : noms.includes('Site défiguré') ? 'website defacement' : i.donnees || /fuite|vol de donnees|donnees .{0,40}(?:vole|expose|derobe)|breach/.test(titres) ? 'data breach' : 'cyberattack';
  return `${mot(i.statut)} ${quoi}` + (noms.includes('Prestataire piraté') && i.via ? ` at a supplier (${mot(i.via)})` : '') + (i.donnees ? ': ' + i.donnees.map((d) => mot(d).toLowerCase().replace(/^id /, 'ID ')).join(', ') : '') + '.';
}
// L'article à montrer d'abord : dans la langue de la page si possible.
const premier = (i) => i.articles.find((a) => (a.langue === 'en') === EN) || i.articles[0];

// Le choix FR / EN est retenu dans ce navigateur seulement.
for (const a of document.querySelectorAll('.langues a')) a.addEventListener('click', () => { try { localStorage.setItem('langue', a.hreflang); } catch { /* navigation privée */ } });
try {
  const interne = document.referrer.startsWith(location.origin + '/');
  if (!EN && !interne && localStorage.getItem('langue') === 'en') { const a = document.querySelector('.langues a[hreflang=en]'); if (a) location.replace(a.href + location.hash); }
} catch { /* navigation privée */ }

// Sur petit écran, le menu défile : la page ouverte doit y être visible.
{ const m = document.querySelector('.tete nav'), a = m?.querySelector('[aria-current]'); if (a) m.scrollLeft = a.offsetLeft - m.offsetLeft - 24; }

// Si la mise à jour s'arrête, le visiteur doit le savoir : un bandeau apparaît quand les données ont plus de trois heures.
fetch(BASE + 'data/etat.json', { cache: 'no-cache' }).then((r) => r.json()).then((e) => {
  const heures = Math.floor((Date.now() - new Date(e.maj)) / 36e5);
  if (!(heures >= 3)) return;
  const p = document.createElement('p'), duree = heures < 48 ? t(`${heures} heures`, `${heures} hours`) : t(`${Math.floor(heures / 24)} jours`, `${Math.floor(heures / 24)} days`);
  p.className = 'retard'; p.setAttribute('role', 'status');
  p.textContent = t(`La mise à jour est interrompue depuis ${duree}. Des incidents récents peuvent manquer.`, `Updates stopped ${duree} ago. Recent incidents may be missing.`);
  document.querySelector('header').after(p);
}).catch(() => { /* hors ligne */ });
