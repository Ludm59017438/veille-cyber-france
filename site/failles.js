// La base des failles exploitées, reliée aux fuites françaises.
'use strict';
const plat = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const $ = (id) => document.getElementById(id);
const fr = (v) => v.toLocaleString(LOC, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
let toutes = [], n = 100;

function cellule(ligne, balise, ...contenu) { const c = ligne.appendChild(document.createElement(balise)); c.append(...contenu.filter((x) => x || x === 0)); return c; }
function lien(texte, url) { const a = document.createElement('a'); a.textContent = texte; if (/^https?:/.test(url)) a.href = url; return a; }

function dessiner() {
  const q = plat($('rq').value.trim()), f = $('filtre').value, tri = $('tri').value;
  const liste = toutes.filter((x) => x.cherche.includes(q) && (!f || (f === 'france' ? x.fuites.length : f === 'rancon' ? x.rancon : x.score >= 9)));
  if (tri) liste.sort((a, b) => (b[tri] ?? -1) - (a[tri] ?? -1));
  $('total').textContent = t(`${liste.length.toLocaleString(LOC)} faille${liste.length > 1 ? 's' : ''}${q || f ? ` trouvée${liste.length > 1 ? 's' : ''}` : ''}.`, `${liste.length.toLocaleString(LOC)} vulnerabilit${liste.length === 1 ? 'y' : 'ies'}${q || f ? ' found' : ''}.`);
  $('lignes').replaceChildren(...liste.slice(0, n).map((x) => {
    const l = document.createElement('tr'), s = document.createElement('span'), jour = (x.ajout || x.publiee || '').split('-').reverse().join('/');
    s.textContent = x.score ? fr(x.score) : t('inconnue', 'unknown'); s.className = 'score' + (x.score >= 9 ? ' critique' : x.score >= 7 ? ' elevee' : '');
    cellule(l, 'td', jour); cellule(l, 'th', lien(x.cve, 'https://www.cve.org/CVERecord?id=' + x.cve)).scope = 'row';
    cellule(l, 'td', [x.editeur, x.produit].filter(Boolean).join(' ')); cellule(l, 'td', mot(x.genre)); cellule(l, 'td', s);
    cellule(l, 'td', x.epss == null ? '' : x.epss < 1 ? t('moins de 1 %', 'under 1%') : x.epss > 99 ? t('plus de 99 %', 'over 99%') : Math.round(x.epss) + t(' %', '%')); cellule(l, 'td', x.rancon ? t('Oui', 'Yes') : '');
    const c = cellule(l, 'td');
    for (const i of x.fuites) { const d = document.createElement('div'), p = document.createElement('small'); p.textContent = (i.lien === 'citée' ? t('citée', 'named in the article') : t('rapprochée', 'possible match')) + (i.pirate ? t(', selon le pirate', ', according to the attacker') : ''); d.append(lien(i.nom, i.url), p); c.append(d); }
    return l;
  }));
  $('suite').hidden = liste.length <= n;
  $('suite').textContent = t('Afficher la suite', 'Show more') + ` (${liste.length - n})`;
}

for (const id of ['rq', 'filtre', 'tri']) $(id).addEventListener('input', () => { n = 100; dessiner(); });
$('suite').addEventListener('click', () => { n += 200; dessiner(); });
const lire = (nom) => fetch(`${BASE}data/${nom}.json`, { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error(nom); return r.json(); });
Promise.all([lire('failles'), lire('chiffres')]).then(([b, c]) => {
  const liees = new Map();
  for (const i of c.failles?.liees || []) for (const x of i.cves) liees.set(x.cve, [...(liees.get(x.cve) || []), { nom: i.nom, pirate: i.pirate, lien: x.lien, url: x.url }]);
  toutes = b.failles.map((x) => ({ ...x, fuites: liees.get(x.cve) || [], cherche: '' })).map((x) => ({ ...x, cherche: plat([x.cve, x.editeur, x.produit, x.genre, mot(x.genre), ...x.fuites.map((i) => i.nom)].join(' ')) }));
  dessiner();
}).catch(() => { $('total').textContent = t('La base ne se charge pas. Réessayez dans quelques minutes.', 'The list failed to load. Try again in a few minutes.'); });
