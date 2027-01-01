// Le registre complet. Comme sur l'accueil, tout texte venu des sources passe par textContent.
'use strict';
const plat = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const $ = (id) => document.getElementById(id);
let tous = [], n = 100;

function cellule(ligne, balise, ...contenu) { const c = ligne.appendChild(document.createElement(balise)); c.append(...contenu.filter(Boolean)); return c; }

function dessiner() {
  const q = plat($('rq').value.trim()), liste = tous.filter((i) => i.cherche.includes(q));
  $('total').textContent = `${liste.length} incident${liste.length > 1 ? 's' : ''}${q ? ' trouvés' : ''}.`;
  $('lignes').replaceChildren(...liste.slice(0, n).map((i) => {
    const l = document.createElement('tr'), a = document.createElement('a'), t = document.createElement('time'), s = document.createElement('span');
    const [an, m, j] = i.date.split('-');
    t.dateTime = i.date; t.textContent = `${j}/${m}/${an}`;
    a.textContent = i.resume || i.articles[0].titre;
    if (/^https?:/.test(i.articles[0].url)) a.href = i.articles[0].url;
    s.className = 'statut ' + plat(i.statut); s.textContent = i.statut;
    cellule(l, 'td', t); cellule(l, 'th', i.organisme || i.lieu || 'Non précisé').scope = 'row';
    cellule(l, 'td', a); cellule(l, 'td', i.lieu); cellule(l, 'td', i.secteur !== 'Autre' ? i.secteur : ''); cellule(l, 'td', s);
    return l;
  }));
  $('suite').hidden = liste.length <= n;
  $('suite').textContent = `Afficher la suite (${liste.length - n})`;
}

$('rq').addEventListener('input', () => { n = 100; dessiner(); });
$('suite').addEventListener('click', () => { n += 200; dessiner(); });
fetch('data/incidents.json', { cache: 'no-cache' }).then((r) => r.json()).then((d) => {
  tous = d.incidents.map((i) => ({ ...i, cherche: plat([i.organisme, i.lieu, i.dep, i.secteur, i.statut, i.via, i.resume, ...i.articles.map((a) => a.titre)].join(' ')) }));
  dessiner();
}).catch(() => { $('total').textContent = 'Le registre ne se charge pas. Réessayez dans quelques minutes.'; });
