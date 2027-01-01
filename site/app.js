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
const nomDe = (i) => i.organisme || i.lieu || 'Organisme non précisé';

const vue = { jours: 30, statut: 'Tous', q: '', lieu: '', tout: false };
let incidents = [];

function filtrer(avecLieu) {
  const q = plat(vue.q.trim());
  return incidents.filter((i) => age(i.date) <= vue.jours && (vue.statut === 'Tous' || i.statut === vue.statut)
    && (!avecLieu || !vue.lieu || i.lieu === vue.lieu) && (!q || i.cherche.includes(q)));
}

function choisir(cible, options, cle) {
  cible.replaceChildren(...options.map(([valeur, texte]) => {
    const b = el('button', { type: 'button', 'aria-pressed': vue[cle] === valeur }, texte);
    b.addEventListener('click', () => { Object.assign(vue, { [cle]: valeur, lieu: '', tout: false }); dessiner(); cible.querySelector('[aria-pressed=true]').focus(); });
    return b;
  }));
}

// « Marne : les données… » sous le titre « Marne » : le nom n'est pas répété.
function sansNom(titre, nom) {
  const [debut, ...fin] = titre.split(' : ');
  const suite = fin.length && plat(debut).startsWith(plat(nom).slice(0, 12)) ? fin.join(' : ') : titre;
  if (plat(suite) === plat(nom)) return "Fuite ou attaque signalée. Détails dans l'article.";
  return suite[0].toUpperCase() + suite.slice(1);
}

function fiche(i) {
  const details = [i.lieu, i.secteur !== 'Autre' ? i.secteur : null].filter(Boolean).join(' · ');
  const p = el('p', { class: 'detail' }, details ? details + ' · ' : '');
  const vus = new Set();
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
    if (i.x === undefined) continue;
    const l = lieux.get(i.lieu) || { nom: i.lieu, x: i.x, y: i.y, n: 0, neuf: false };
    l.n++; l.neuf = l.neuf || age(i.date) <= 7;
    lieux.set(i.lieu, l);
  }
  const carte = $('carte'), L = carte.clientWidth, H = carte.clientHeight;
  const points = [], loupe = [], noms = [];
  const occupe = [{ g: 0, d: L * 0.24, h: H * 0.66, b: H }];
  const liste = [...lieux.values()].sort((a, b) => b.neuf - a.neuf || b.n - a.n);
  for (const l of liste) {
    const dedans = dansLoupe(l);
    l.bouton = el('button', { type: 'button', class: 'point' + (l.neuf ? ' neuf' : '') + (l.n > 1 ? ' groupe' : ''), title: l.nom,
      'aria-label': `${l.nom}, ${l.n} incident${l.n > 1 ? 's' : ''}`, 'aria-pressed': vue.lieu === l.nom,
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
  choisir($('periodes'), [[7, '7 jours'], [30, '30 jours'], [365, '1 an']], 'jours');
  choisir($('statuts'), ['Tous', 'Confirmé', 'Revendiqué', 'Signalé'].map((s) => [s, s]), 'statut');
  const liste = filtrer(true), montres = vue.tout ? liste : liste.slice(0, 6);
  $('n-tous').textContent = nombre(liste.length);
  $('n-conf').textContent = nombre(liste.filter((i) => i.statut === 'Confirmé').length);
  $('n-rev').textContent = nombre(liste.filter((i) => i.statut === 'Revendiqué').length);
  $('liste').replaceChildren(...(montres.length ? montres.map(fiche) : [el('p', {}, 'Aucun incident ne correspond. Élargissez la période ou effacez la recherche.')]));
  $('plus').hidden = liste.length === montres.length;
  $('plus').textContent = `Afficher les ${liste.length - montres.length} autres incidents`;
  $('lieu-choisi').hidden = !vue.lieu;
  $('lieu-choisi').textContent = `${vue.lieu} : revoir toute la France`;
  const sans = filtrer(false).filter((i) => i.x === undefined).length;
  $('sans-lieu').textContent = sans ? `${sans} sans lieu précis, absent${sans > 1 ? 's' : ''} de la carte.` : '';
  dessinerCarte();
}

function cascades(liste) {
  const actuelles = (liste || []).filter((c) => c.victimes.some((v) => age(v.date) <= 45));
  $('cascade').hidden = !actuelles.length;
  $('cascades').replaceChildren(...actuelles.map((c) => el('div', {},
    el('div', { class: 'presta' }, el('strong', {}, c.prestataire), c.detail || ''),
    el('div', { class: 'victimes' }, ...c.victimes.map((v) => el('div', {}, el('p', {}, el('strong', {}, v.nom), court(v.date))))),
    c.source ? el('p', { class: 'note' }, 'Source : ', lien(c.source.nom, c.source.url)) : null)));
}

function barres(cible, donnees, hauteur, texte) {
  const max = Math.max(1, ...donnees.map((d) => d.n));
  cible.setAttribute('role', 'img');
  cible.setAttribute('aria-label', texte + ' : ' + donnees.map((d) => `${d.nom} ${d.n}`).join(', '));
  cible.replaceChildren(...donnees.map((d) => el('div', { class: d.n === max ? 'haut' : '' },
    el('b', {}, nombre(d.n)), el('i', { style: `height:${Math.round(d.n / max * hauteur)}px` }), el('span', {}, d.nom))));
}

function chiffres(c) {
  const mois = Object.entries(c.cnil?.mois || {}).slice(-6);
  if (mois.length) {
    const nomMois = (m, o) => jourDe(m + '-01').toLocaleDateString('fr-FR', o);
    const total = mois.reduce((t, [, n]) => t + n, 0);
    $('cnil').hidden = false;
    $('cnil-texte').textContent = `${nombre(total)} notifications de ${nomMois(mois[0][0], { month: 'long', year: 'numeric' })} à ${nomMois(mois.at(-1)[0], { month: 'long', year: 'numeric' })}, derniers mois publiés.`;
    barres($('cnil-barres'), mois.map(([m, n]) => ({ nom: nomMois(m, { month: 'short' }), n })), 200, 'Notifications par mois');
  }
  const r = c.rancongiciels;
  if (r?.semaines) {
    $('rancon').hidden = false;
    $('rancon-texte').textContent = `${nombre(r.total_90j)} organisations françaises revendiquées en 90 jours. Ci-dessous, le nombre par semaine.`;
    barres($('rancon-semaines'), r.semaines.map((s) => { const d = jourDe(s.lundi); return { nom: d.getDate() + '/' + (d.getMonth() + 1), n: s.n }; }), 110, 'Revendications par semaine');
    const max = Math.max(1, ...r.groupes_90j.map((g) => g.n));
    $('rancon-groupes').replaceChildren(...r.groupes_90j.map((g) => el('div', {}, el('div', {}, el('span', {}, g.nom), el('strong', {}, nombre(g.n))), el('i', { style: `width:${g.n / max * 100}%` }))));
  }
}

function etat(e) {
  const minutes = Math.round((Date.now() - new Date(e.maj)) / 6e4);
  const quand = minutes < 2 ? "à l'instant" : minutes < 90 ? `il y a ${minutes} min` : minutes < 2880 ? `il y a ${Math.round(minutes / 60)} h` : `il y a ${Math.round(minutes / 1440)} jours`;
  $('maj').textContent = `Mis à jour ${quand}.`;
  const ok = e.sources.filter((s) => s.ok).length;
  $('sources-texte').textContent = `${ok} source${ok > 1 ? 's' : ''} sur ${e.sources.length} ${ok > 1 ? 'ont' : 'a'} répondu à la dernière lecture.`;
  $('sources-liste').replaceChildren(...e.sources.map((s) => el('li', { class: s.ok ? '' : 'panne' }, lien(s.nom, s.site),
    el('small', {}, !s.ok ? 'En panne à la dernière lecture' : s.lus ? `${s.lus} articles lus` : 'À jour'))));
  if (e.alerte) {
    const a = $('alerte').querySelector('a');
    a.textContent = e.alerte.titre; a.href = /^https:/.test(e.alerte.url) ? e.alerte.url : '#';
    $('alerte').hidden = false;
  }
}

const charger = (nom) => fetch(`data/${nom}.json`, { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error(nom); return r.json(); });
$('q').addEventListener('input', (e) => { Object.assign(vue, { q: e.target.value, tout: false }); dessiner(); });
$('plus').addEventListener('click', () => { vue.tout = true; dessiner(); });
$('lieu-choisi').addEventListener('click', () => { vue.lieu = ''; dessiner(); });
charger('incidents').then((d) => {
  incidents = d.incidents.map((i) => ({ ...i, cherche: plat([i.organisme, i.lieu, i.secteur, i.resume, ...i.articles.map((a) => a.titre)].join(' ')) }));
  dessiner(); cascades(d.cascades);
  let largeur = $('carte').clientWidth;
  new ResizeObserver(() => { const l = $('carte').clientWidth; if (l !== largeur) { largeur = l; dessinerCarte(); } }).observe($('carte'));
}).catch(() => { $('liste').textContent = 'Les incidents ne se chargent pas. Rechargez la page dans quelques minutes.'; });
charger('chiffres').then(chiffres).catch(() => {});
charger('etat').then(etat).catch(() => { $('sources').hidden = true; });
