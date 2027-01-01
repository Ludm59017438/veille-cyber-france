// Affiche les données préparées par collecte/collecte.py. Aucun service extérieur n'est appelé.
'use strict';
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
const court = (s) => jourDe(s).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
const nombre = (n) => n.toLocaleString('fr-FR');
const age = (s) => Math.round((new Date().setHours(0, 0, 0, 0) - jourDe(s)) / 864e5);
const lieuDe = (i) => i.lieu || i.siege?.lieu;
const nomDe = (i) => i.organisme || i.lieu || 'Organisme non précisé';

const vue = { jours: 30, statut: 'Tous', q: '', lieu: '', jour: '', tout: false };
let incidents = [];

function filtrer(avecLieu, avecJour = true) {
  const q = plat(vue.q.trim());
  return incidents.filter((i) => age(i.date) < vue.jours && (!avecJour || !vue.jour || i.date === vue.jour) && (vue.statut === 'Tous' || i.statut === vue.statut)
    && (!avecLieu || !vue.lieu || lieuDe(i) === vue.lieu) && (!q || i.cherche.includes(q)));
}

function choisir(cible, options, cle) {
  cible.replaceChildren(...options.map(([valeur, texte]) => {
    const b = el('button', { type: 'button', 'aria-pressed': vue[cle] === valeur }, texte);
    b.addEventListener('click', () => { Object.assign(vue, { [cle]: valeur, lieu: '', jour: '', tout: false }); dessiner(); cible.querySelector('[aria-pressed=true]').focus(); });
    return b;
  }));
}

// Comment l'attaquant est entré, et les failles en cause, avec leur gravité.
let citees = {};
const virguleUn = (v) => v.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const gravite = (f) => (f?.score ? ` (gravité ${virguleUn(f.score)} sur 10)` : '');
function failleLien(c) { return el('span', {}, lien(c.cve, 'https://www.cve.org/CVERecord?id=' + c.cve), gravite(citees[c.cve]), c.lien === 'rapprochée' ? ', rapprochée' : ''); }
function methodeDe(i) {
  const r = [];
  for (const m of i.methodes || []) r.push(r.length ? ', ' : '', m.nom.toLowerCase().replace('ddos', 'DDoS') + (m.nom === 'Prestataire piraté' && i.via ? ` (${i.via})` : '') + (m.pirate ? ', selon le pirate' : ''));
  for (const c of i.cves || []) r.push(' · ', failleLien(c));
  return r;
}

// « Marne : les données… » sous le titre « Marne » : le nom n'est pas répété.
function sansNom(titre, nom) {
  const [debut, ...fin] = titre.split(' : ');
  const suite = fin.length && plat(debut).startsWith(plat(nom).slice(0, 12)) ? fin.join(' : ') : titre;
  if (plat(suite) === plat(nom)) return "Fuite ou attaque signalée. Détails dans l'article.";
  return suite[0].toUpperCase() + suite.slice(1);
}

function fiche(i) {
  const details = [i.lieu || (i.siege && `siège à ${i.siege.lieu}`), i.secteur !== 'Autre' ? i.secteur : null].filter(Boolean).join(' · ');
  const p = el('p', { class: 'detail' }, details ? details + ' · ' : '', i.personnes ? el('span', { class: 'chiffre-pers' }, nombre(i.personnes) + ' personnes') : null, i.personnes ? ' · ' : '');
  const vus = new Set();
  if (i.donnees) p.prepend(el('span', { class: 'donnees' }, 'Données : ' + i.donnees.join(', ').toLowerCase().replace('iban', 'IBAN')));
  const comment = methodeDe(i);
  if (comment.length) p.prepend(el('span', { class: 'donnees' }, 'Méthode : ', ...comment));
  i.articles.filter((a) => !vus.has(a.source) && vus.add(a.source)).forEach((a, n) => p.append(n ? ', ' : '', lien(a.source, a.url)));
  return el('article', {}, el('time', { datetime: i.date }, court(i.date)), el('div', {},
    el('div', { class: 'ligne-titre' }, el('h3', {}, nomDe(i)), el('span', { class: 'statut ' + plat(i.statut) }, i.statut)),
    el('p', {}, i.resume || sansNom(i.articles[0].titre, nomDe(i))), p));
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
      'aria-label': `${l.nom}, ${l.n} incident${l.n > 1 ? 's' : ''}${l.siege ? ', siège' : ''}`, 'aria-pressed': vue.lieu === l.nom,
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
  choisir($('periodes'), [[7, '7 jours'], [30, '30 jours'], [90, '90 jours']], 'jours');
  choisir($('statuts'), ['Tous', 'Confirmé', 'Revendiqué', 'Signalé'].map((s) => [s, s]), 'statut');
  const liste = filtrer(true), montres = vue.tout ? liste : liste.slice(0, 6);
  const n = (t) => liste.filter((i) => i.statut === t).length;
  $('bilan').textContent = `${nombre(liste.length)} incident${liste.length > 1 ? 's' : ''}, dont ${n('Confirmé')} confirmé${n('Confirmé') > 1 ? 's' : ''}` + (n('Revendiqué') ? ` et ${n('Revendiqué')} revendiqué${n('Revendiqué') > 1 ? 's' : ''}` : '');
  frise();
  $('liste').replaceChildren(...(montres.length ? montres.map(fiche) : [el('p', {}, 'Aucun incident ne correspond. Élargissez la période ou effacez la recherche.')]));
  $('plus').hidden = liste.length === montres.length;
  $('plus').textContent = `Afficher les ${liste.length - montres.length} autres incidents`;
  const choix = [vue.lieu, vue.jour && court(vue.jour)].filter(Boolean).join(', ');
  $('lieu-choisi').hidden = !choix;
  $('lieu-choisi').textContent = `${choix} : tout revoir`;
  const sans = filtrer(false).filter((i) => i.x === undefined && !i.siege).length;
  $('sans-lieu').textContent = sans ? `${nombre(sans)} sans lieu connu, absent${sans > 1 ? 's' : ''} de la carte.` : '';
  dessinerCarte();
}

const jourIso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const ilYA = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return jourIso(d); };
const mediane = (v) => { const t = [...v].sort((a, b) => a - b); return t.length ? t[Math.floor(t.length / 2)] : 0; };
const compter = (liste, cle) => { const m = new Map(); for (const i of liste) { const v = cle(i); if (v) m.set(v, [...(m.get(v) || []), i]); } return [...m].sort((a, b) => b[1].length - a[1].length); };

// Une barre par jour, sur 30 jours au plus ; un clic ne garde que ce jour.
function frise() {
  const n = Math.min(30, vue.jours), base = filtrer(true, false);
  const jours = Array.from({ length: n }, (_, k) => ilYA(n - 1 - k)).map((j) => [j, base.filter((i) => i.date === j).length]);
  const max = Math.max(1, ...jours.map((j) => j[1]));
  $('jours').replaceChildren(...jours.map(([j, v], k) => {
    const b = el('button', { type: 'button', title: `${court(j)} : ${v}`, 'aria-label': `${court(j)}, ${v} incident${v > 1 ? 's' : ''}`, 'aria-pressed': vue.jour === j },
      el('i', { style: `height:${Math.round(v / max * 62)}px` }), el('em', {}, n <= 7 || (n - 1 - k) % 7 === 0 && k < n - 2 ? court(j) : ''));
    b.addEventListener('click', () => { vue.jour = vue.jour === j ? '' : j; vue.tout = false; dessiner(); });
    return b;
  }));
}

function lignes(cible, donnees, clic, unite = '') {
  const max = Math.max(1, ...donnees.map((d) => d.n));
  cible.append(...donnees.map((d) => {
    const contenu = [el('span', { class: 'rang' }, el('span', {}, d.nom), el('strong', {}, nombre(d.n) + unite)), el('i', { style: `width:${d.n / max * 100}%` })];
    if (!clic) return el('div', {}, ...contenu);
    const b = el('button', { type: 'button' }, ...contenu);
    b.addEventListener('click', () => clic(d.nom));
    return b;
  }));
}

function chercher(texte) {
  Object.assign(vue, { jours: 30, statut: 'Tous', q: texte, lieu: '', jour: '', tout: false });
  $('q').value = texte; dessiner(); $('q').scrollIntoView({ block: 'center' });
}

function analyse() {
  const mois = incidents.filter((i) => age(i.date) < 30);
  const rangs = (cle) => compter(mois, cle).map(([nom, l]) => ({ nom, n: l.length }));
  lignes($('secteurs'), rangs((i) => i.secteur !== 'Autre' && i.secteur).slice(0, 9), chercher);
  lignes($('departements'), rangs((i) => i.dep).slice(0, 9), chercher);
  const sans = mois.filter((i) => !i.dep).length;
  $('dep-note').textContent = sans ? `${sans} incidents sur ${mois.length} ne citent aucune ville. Les sièges ne sont pas comptés ici.` : '';
  const fuites = mois.filter((i) => i.personnes).sort((a, b) => b.personnes - a.personnes).slice(0, 6);
  $('fuites').replaceChildren(...fuites.map((i) => el('li', {}, el('b', {}, nombre(i.personnes)), lien(nomDe(i), i.articles[0].url), `, ${i.statut.toLowerCase()}`)));
  const presta = compter(incidents.filter((i) => age(i.date) < 60), (i) => i.via);
  const plusieurs = presta.filter(([, l]) => l.length > 1).slice(0, 6), seuls = presta.filter(([, l]) => l.length === 1).map(([v, l]) => `${v} (${nomDe(l[0])})`);
  $('cascade').hidden = !plusieurs.length;
  $('cascades').replaceChildren(...plusieurs.map(([v, l]) => el('div', {}, el('div', { class: 'presta' }, el('strong', {}, v), `${l.length} victimes connues`),
    el('div', { class: 'victimes' }, ...l.slice(0, 6).map((i) => el('div', {}, el('p', {}, el('strong', {}, nomDe(i)), court(i.date))))))));
  $('autres-presta').textContent = seuls.length ? `Autres prestataires cités une seule fois : ${seuls.join(', ')}.` : '';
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
  const nom = (m) => jourDe(m + '-01').toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' });
  const somme = (l) => l.reduce((t, [, n]) => t + n, 0), an = finis.slice(-12), avant = finis.slice(-24, -12), record = finis.reduce((a, b) => (b[1] > a[1] ? b : a));
  $('recensement').hidden = false;
  $('recens-texte').textContent = `${nombre(somme(an))} fuites recensées en douze mois` + (avant.length === 12 ? `, contre ${nombre(somme(avant))} les douze mois d'avant` : '') + `. Le mois le plus chargé est ${nom(record[0])}, avec ${nombre(record[1])} fuites.`;
  $('recens-mois').setAttribute('role', 'img');
  $('recens-mois').setAttribute('aria-label', 'Fuites par mois : ' + mois.map(([m, n]) => `${nom(m)} ${n}`).join(', '));
  $('recens-mois').replaceChildren(...mois.map(([m, n]) => el('i', { title: `${nom(m)} : ${n}`, class: m === record[0] ? 'fort' : '', style: `height:${n / max * 100}%` })));
  $('recens-mois').after(el('div', { class: 'axe' }, el('span', {}, nom(mois[0][0])), el('span', {}, `maximum ${nombre(max)}`), el('span', {}, nom(mois.at(-1)[0]))));
  lignes($('recens-types'), f.types.slice(0, 11).map((t) => ({ nom: t.nom, n: Math.round(t.n / f.avec_donnees * 100) })), null, ' %');
  $('recens-records').replaceChildren(...f.records.slice(0, 6).map((r) => el('li', {}, el('b', {}, nombre(r.n)), lien(r.nom, r.url), `, ${court(r.date)} ${r.date.slice(0, 4)}, ${r.statut.toLowerCase()}`)));
}

function methodes(c) {
  const m = c.methodes, f = c.failles;
  if (!m?.avec || !f) return;
  citees = f.citees || {};
  $('methodes').hidden = false;
  $('methodes-texte').textContent = `La méthode est connue pour ${nombre(m.avec)} incidents sur ${nombre(m.incidents)} en un an. Elle vient des titres et des articles accessibles, que le site lit peu à peu (${nombre(m.articles_lus)} lus).`;
  lignes($('methodes-barres'), m.methodes);
  $('failles-liees').replaceChildren(...(f.liees.length ? f.liees.slice(0, 6).map((l) => el('li', {}, el('strong', {}, l.nom), `, ${court(l.date)} ${l.date.slice(0, 4)}${l.pirate ? ', selon le pirate' : ''}`,
    ...l.cves.map((x) => el('div', {}, citees[x.cve]?.produit ? citees[x.cve].produit + ' : ' : '', failleLien(x))), el('small', {}, 'Source : ', lien(l.cves[0].source, l.cves[0].url)))) : [el('li', {}, "Aucune pour l'instant : les articles ne nomment presque jamais la faille.")]));
  $('failles-recentes').replaceChildren(...f.recentes.slice(0, 5).map((x) => el('li', {}, el('strong', {}, `${x.editeur} ${x.produit}`.trim()), ' ', lien(x.cve, 'https://www.cve.org/CVERecord?id=' + x.cve), gravite(x))));
  $('failles-texte').textContent = `« Rapprochée » : l'article nomme le logiciel, pas la faille exacte. `
    + `${nombre(f.sur_30_jours)} failles ajoutées en 30 jours au catalogue américain des failles exploitées, qui en compte ${nombre(f.total)}.`;
}

function chiffres(c) {
  methodes(c);
  const mois = Object.entries(c.cnil?.mois || {}).slice(-6);
  if (mois.length) {
    const nomMois = (m, o) => jourDe(m + '-01').toLocaleDateString('fr-FR', o);
    const total = mois.reduce((t, [, n]) => t + n, 0);
    $('cnil').hidden = false;
    $('cnil-texte').textContent = `${nombre(total)} notifications de ${nomMois(mois[0][0], { month: 'long', year: 'numeric' })} à ${nomMois(mois.at(-1)[0], { month: 'long', year: 'numeric' })}, derniers mois publiés.`;
    const dernier = mois.at(-1);
    tuile(2, 'Violations déclarées', nomMois(dernier[0], { month: 'long' }), nombre(dernier[1]), mois.map((m) => m[1]), 'notifications à la CNIL', '#chiffres');
    for (const [id, titre, d] of [['cnil-secteurs', 'Par secteur, sur la même période', c.cnil.secteurs], ['cnil-causes', 'Par origine', c.cnil.causes],
      ['cnil-types', 'Données concernées', c.cnil.types?.map((t) => ({ ...t, nom: t.nom === 'NIR' ? 'Numéro de sécurité sociale' : /autres données/.test(t.nom) ? 'Autres données' : /financières/.test(t.nom) ? 'Informations financières et économiques' : t.nom }))], ['cnil-ampleur', 'Nombre de personnes touchées par violation', parTaille(c.cnil.ampleur)]]) {
      if (d?.length) { $(id).hidden = false; $(id).append(el('h3', {}, titre)); lignes($(id), d.slice(0, id === 'cnil-causes' ? 5 : 7)); }
    }
    barres($('cnil-barres'), mois.map(([m, n]) => ({ nom: nomMois(m, { month: 'short' }), n })), 200, 'Notifications par mois');
  }
  fuites(c.fuites);
  const r = c.rancongiciels;
  if (r?.semaines) {
    $('rancon').hidden = false;
    const sem = r.semaines.map((x) => x.n), habitude = mediane(sem);
    $('rancon-texte').textContent = `${nombre(r.total_90j)} organisations françaises revendiquées en 90 jours. Une semaine habituelle en compte ${habitude}.`;
    tuile(3, 'Rançongiciels', '30 jours', nombre(r.total_30j ?? r.total_90j), sem, 'organisations revendiquées, courbe sur 13 semaines', '#chiffres', (v) => v > 2 * habitude);
    barres($('rancon-semaines'), r.semaines.map((s) => { const d = jourDe(s.lundi); return { nom: d.getDate() + '/' + (d.getMonth() + 1), n: s.n }; }), 110, 'Revendications par semaine', 2 * habitude);
    const max = Math.max(1, ...r.groupes_90j.map((g) => g.n));
    $('rancon-groupes').replaceChildren(...r.groupes_90j.map((g) => el('div', {}, el('div', {}, el('span', {}, g.nom), el('strong', {}, nombre(g.n))), el('i', { style: `width:${g.n / max * 100}%` }))));
  }
  const jours = Object.entries(c.attaques_web?.jours || {});
  if (jours.length > 7) {
    const parts = jours.map(([, v]) => v.part), usuel = mediane(parts), max = Math.max(...parts, 0.001), virgule = (v) => v.toLocaleString('fr-FR', { maximumFractionDigits: 2 });
    const mois = jours.slice(-30), moyenne = mois.reduce((t, [, v]) => t + v.part, 0) / mois.length, rang = mediane(mois.map(([, v]) => v.rang ?? 101));
    $('radar').hidden = false;
    $('radar-texte').textContent = `${virgule(moyenne)} % des attaques web mondiales ces 30 derniers jours, contre ${virgule(usuel)} % d'habitude.` + (rang <= 100 ? ` Un jour typique, la France est au ${rang}${rang === 1 ? 'er' : 'e'} rang des pays visés.` : '');
    $('radar-barres').setAttribute('role', 'img');
    $('radar-barres').setAttribute('aria-label', `Part quotidienne des attaques, de ${virgule(Math.min(...parts))} à ${virgule(max)} %`);
    $('radar-barres').replaceChildren(...jours.map(([j, v]) => el('i', { title: `${court(j)} : ${virgule(v.part)} %`, class: v.part > 2 * usuel ? 'fort' : '', style: `height:${v.part / max * 100}%` })), el('hr', { style: `bottom:${usuel / max * 100}%` }));
    $('radar-barres').after(el('div', { class: 'axe' }, el('span', {}, court(jours[0][0])), el('span', {}, `maximum ${virgule(max)} %`), el('span', {}, court(jours.at(-1)[0]))));
    tuile(4, 'Attaques web', '30 jours', rang <= 100 ? `${rang}${rang === 1 ? 'er' : 'e'}` : virgule(moyenne) + ' %', mois.map(([, v]) => v.part), rang <= 100 ? 'pays le plus visé, un jour typique' : 'des attaques mondiales', '#chiffres', (v) => v > 2 * usuel);
  }
}

const filVue = { rubrique: 'Tout', n: 12 };
function fil(articles) {
  const noms = ['Tout', ...compter(articles, (a) => a.rubrique).map(([r]) => r)];
  const liste = articles.filter((a) => filVue.rubrique === 'Tout' || a.rubrique === filVue.rubrique);
  $('rubriques').replaceChildren(...noms.map((r) => {
    const b = el('button', { type: 'button', 'aria-pressed': filVue.rubrique === r }, r);
    b.addEventListener('click', () => { Object.assign(filVue, { rubrique: r, n: 12 }); fil(articles); $('rubriques').querySelector('[aria-pressed=true]').focus(); });
    return b;
  }));
  $('fil').replaceChildren(...liste.slice(0, filVue.n).map((a) => el('li', {}, lien(a.titre, a.url), el('small', {}, el('b', {}, a.rubrique), ` · ${a.source} · ${court(jourIso(new Date(a.date)))}`))));
  $('fil-plus').hidden = liste.length <= filVue.n;
  $('fil-plus').textContent = `Afficher la suite (${liste.length - filVue.n})`;
  $('fil-plus').onclick = () => { filVue.n += 24; fil(articles); };
}

function etat(e) {
  const minutes = Math.round((Date.now() - new Date(e.maj)) / 6e4);
  const quand = minutes < 2 ? "à l'instant" : minutes < 90 ? `il y a ${minutes} min` : minutes < 2880 ? `il y a ${Math.round(minutes / 60)} h` : `il y a ${Math.round(minutes / 1440)} jours`;
  $('maj').textContent = `Mis à jour ${quand}.`;
  const ok = e.sources.filter((s) => s.ok).length;
  $('sources-texte').textContent = `${ok} source${ok > 1 ? 's' : ''} sur ${e.sources.length} ${ok > 1 ? 'ont' : 'a'} répondu à la dernière lecture.`;
  $('sources-liste').replaceChildren(...e.sources.map((s) => el('li', { class: s.ok ? '' : 'panne' }, lien(s.nom, s.site),
    el('small', {}, !s.ok ? 'En panne à la dernière lecture' : s.lus ? `${nombre(s.lus)} ${/^Bonjour/.test(s.nom) ? 'fiches lues' : /^Failles/.test(s.nom) ? 'failles suivies' : 'articles lus'}` : 'À jour'))));
  if (e.alerte) {
    const a = $('alerte').querySelector('a');
    a.textContent = e.alerte.titre; a.href = /^https:/.test(e.alerte.url) ? e.alerte.url : '#';
    $('alerte').hidden = false;
  }
}

const charger = (nom) => fetch(`data/${nom}.json`, { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error(nom); return r.json(); });
$('q').addEventListener('input', (e) => { Object.assign(vue, { q: e.target.value, tout: false }); dessiner(); });
$('plus').addEventListener('click', () => { vue.tout = true; dessiner(); });
$('lieu-choisi').addEventListener('click', () => { vue.lieu = vue.jour = ''; dessiner(); });
const arrivees = [
charger('incidents').then((d) => {
  incidents = d.incidents.map((i) => ({ ...i, cherche: plat([i.organisme, i.lieu, i.secteur, i.dep, i.via, i.siege?.lieu, i.resume, ...(i.donnees || []), ...(i.methodes || []).map((m) => m.nom), ...(i.cves || []).map((c) => c.cve), ...i.articles.map((a) => a.titre)].join(' ')) }));
  const mois = incidents.filter((i) => age(i.date) < 30);
  tuile(1, 'Incidents signalés', '30 jours', nombre(mois.length), Array.from({ length: 30 }, (_, k) => mois.filter((i) => i.date === ilYA(29 - k)).length), `dont ${mois.filter((i) => age(i.date) < 7).length} sur 7 jours`, '#incidents');
  dessiner(); analyse();
  let largeur = $('carte').clientWidth;
  new ResizeObserver(() => { const l = $('carte').clientWidth; if (l !== largeur) { largeur = l; dessinerCarte(); } }).observe($('carte'));
}).catch(() => { $('liste').textContent = 'Les incidents ne se chargent pas. Rechargez la page dans quelques minutes.'; }),
charger('chiffres').then((c) => { chiffres(c); if (incidents.length) dessiner(); }).catch(() => {})];
// Les graphiques allongent la page : on rejoint la section demandée une fois qu'ils sont là.
Promise.all(arrivees).then(() => { const c = location.hash.length > 1 && document.getElementById(location.hash.slice(1)); if (c) c.scrollIntoView({ behavior: 'instant' }); });
charger('actualites').then((d) => (d.articles.length ? fil(d.articles) : ($('actualites').hidden = true))).catch(() => { $('actualites').hidden = true; });
charger('etat').then(etat).catch(() => { $('sources').hidden = true; });
