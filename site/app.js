// Affiche les données préparées par collecte/collecte.py. Aucun service extérieur n'est appelé.
'use strict';
// langue.js fournit t(français, anglais), mot(valeur), premier(incident) et BASE.
const $ = (id) => document.getElementById(id);
// Tout texte venu des sources passe par textContent : il ne peut jamais devenir du code.
function el(balise, attributs = {}, ...enfants) {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs)) k === 'class' ? (e.className = v) : e.setAttribute(k, v);
  e.append(...enfants.filter((x) => x !== null && x !== undefined));
  return e;
}
const lien = (texte, url) => (/^https?:\/\//i.test(url) ? el('a', { href: url, rel: 'noopener' }, texte) : texte);
const plat = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const jourDe = (s) => { const [a, m, j] = s.split('-').map(Number); return new Date(a, m - 1, j); };
const court = (s) => jourDe(s).toLocaleDateString(LOC, { day: 'numeric', month: 'short' });
const nombre = (n) => n.toLocaleString(LOC);
// En jours. Jamais négatif : la source peut dater de demain, ou le visiteur être à l'ouest de Paris.
const age = (s) => Math.max(0, Math.round((new Date().setHours(0, 0, 0, 0) - jourDe(s)) / 864e5));
const lieuDe = (i) => i.lieu || i.siege?.lieu;
const nomDe = (i) => i.organisme || i.lieu || mot('Organisme non précisé');

// tranche : la barre de l'histogramme choisie, [âge le plus récent, âge le plus ancien] en jours.
const vue = { jours: 30, statut: 'Tous', q: '', lieu: '', secteur: '', dep: '', tranche: null, tout: false };
let incidents = [];

const dansTranche = (i, [de, a]) => age(i.date) >= de && age(i.date) <= a;
function filtrer(avecLieu, avecTranche = true) {
  const q = plat(vue.q.trim());
  return incidents.filter((i) => age(i.date) < vue.jours && (!avecTranche || !vue.tranche || dansTranche(i, vue.tranche)) && (vue.statut === 'Tous' || i.statut === vue.statut)
    && (!vue.secteur || i.secteur === vue.secteur) && (!vue.dep || i.dep === vue.dep)
    && (!avecLieu || !vue.lieu || lieuDe(i) === vue.lieu) && (!q || i.cherche.includes(q)));
}

function choisir(cible, options, cle) {
  cible.replaceChildren(...options.map(([valeur, texte]) => {
    const b = el('button', { type: 'button', 'aria-pressed': vue[cle] === valeur }, texte);
    b.addEventListener('click', () => { Object.assign(vue, { [cle]: valeur, tranche: null, tout: false }); dessiner(); cible.querySelector('[aria-pressed=true]').focus(); });
    return b;
  }));
}

// Comment l'attaquant est entré, et les failles en cause, avec leur gravité.
let citees = {};
const virguleUn = (v) => v.toLocaleString(LOC, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const gravite = (f) => (f?.score ? t(` (gravité ${virguleUn(f.score)} sur 10)`, ` (severity ${virguleUn(f.score)} out of 10)`) : '');
function failleLien(c) { return el('span', {}, lien(c.cve, 'https://www.cve.org/CVERecord?id=' + c.cve), gravite(citees[c.cve]), c.lien === 'rapprochée' ? t(', rapprochée', ', possible match') : ''); }
function technique(id) { return id && ATTACK[id] ? el('a', { class: 'attack', href: attackUrl(id), rel: 'noopener', title: `MITRE ATT&CK : ${ATTACK[id][0]}` + (EN ? '' : ` (${ATTACK[id][1]})`) }, id) : null; }
function methodeDe(i) {
  const r = [];
  for (const m of i.methodes || []) {
    r.push(r.length ? ', ' : '', mot(m.nom).toLowerCase().replace('ddos', 'DDoS') + (m.nom === 'Prestataire piraté' && i.via ? ` (${mot(i.via)})` : ''));
    if (technique(m.technique)) r.push(' ', technique(m.technique));
    if (m.pirate) r.push(t(', selon le pirate', ', according to the attacker'));
  }
  for (const c of i.cves || []) r.push(' · ', failleLien(c));
  return r;
}
// « Revendiqué par » : le site rapporte un nom et sa source, il ne désigne pas un coupable.
const attaquantDe = (i) => (i.attaquants || []).flatMap((a, n) => [n ? ', ' : '', el('a', { href: pageAttaquant(cleAttaquant(a.nom)) }, a.nom), t(' selon ', ' according to '), lien(a.source, a.url)]);

// « Marne : les données… » sous le titre « Marne » : le nom n'est pas répété.
function sansNom(titre, nom) {
  const [debut, ...fin] = titre.split(' : ');
  const suite = fin.length && plat(debut).startsWith(plat(nom).slice(0, 12)) ? fin.join(' : ') : titre;
  if (plat(suite) === plat(nom)) return t("Fuite ou attaque signalée. Détails dans l'article.", 'Breach or attack reported. See the article.');
  return suite[0].toUpperCase() + suite.slice(1);
}

function fiche(i) {
  const details = [i.lieu || (i.siege && t(`siège à ${i.siege.lieu}`, `headquartered in ${i.siege.lieu}`)), i.secteur !== 'Autre' ? mot(i.secteur) : null].filter(Boolean).join(' · ');
  const p = el('p', { class: 'detail' }, details ? details + ' · ' : '', i.personnes ? el('span', { class: 'chiffre-pers' }, nombre(i.personnes) + t(' personnes', ' people')) : null, i.personnes ? ' · ' : '');
  const vus = new Set();
  if (i.donnees && !EN) p.prepend(el('span', { class: 'donnees' }, t('Données : ', 'Data: ') + i.donnees.map(mot).join(', ').toLowerCase().replace('iban', 'IBAN').replace('id doc', 'ID doc')));
  const comment = methodeDe(i);
  if (comment.length) p.prepend(el('span', { class: 'donnees' }, t('Méthode : ', 'Method: '), ...comment));
  if (i.attaquants) p.prepend(el('span', { class: 'donnees' }, t('Attribué à ', 'Attributed to '), ...attaquantDe(i)));
  i.articles.filter((a) => !vus.has(a.source) && vus.add(a.source)).forEach((a, n) => p.append(n ? ', ' : '', lien(a.source, a.url)));
  return el('article', {}, el('time', { datetime: i.date }, court(i.date)), el('div', {},
    el('div', { class: 'ligne-titre' }, el('h3', {}, el('a', { href: pageIncident(i.id) }, nomDe(i))), el('span', { class: 'statut ' + plat(i.statut) }, mot(i.statut))),
    ...(EN ? [el('p', {}, phraseAnglaise(i)), el('p', { class: 'origine', lang: premier(i).langue || 'fr' }, sansNom(premier(i).titre, nomDe(i)), premier(i).langue === 'en' ? '' : el('small', { lang: 'en' }, ' (in French)'))]
      : [el('p', {}, i.resume || sansNom(premier(i).titre, nomDe(i)))]), p));
}

// Fenêtre de la loupe sur la carte, en % : 6 de large à partir de 47,9 ; 6,29 de haut à partir de 22,6.
const dansLoupe = (l) => Math.hypot((l.x - 50.9) / 3, (l.y - 25.75) / 3.15) < 0.92;

function dessinerCarte() {
  const lieux = new Map();
  for (const i of filtrer(false)) {
    const ou = i.x !== undefined ? i : i.siege, nom = lieuDe(i);
    if (!ou) continue;
    const l = lieux.get(nom) || { nom, x: ou.x, y: ou.y, n: 0, neuf: false, siege: true };
    l.n++; l.neuf = l.neuf || age(i.date) < 7; l.siege = l.siege && !i.lieu;
    lieux.set(nom, l);
  }
  const carte = $('carte'), L = carte.clientWidth, H = carte.clientHeight;
  const points = [], loupe = [], noms = [];
  const occupe = [{ g: 0, d: L * 0.24, h: H * 0.66, b: H }];
  const liste = [...lieux.values()].sort((a, b) => b.neuf - a.neuf || b.n - a.n);
  for (const l of liste) {
    const dedans = dansLoupe(l);
    l.bouton = el('button', { type: 'button', class: 'point' + (l.neuf ? ' neuf' : '') + (l.n > 1 ? ' groupe' : '') + (l.siege ? ' siege' : ''), title: l.nom,
      'aria-label': `${l.nom}, ${l.n} incident${l.n > 1 ? 's' : ''}${l.siege ? t(', siège', ', headquarters') : ''}`, 'aria-pressed': vue.lieu === l.nom,
      style: dedans ? `left:${(l.x - 47.9) / 0.06}%;top:${(l.y - 22.6) / 0.0629}%` : `left:${l.x}%;top:${l.y}%` }, el('span', {}, l.n > 1 ? String(l.n) : ''));
    l.bouton.addEventListener('click', () => { vue.lieu = vue.lieu === l.nom ? '' : l.nom; vue.tout = false; dessiner(); });
    (dedans ? loupe : points).push(l.bouton);
    if (!dedans) { const x = l.x / 100 * L, y = l.y / 100 * H; l.px = x; l.py = y; occupe.push({ g: x - 10, d: x + 10, h: y - 10, b: y + 10 }); }
  }
  // Le nom d'une ville est écrit à droite ou à gauche du point, seulement s'il y a la place.
  for (const l of liste) {
    if (l.px === undefined) continue;
    const large = l.nom.length * 7.2, moi = l.py;
    for (const g of [l.px + 14, l.px - 14 - large]) {
      const b = { g, d: g + large, h: moi - 8, b: moi + 8 };
      if (b.g < 0 || b.d > L || occupe.some((o) => b.g < o.d && b.d > o.g && b.h < o.b && b.b > o.h)) continue;
      occupe.push(b);
      noms.push(el('span', { class: 'nom-lieu', 'aria-hidden': 'true', style: g > l.px ? `left:${g}px;top:${moi}px` : `right:${L - l.px + 14}px;top:${moi}px` }, l.nom));
      break;
    }
  }
  $('points').replaceChildren(...points, ...noms);
  $('points-idf').replaceChildren(...loupe);
}

function dessiner() {
  choisir($('periodes'), [7, 30, 90].map((n) => [n, n + t(' jours', ' days')]), 'jours');
  choisir($('statuts'), ['Tous', 'Confirmé', 'Revendiqué', 'Signalé'].map((s) => [s, mot(s)]), 'statut');
  const liste = filtrer(true), montres = vue.tout ? liste : liste.slice(0, 6);
  const n = (t) => liste.filter((i) => i.statut === t).length;
  $('bilan').textContent = t(`${nombre(liste.length)} incident${liste.length > 1 ? 's' : ''}, dont ${n('Confirmé')} confirmé${n('Confirmé') > 1 ? 's' : ''}` + (n('Revendiqué') ? ` et ${n('Revendiqué')} revendiqué${n('Revendiqué') > 1 ? 's' : ''}` : ''),
    `${nombre(liste.length)} incident${liste.length === 1 ? '' : 's'}: ${n('Confirmé')} confirmed` + (n('Revendiqué') ? `, ${n('Revendiqué')} claimed` : ''));
  frise();
  $('liste').replaceChildren(...(montres.length ? montres.map(fiche) : [el('p', {}, t('Aucun incident ne correspond. Élargissez la période ou effacez la recherche.', 'No matching incident. Choose a longer period or clear the search.'))]));
  $('plus').hidden = liste.length === montres.length;
  $('plus').textContent = t(`Afficher les ${liste.length - montres.length} autres incidents`, `Show ${liste.length - montres.length} more incidents`);
  const choix = [vue.secteur && mot(vue.secteur), vue.dep, vue.lieu, vue.tranche && nomTranche(vue.tranche)].filter(Boolean).join(', ');
  $('lieu-choisi').hidden = !choix;
  $('lieu-choisi').textContent = t(`${choix} : tout revoir`, `${choix}: show all`);
  const sans = filtrer(false).filter((i) => i.x === undefined && !i.siege).length;
  $('sans-lieu').textContent = sans ? t(`${nombre(sans)} sans lieu connu, absent${sans > 1 ? 's' : ''} de la carte.`, `${nombre(sans)} with no known location, not on the map.`) : '';
  dessinerCarte();
}

const jourIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const ilYA = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return jourIso(d); };
const mediane = (v) => { const t = [...v].sort((a, b) => a - b); return t.length ? t[Math.floor(t.length / 2)] : 0; };
const compter = (liste, cle) => { const m = new Map(); for (const i of liste) { const v = cle(i); if (v) m.set(v, [...(m.get(v) || []), i]); } return [...m].sort((a, b) => b[1].length - a[1].length); };

// Une barre par jour, ou par semaine sur 90 jours : les barres couvrent toujours toute la période, et leur somme est le total affiché.
const nomTranche = ([de, a]) => (de === a ? court(ilYA(de)) : t(`du ${court(ilYA(a))} au ${court(ilYA(de))}`, `${court(ilYA(a))} to ${court(ilYA(de))}`));
function frise() {
  const pas = vue.jours > 30 ? 7 : 1, n = Math.ceil(vue.jours / pas), base = filtrer(true, false);
  const tranches = Array.from({ length: n }, (_, k) => { const de = (n - 1 - k) * pas; return [de, Math.min(de + pas, vue.jours) - 1]; }).map((x) => [x, base.filter((i) => dansTranche(i, x)).length]);
  const max = Math.max(1, ...tranches.map((x) => x[1]));
  $('jours').setAttribute('aria-label', pas > 1 ? t('Incidents par semaine', 'Incidents per week') : t('Incidents par jour', 'Incidents per day'));
  if ($('jours-aide')) $('jours-aide').textContent = pas > 1 ? t('Une barre par semaine, cliquez pour filtrer', 'One bar per week, click to filter') : t('Une barre par jour, cliquez pour filtrer', 'One bar per day, click to filter');
  $('jours').replaceChildren(...tranches.map(([x, v], k) => {
    const choisie = vue.tranche?.[0] === x[0], reste = n - 1 - k, repere = pas > 1 ? reste % 3 === 0 : n <= 7 || (reste % 7 === 0 && k < n - 2);
    const b = el('button', { type: 'button', title: `${nomTranche(x)}${t(' : ', ': ')}${v}`, 'aria-label': `${nomTranche(x)}, ${v} incident${v > 1 ? 's' : ''}`, 'aria-pressed': choisie },
      el('i', { style: `height:${Math.round(v / max * 62)}px` }), el('em', {}, repere ? court(ilYA(x[1])) : ''));
    b.addEventListener('click', () => { vue.tranche = choisie ? null : x; vue.tout = false; dessiner(); });
    return b;
  }));
}

function lignes(cible, donnees, clic, unite = '') {
  const max = Math.max(1, ...donnees.map((d) => d.n));
  cible.append(...donnees.map((d) => {
    const contenu = [el('span', { class: 'rang' }, el('span', {}, mot(d.nom), d.technique ? ' ' : '', technique(d.technique)), el('strong', {}, nombre(d.n) + unite)), el('i', { style: `width:${d.n / max * 100}%` })];
    if (!clic) return el('div', {}, ...contenu);
    const b = el('button', { type: 'button' }, ...contenu);
    b.addEventListener('click', () => clic(d.nom));
    return b;
  }));
}

// Un clic dans « Qui est touché » montre exactement les incidents comptés : même période, même critère, pas une recherche dans le texte.
function montrer(critere) {
  Object.assign(vue, { jours: 30, statut: 'Tous', q: '', lieu: '', secteur: '', dep: '', tranche: null, tout: false }, critere);
  $('q').value = ''; dessiner(); $('periodes').scrollIntoView({ block: 'center' }); $('lieu-choisi').focus({ preventScroll: true });
}

function analyse() {
  const mois = incidents.filter((i) => age(i.date) < 30);
  const rangs = (cle) => compter(mois, cle).map(([nom, l]) => ({ nom, n: l.length }));
  lignes($('secteurs'), rangs((i) => i.secteur !== 'Autre' && i.secteur).slice(0, 9), (secteur) => montrer({ secteur }));
  lignes($('departements'), rangs((i) => i.dep).slice(0, 9), (dep) => montrer({ dep }));
  const sans = mois.filter((i) => !i.dep).length;
  $('dep-note').textContent = sans ? t(`${sans} incidents sur ${mois.length} ne citent aucune ville. Les sièges ne sont pas comptés ici.`, `${sans} of ${mois.length} incidents name no town. Headquarters are not counted here.`) : '';
  const fuites = mois.filter((i) => i.personnes).sort((a, b) => b.personnes - a.personnes).slice(0, 6);
  $('fuites').replaceChildren(...fuites.map((i) => el('li', {}, el('b', {}, nombre(i.personnes)), el('a', { href: pageIncident(i.id) }, nomDe(i)), `, ${mot(i.statut).toLowerCase()}`)));
  const presta = compter(incidents.filter((i) => age(i.date) < 90), (i) => i.via);
  const plusieurs = presta.filter(([, l]) => l.length > 1).slice(0, 6), seuls = presta.filter(([, l]) => l.length === 1).map(([v, l]) => `${mot(v)} (${nomDe(l[0])})`);
  $('cascade').hidden = !plusieurs.length;
  $('cascades').replaceChildren(...plusieurs.map(([v, l]) => el('div', {}, el('a', { class: 'presta', href: pagePrestataire(v) }, el('strong', {}, mot(v)), t(`${l.length} victimes connues`, `${l.length} known victims`)),
    el('div', { class: 'victimes' }, ...l.slice(0, l.length > 6 ? 5 : 6).map((i) => el('div', {}, el('p', {}, el('a', { href: pageIncident(i.id) }, nomDe(i)), court(i.date)))),
      l.length > 6 ? el('div', {}, el('p', {}, el('a', { href: pagePrestataire(v) }, t(`et ${l.length - 5} autres`, `and ${l.length - 5} more`)))) : null))));
  $('autres-presta').textContent = seuls.length ? t(`Autres prestataires cités une seule fois : ${seuls.join(', ')}.`, `Other suppliers named only once: ${seuls.join(', ')}.`) : '';
}

const tuiles = {};
function tuile(rang, titre, periode, valeur, serie, note, ancre, fort = () => false) {
  const max = Math.max(1e-9, ...serie);
  tuiles[rang] = el('a', { class: 'tuile', href: ancre }, el('span', {}, titre, el('span', {}, periode)), el('b', {}, valeur),
    el('div', { class: 'mini', 'aria-hidden': 'true' }, ...serie.map((v, k) => el('i', { class: fort(v, k) ? 'fort' : '', style: `height:${Math.round(v / max * 100)}%` }))), el('small', {}, note));
  $('tuiles').replaceChildren(...Object.keys(tuiles).sort().map((k) => tuiles[k]));
}

function barres(cible, donnees, hauteur, texte, seuil) {
  const max = Math.max(1, ...donnees.map((d) => d.n));
  cible.setAttribute('role', 'img');
  cible.setAttribute('aria-label', texte + ' : ' + donnees.map((d) => `${d.nom} ${d.n}`).join(', '));
  cible.replaceChildren(...donnees.map((d) => el('div', { class: (seuil ? d.n > seuil : d.n === max) ? 'haut' : '' },
    el('b', {}, nombre(d.n)), el('i', { style: `height:${Math.round(d.n / max * hauteur)}px` }), el('span', {}, d.nom))));
}

// « Entre 0 et 5 », « Entre 6 et 50 »… : de la plus petite à la plus grande fuite.
const parTaille = (d) => (d || []).filter((x) => /\d/.test(x.nom)).map((x) => ({ ...x, rang: /plus de/i.test(x.nom) ? 1e9 : +x.nom.match(/\d+/)[0] })).sort((a, b) => a.rang - b.rang);

// Le recensement de Bonjour la fuite, mois par mois depuis septembre 2024.
function fuites(f) {
  const mois = Object.entries(f?.mois || {});
  if (!f?.total || mois.length < 3) return;
  const ici = jourIso(new Date()).slice(0, 7), finis = mois.filter(([m]) => m !== ici), max = Math.max(1, ...mois.map((m) => m[1]));
  const nom = (m) => jourDe(m + '-01').toLocaleDateString(LOC, { month: 'long', year: 'numeric' });
  const somme = (l) => l.reduce((t, [, n]) => t + n, 0), an = finis.slice(-12), avant = finis.slice(-24, -12), record = finis.reduce((a, b) => (b[1] > a[1] ? b : a));
  $('recensement').hidden = false;
  $('recens-texte').textContent = t(`${nombre(somme(an))} fuites recensées en douze mois` + (avant.length === 12 ? `, contre ${nombre(somme(avant))} les douze mois d'avant` : '') + `. Le mois le plus chargé est ${nom(record[0])}, avec ${nombre(record[1])} fuites.`,
    `${nombre(somme(an))} breaches recorded in twelve months` + (avant.length === 12 ? `, up from ${nombre(somme(avant))} in the previous twelve`.replace('up from', somme(an) >= somme(avant) ? 'up from' : 'down from') : '') + `. The busiest month was ${nom(record[0])}, with ${nombre(record[1])} breaches.`);
  $('recens-mois').setAttribute('role', 'img');
  $('recens-mois').setAttribute('aria-label', t('Fuites par mois : ', 'Breaches per month: ') + mois.map(([m, n]) => `${nom(m)} ${n}`).join(', '));
  $('recens-mois').replaceChildren(...mois.map(([m, n]) => el('i', { title: `${nom(m)} : ${n}${m === ici ? t(', mois en cours', ', month in progress') : ''}`, class: m === record[0] ? 'fort' : m === ici ? 'partiel' : '', style: `height:${n / max * 100}%` })));
  $('recens-mois').after(el('div', { class: 'axe' }, el('span', {}, nom(mois[0][0])), el('span', {}, `maximum ${nombre(max)}`), el('span', {}, nom(mois.at(-1)[0]) + (mois.at(-1)[0] === ici ? t(' (en cours)', ' (in progress)') : ''))));
  lignes($('recens-types'), f.types.slice(0, 11).map((t) => ({ nom: t.nom, n: Math.round(t.n / f.avec_donnees * 100) })), null, t(' %', '%'));
  $('recens-records').replaceChildren(...f.records.slice(0, 6).map((r) => el('li', {}, el('b', {}, nombre(r.n)), el('a', { href: r.id ? pageIncident(r.id) : r.url }, r.nom), `, ${court(r.date)} ${r.date.slice(0, 4)}, ${mot(r.statut).toLowerCase()}`)));
}

function methodes(c) {
  const m = c.methodes, f = c.failles;
  if (!m?.avec || !f) return;
  citees = f.citees || {};
  $('methodes').hidden = false;
  $('methodes-texte').textContent = t(`La méthode est connue pour ${nombre(m.avec)} incidents sur ${nombre(m.incidents)} en un an. Elle vient des titres et des articles accessibles, que le site lit peu à peu (${nombre(m.articles_lus)} lus).`,
    `The method is known for ${nombre(m.avec)} of ${nombre(m.incidents)} incidents in a year. It comes from headlines and from the articles this site can read (${nombre(m.articles_lus)} so far).`);
  lignes($('methodes-barres'), m.methodes);
  $('failles-liees').replaceChildren(...(f.liees.length ? f.liees.slice(0, 6).map((l) => el('li', {}, el('strong', {}, l.id ? el('a', { href: pageIncident(l.id) }, l.nom) : l.nom), `, ${court(l.date)} ${l.date.slice(0, 4)}${l.pirate ? t(', selon le pirate', ', according to the attacker') : ''}`,
    ...l.cves.map((x) => el('div', {}, citees[x.cve]?.produit ? citees[x.cve].produit + t(' : ', ': ') : '', failleLien(x))), el('small', {}, t('Source : ', 'Source: '), lien(l.cves[0].source, l.cves[0].url)))) : [el('li', {}, t("Aucune pour l'instant : les articles ne nomment presque jamais la faille.", 'None yet: articles almost never name the vulnerability.'))]));
  $('failles-recentes').replaceChildren(...f.recentes.slice(0, 5).map((x) => el('li', {}, el('strong', {}, `${x.editeur} ${x.produit}`.trim()), ' ', lien(x.cve, 'https://www.cve.org/CVERecord?id=' + x.cve), gravite(x))));
  $('failles-texte').textContent = t(`« Rapprochée » : l'article nomme le logiciel, pas la faille exacte. ${nombre(f.sur_30_jours)} failles ajoutées en 30 jours au catalogue américain des failles exploitées, qui en compte ${nombre(f.total)}.`,
    `"Possible match": the article names the software, not the exact vulnerability. ${nombre(f.sur_30_jours)} vulnerabilities were added in 30 days to the US catalogue of exploited vulnerabilities, which lists ${nombre(f.total)}.`);
}

// Les deux classements des attaquants. Un chiffre absent n'est pas un zéro : l'attaquant n'apparaît simplement pas dans ce classement.
const grand = (v) => { if (v < 1e6) return nombre(v); const [x, m] = v >= 1e9 ? [v / 1e9, t('milliard', 'billion')] : [v / 1e6, 'million'], r = x.toLocaleString(LOC, { maximumFractionDigits: 1 }); return `${r} ${m}${!EN && x >= 2 ? 's' : ''}`; };
function attaquants(c) {
  const a = (c.attaquants || []).filter((x) => x.cle), su = c.attaquants_connus;
  if (!a.length || !su) return;
  $('attaquants').hidden = false;
  $('attaquants-texte').textContent = t(`En France, sur douze mois. Un attaquant est nommé pour ${nombre(su.avec)} incidents sur ${nombre(su.incidents)} : on voit ici ceux qui se font connaître, pas tous ceux qui attaquent.`,
    `In France, over twelve months. An attacker is named for ${nombre(su.avec)} of ${nombre(su.incidents)} incidents: these are the ones who make themselves known, not everyone who attacks.`);
  const nom = (x) => (x.fiche ? el('a', { href: pageAttaquant(x.cle) }, x.nom) : lien(x.nom, x.url));
  const classer = (id, l, cle, dire) => $(id).replaceChildren(...l.map((x) => el('div', {}, el('div', {}, el('span', {}, nom(x)), el('strong', {}, dire(x[cle]))), el('i', { style: `width:${x[cle] / l[0][cle] * 100}%` }))));
  classer('attaquants-actifs', a.slice(0, 6), 'n', nombre);
  classer('attaquants-gros', a.filter((x) => x.personnes).sort((x, y) => y.personnes - x.personnes).slice(0, 6), 'personnes', grand);
  const v = a.filter((x) => x.lignes).sort((x, y) => y.lignes - x.lignes).slice(0, 3).map((x) => t(`${x.nom} ${grand(x.lignes)}`, `${x.nom} ${grand(x.lignes)}`));
  $('attaquants-volumes').textContent = v.length ? t(`En lignes de données, qui ne sont pas des personnes : ${v.join(', ')}.`, `In records, which are not people: ${v.join(', ')}.`) : '';
}

// « 5 millions d'euros », « 500 000 euros »
const euros = (v) => (v >= 1e6 ? t(`${(v / 1e6).toLocaleString(LOC)} million${v >= 2e6 ? 's' : ''} d'euros`, `€${(v / 1e6).toLocaleString(LOC)} million`) : t(`${nombre(v)} euros`, `€${nombre(v)}`));
function sanctions(liste) {
  $('sanctions').hidden = !liste?.length;
  $('sanctions-liste').replaceChildren(...(liste || []).slice(0, 5).map((s) => el('li', {}, el('strong', {}, s.pages?.length ? el('a', { href: pageIncident(s.pages[0]) }, s.organisme) : s.organisme), ', ', lien(euros(s.montant), s.url), `, ${court(s.date)} ${s.date.slice(0, 4)}`)));
}

function chiffres(c) {
  methodes(c);
  sanctions(c.sanctions);
  attaquants(c);
  const mois = Object.entries(c.cnil?.mois || {}).slice(-6);
  if (mois.length) {
    const nomMois = (m, o) => jourDe(m + '-01').toLocaleDateString(LOC, o);
    const total = mois.reduce((t, [, n]) => t + n, 0);
    $('cnil').hidden = false;
    $('cnil-texte').textContent = `${nombre(total)} notifications ${t('de', 'from')} ${nomMois(mois[0][0], { month: 'long', year: 'numeric' })} ${t('à', 'to')} ${nomMois(mois.at(-1)[0], { month: 'long', year: 'numeric' })}, ${t('derniers mois publiés', 'the latest months published')}.`;
    const dernier = mois.at(-1);
    tuile(2, t('Violations déclarées', 'Reported breaches'), nomMois(dernier[0], { month: 'long' }), nombre(dernier[1]), mois.map((m) => m[1]), t('notifications à la CNIL', 'notifications to the data regulator'), '#chiffres');
    for (const [id, titre, d] of [['cnil-secteurs', t('Par secteur, sur la même période', 'By sector, same period'), c.cnil.secteurs], ['cnil-causes', t('Par origine', 'By cause'), c.cnil.causes],
      ['cnil-types', t('Données concernées', 'Data involved'), c.cnil.types?.map((t) => ({ ...t, nom: t.nom === 'NIR' ? 'Numéro de sécurité sociale' : /autres données/.test(t.nom) ? 'Autres données' : /financières/.test(t.nom) ? 'Informations financières et économiques' : t.nom }))], ['cnil-ampleur', t('Nombre de personnes touchées par violation', 'People affected per breach'), parTaille(c.cnil.ampleur)]]) {
      if (d?.length) { $(id).hidden = false; $(id).append(el('h3', {}, titre)); lignes($(id), d.slice(0, id === 'cnil-causes' ? 5 : 7)); }
    }
    barres($('cnil-barres'), mois.map(([m, n]) => ({ nom: nomMois(m, { month: 'short' }), n })), 200, t('Notifications par mois', 'Notifications per month'));
  }
  fuites(c.fuites);
  const r = c.rancongiciels;
  if (r?.semaines) {
    $('rancon').hidden = false;
    const sem = r.semaines.map((x) => x.n), habitude = mediane(sem);
    $('rancon-texte').textContent = t(`${nombre(r.total_90j)} organisations françaises revendiquées en 90 jours. Une semaine habituelle en compte ${habitude}.`, `${nombre(r.total_90j)} French organisations claimed in 90 days. A usual week has ${habitude}.`);
    tuile(3, t('Rançongiciels', 'Ransomware'), t('30 jours', '30 days'), nombre(r.total_30j ?? r.total_90j), sem, t('organisations revendiquées, courbe sur 13 semaines', 'organisations claimed, chart over 13 weeks'), '#chiffres', (v) => v > 2 * habitude);
    barres($('rancon-semaines'), r.semaines.map((s) => { const d = jourDe(s.lundi); return { nom: d.getDate() + '/' + (d.getMonth() + 1), n: s.n }; }), 110, t('Revendications par semaine', 'Claims per week'), 2 * habitude);
    const max = Math.max(1, ...r.groupes_90j.map((g) => g.n));
    $('rancon-groupes').replaceChildren(...r.groupes_90j.map((g) => el('div', {}, el('div', {}, el('span', {}, g.nom), el('strong', {}, nombre(g.n))), el('i', { style: `width:${g.n / max * 100}%` }),
      g.techniques?.length ? el('p', { class: 'habitudes' }, t('Techniques habituelles : ', 'Usual techniques: '), ...g.techniques.slice(0, 5).flatMap((x, k) => [k ? ', ' : '', lien(x.nom || x.id, attackUrl(x.id))])) : null)));
  }
  const jours = Object.entries(c.attaques_web?.jours || {});
  if (jours.length > 7) {
    const parts = jours.map(([, v]) => v.part), usuel = mediane(parts), max = Math.max(...parts, 0.001), virgule = (v) => v.toLocaleString(LOC, { maximumFractionDigits: 2 });
    const mois = jours.slice(-30), moyenne = mois.reduce((t, [, v]) => t + v.part, 0) / mois.length, rang = mediane(mois.map(([, v]) => v.rang ?? 101));
    $('radar').hidden = false;
    const rangDit = EN ? rang + (rang % 10 === 1 && rang !== 11 ? 'st' : rang % 10 === 2 && rang !== 12 ? 'nd' : rang % 10 === 3 && rang !== 13 ? 'rd' : 'th') : rang + (rang === 1 ? 'er' : 'e'), pc = t(' %', '%');
    $('radar-texte').textContent = t(`${virgule(moyenne)} % des attaques web mondiales ces 30 derniers jours, contre ${virgule(usuel)} % d'habitude.` + (rang <= 100 ? ` Un jour typique, la France est au ${rangDit} rang des pays visés.` : ''),
      `${virgule(moyenne)}% of web attacks worldwide in the last 30 days, against a usual ${virgule(usuel)}%.` + (rang <= 100 ? ` On a typical day, France is the ${rangDit} most targeted country.` : ''));
    $('radar-barres').setAttribute('role', 'img');
    $('radar-barres').setAttribute('aria-label', t('Part quotidienne des attaques', 'Daily share of attacks') + ` : ${virgule(Math.min(...parts))} – ${virgule(max)}${pc}`);
    $('radar-barres').replaceChildren(...jours.map(([j, v]) => el('i', { title: `${court(j)} : ${virgule(v.part)}${pc}`, class: v.part > 2 * usuel ? 'fort' : '', style: `height:${v.part / max * 100}%` })), el('hr', { style: `bottom:${usuel / max * 100}%` }));
    $('radar-barres').after(el('div', { class: 'axe' }, el('span', {}, court(jours[0][0])), el('span', {}, `maximum ${virgule(max)}${pc}`), el('span', {}, court(jours.at(-1)[0]))));
    tuile(4, t('Attaques web', 'Web attacks'), t('30 jours', '30 days'), rang <= 100 ? rangDit : virgule(moyenne) + pc, mois.map(([, v]) => v.part), rang <= 100 ? t('pays le plus visé, un jour typique', 'most targeted country on a typical day') : t('des attaques mondiales', 'of attacks worldwide'), '#chiffres', (v) => v > 2 * usuel);
  }
}

const filVue = { rubrique: 'Tout', n: 12 };
function fil(articles) {
  const ANGLAIS = t('En anglais', 'In English'), noms = ['Tout', ...compter(articles, (a) => a.rubrique).map(([r]) => r), ...(articles.some((a) => a.langue === 'en') ? [ANGLAIS] : [])];
  const liste = articles.filter((a) => filVue.rubrique === 'Tout' || (filVue.rubrique === ANGLAIS ? a.langue === 'en' : a.rubrique === filVue.rubrique));
  $('rubriques').replaceChildren(...noms.map((r) => {
    const b = el('button', { type: 'button', 'aria-pressed': filVue.rubrique === r }, mot(r));
    b.addEventListener('click', () => { Object.assign(filVue, { rubrique: r, n: 12 }); fil(articles); $('rubriques').querySelector('[aria-pressed=true]').focus(); });
    return b;
  }));
  $('fil').replaceChildren(...liste.slice(0, filVue.n).map((a) => el('li', {}, el('span', { lang: a.langue || 'fr' }, lien(a.titre, a.url)), el('small', {}, el('b', {}, mot(a.rubrique)), ` · ${mot(a.source)} · ${court(jourIso(new Date(a.date)))}${(a.langue === 'en') === EN ? '' : t(' · en anglais', ' · in French')}`))));
  $('fil-plus').hidden = liste.length <= filVue.n;
  $('fil-plus').textContent = t('Afficher la suite', 'Show more') + ` (${liste.length - filVue.n})`;
  $('fil-plus').onclick = () => { filVue.n += 24; fil(articles); };
}

function etat(e) {
  const minutes = Math.round((Date.now() - new Date(e.maj)) / 6e4);
  const [n, u] = minutes < 90 ? [minutes, 'min'] : minutes < 2880 ? [Math.round(minutes / 60), 'h'] : [Math.round(minutes / 1440), t('jours', 'days')];
  $('maj').textContent = minutes < 2 ? t("Mis à jour à l'instant.", 'Updated just now.') : t(`Mis à jour il y a ${n} ${u}.`, `Updated ${n} ${u} ago.`);
  const ok = e.sources.filter((s) => s.ok).length;
  $('sources-texte').textContent = t(`${ok} source${ok > 1 ? 's' : ''} sur ${e.sources.length} ${ok > 1 ? 'ont' : 'a'} répondu à la dernière lecture.`, `${ok} of ${e.sources.length} sources answered at the last check.`);
  $('sources-liste').replaceChildren(...e.sources.map((s) => el('li', { class: s.ok ? '' : 'panne' }, lien(mot(s.nom), s.site),
    el('small', {}, !s.ok ? t('En panne à la dernière lecture', 'Down at the last check') : s.lus ? `${nombre(s.lus)} ${/^Bonjour/.test(s.nom) ? t('fiches lues', 'records read') : /^Failles/.test(s.nom) ? t('failles suivies', 'vulnerabilities tracked') : t('articles lus', 'articles read')}` : t('À jour', 'Up to date')))));
  if (e.alerte) {
    const a = $('alerte').querySelector('a');
    a.textContent = e.alerte.titre; a.href = /^https:/.test(e.alerte.url) ? e.alerte.url : '#';
    $('alerte').hidden = false;
  }
}

const charger = (nom) => fetch(`${BASE}data/${nom}.json`, { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error(nom); return r.json(); });
$('q').addEventListener('input', (e) => { Object.assign(vue, { q: e.target.value, tout: false }); dessiner(); });
$('plus').addEventListener('click', () => { vue.tout = true; dessiner(); });
$('lieu-choisi').addEventListener('click', () => { Object.assign(vue, { lieu: '', secteur: '', dep: '', tranche: null }); dessiner(); });
const arrivees = [
charger('incidents').then((d) => {
  incidents = d.incidents.map((i) => ({ ...i, cherche: plat([i.organisme, i.lieu, i.secteur, i.dep, i.via, i.siege?.lieu, i.resume, ...(i.donnees || []), ...(i.methodes || []).map((m) => m.nom), ...(i.cves || []).map((c) => c.cve), ...(i.attaquants || []).map((a) => a.nom), ...(i.methodes || []).map((m) => m.technique), ...(EN ? [i.secteur, i.via, ...(i.donnees || []), ...(i.methodes || []).map((m) => m.nom)].map(mot) : []), ...i.articles.map((a) => a.titre)].join(' ')) }));
  const mois = incidents.filter((i) => age(i.date) < 30);
  tuile(1, t('Incidents signalés', 'Reported incidents'), t('30 jours', '30 days'), nombre(mois.length), Array.from({ length: 30 }, (_, k) => mois.filter((i) => i.date === ilYA(29 - k)).length), t('dont ', 'including ') + mois.filter((i) => age(i.date) < 7).length + t(' sur 7 jours', ' in the last 7 days'), '#incidents');
  dessiner(); analyse();
  let largeur = $('carte').clientWidth;
  new ResizeObserver(() => { const l = $('carte').clientWidth; if (l !== largeur) { largeur = l; dessinerCarte(); } }).observe($('carte'));
}).catch(() => { $('liste').textContent = t('Les incidents ne se chargent pas. Rechargez la page dans quelques minutes.', 'Incidents failed to load. Reload the page in a few minutes.'); }),
charger('chiffres').then((c) => { chiffres(c); if (incidents.length) dessiner(); }).catch(() => {})];
// Les graphiques allongent la page : on rejoint la section demandée une fois qu'ils sont là.
Promise.all(arrivees).then(() => { const c = location.hash.length > 1 && document.getElementById(location.hash.slice(1)); if (c) c.scrollIntoView({ behavior: 'instant' }); });
charger('actualites').then((d) => (d.articles.length ? fil(d.articles) : ($('actualites').hidden = true))).catch(() => { $('actualites').hidden = true; });
charger('etat').then(etat).catch(() => { $('sources').hidden = true; });

// La recherche de l'accueil ouvre « Suis-je concerné ? ». Les noms passent après le #, que le navigateur n'envoie pas au serveur.
function versConcerne() {
  const v = $('service').value.trim();
  if (v) location.href = 'concerne.html#nom=' + encodeURIComponent(v); else $('service').focus();
}
$('chercher').addEventListener('click', versConcerne);
$('service').addEventListener('keydown', (e) => { if (e.key === 'Enter') versConcerne(); });
