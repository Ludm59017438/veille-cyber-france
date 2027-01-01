// Le registre complet. Comme sur l'accueil, tout texte venu des sources passe par textContent. langue.js fournit t(), mot(), premier() et BASE.
'use strict';
const plat = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const $ = (id) => document.getElementById(id);
const FILTRES = ['annee', 'etat', 'technique', 'attaquant'];
let tous = [], n = 100;

function cellule(ligne, balise, ...contenu) { const c = ligne.appendChild(document.createElement(balise)); c.append(...contenu.filter(Boolean)); return c; }
function lien(texte, url) { const a = document.createElement('a'); a.textContent = texte; if (/^https?:/.test(url)) a.href = url; return a; }

function dessiner() {
  const q = plat($('rq').value.trim()), [annee, statut, technique, attaquant] = FILTRES.map((id) => $(id).value);
  const liste = tous.filter((i) => i.cherche.includes(q) && i.date.startsWith(annee) && (!statut || i.statut === statut)
    && (!technique || i.methodes?.some((m) => m.technique === technique)) && (!attaquant || i.attaquants?.some((a) => a.nom === attaquant)));
  const s = liste.length > 1 ? 's' : '', filtre = q || annee || statut || technique || attaquant, total = liste.length.toLocaleString(LOC);
  $('total').textContent = t(`${total} incident${s}${filtre ? ` trouvé${s}` : ''}.`, `${total} incident${liste.length === 1 ? '' : 's'}${filtre ? ' found' : ''}.`);
  $('lignes').replaceChildren(...liste.slice(0, n).map((i) => {
    const l = document.createElement('tr'), jour = document.createElement('time'), etat = document.createElement('span'), art = premier(i);
    jour.dateTime = i.date; jour.textContent = i.date.split('-').reverse().join('/');
    etat.className = 'statut ' + plat(i.statut); etat.textContent = mot(i.statut);
    cellule(l, 'td', jour); const nom = document.createElement('a'); nom.href = pageIncident(i.id); nom.textContent = i.organisme || i.lieu || mot('Organisme non précisé');
    cellule(l, 'th', nom).scope = 'row';
    cellule(l, 'td', lien(EN ? phraseAnglaise(i) : i.resume || art.titre, art.url));
    cellule(l, 'td', (i.donnees || []).map(mot).join(', '));
    const qui = cellule(l, 'td');
    for (const a of i.attaquants || []) { const d = document.createElement('div'), p = document.createElement('small'); p.append(t('selon ', 'according to '), lien(a.source, a.url)); const n = document.createElement('a'); n.textContent = a.nom; n.href = pageAttaquant(cleAttaquant(a.nom)); d.append(n, p); qui.append(d); }
    const comment = cellule(l, 'td');
    for (const m of i.methodes || []) { const d = document.createElement('div'); d.append(mot(m.nom), m.pirate ? t(' (selon le pirate)', ' (attacker’s claim)') : ''); if (m.technique) d.append(' ', lien(m.technique, attackUrl(m.technique))); comment.append(d); }
    for (const c of i.cves || []) { const d = document.createElement('div'); d.append(lien(c.cve, 'https://www.cve.org/CVERecord?id=' + c.cve)); comment.append(d); }
    cellule(l, 'td', i.lieu || (i.siege && `${i.siege.lieu} (${t('siège', 'headquarters')})`)); cellule(l, 'td', i.secteur !== 'Autre' ? mot(i.secteur) : ''); cellule(l, 'td', etat);
    return l;
  }));
  $('suite').hidden = liste.length <= n;
  $('suite').textContent = t('Afficher la suite', 'Show more') + ` (${liste.length - n})`;
}

const remplir = (id, valeurs, nom = (v) => v) => $(id).append(...[...new Set(valeurs)].map((v) => new Option(nom(v), v)));
$('rq').addEventListener('input', () => { n = 100; dessiner(); });
for (const id of FILTRES) $(id).addEventListener('change', () => { n = 100; dessiner(); });
$('suite').addEventListener('click', () => { n += 200; dessiner(); });
fetch(BASE + 'data/registre.json', { cache: 'no-cache' }).then((r) => r.json()).then((d) => {
  tous = d.incidents.map((i) => {
    const mots = [i.secteur, i.statut, i.via, ...(i.donnees || []), ...(i.methodes || []).map((m) => m.nom)];
    return { ...i, cherche: plat([i.organisme, i.lieu, i.dep, i.siege?.lieu, i.resume, ...mots, ...(EN ? mots.map(mot) : []), ...(i.methodes || []).map((m) => m.technique), ...(i.cves || []).map((c) => c.cve), ...(i.attaquants || []).map((a) => a.nom), ...i.articles.map((a) => a.titre)].join(' ')) };
  });
  remplir('annee', tous.map((i) => i.date.slice(0, 4)));
  remplir('technique', tous.flatMap((i) => (i.methodes || []).map((m) => m.technique).filter(Boolean)).sort(), (v) => `${v} ${ATTACK[v]?.[EN ? 0 : 1] || ''}`);
  remplir('attaquant', tous.flatMap((i) => (i.attaquants || []).map((a) => a.nom)).sort((a, b) => a.localeCompare(b)));
  dessiner();
}).catch(() => { $('total').textContent = t('Le registre ne se charge pas. Réessayez dans quelques minutes.', 'The register failed to load. Try again in a few minutes.'); });
