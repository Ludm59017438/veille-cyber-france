// « Suis-je concerné ? » : la recherche se fait ici, dans le navigateur. Rien de ce qui est tapé ne part ailleurs.
'use strict';
const champ = document.getElementById('noms'), reponse = document.getElementById('reponse');
// « Leroy-Merlin » et « leroy merlin » se valent.
const simple = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
function el(balise, classe, ...enfants) { const e = document.createElement(balise); if (classe) e.className = classe; e.append(...enfants); return e; }
function lien(texte, url) { const a = el('a', '', texte); if (!/^[a-z]+:/i.test(url) || /^https:/.test(url)) a.href = url; return a; }
const jour = (s) => { const [a, m, j] = s.split('-').map(Number); return new Date(a, m - 1, j).toLocaleDateString(LOC, { day: 'numeric', month: 'long', year: 'numeric' }); };
let incidents = [], conseils = [];

// Le nom tapé doit commencer un mot : « Free » trouve « Free Mobile », pas « Carefree ». Les noms très courts doivent être entiers.
function trouve(texte, q) { const x = ` ${texte} `; return q.length < 4 ? x.includes(` ${q} `) : x.includes(` ${q}`); }

function bloc(saisi) {
  const q = simple(saisi), colle = q.replaceAll(' ', '');
  const liste = incidents.filter((i) => trouve(i.nom, q) || (colle.length > 4 && i.nom.replaceAll(' ', '') === colle) || trouve(i.tiers, q));
  const b = el('section', 'reponse', el('h2', '', saisi));
  if (!liste.length) { b.append(el('p', '', t('Aucune fuite relevée ici sous ce nom. Essayez un nom plus court, ou celui du groupe.', 'No breach recorded here under this name. Try a shorter name, or the parent group.'))); return b; }
  const s = liste.length > 1 ? 's' : '';
  b.append(el('p', '', t(`${liste.length} incident${s} relevé${s} depuis 2024.`, `${liste.length} incident${s} recorded since 2024.`)));
  const ul = el('ul', 'liees');
  for (const i of liste.slice(0, 15)) {
    const li = el('li', '', el('strong', '', lien(i.organisme || i.lieu || '', pageIncident(i.id))), ', ', jour(i.date), ' ', el('span', 'statut ' + simple(i.statut), mot(i.statut)));
    if (i.donnees) li.append(el('small', 'donnees', i.donnees.map(mot).join(', ')));
    if (i.via) li.append(el('small', 'donnees', t('Par son prestataire ', 'Through its supplier '), mot(i.via)));
    ul.append(li);
  }
  b.append(ul);
  if (liste.length > 15) b.append(el('p', '', t(`Et ${liste.length - 15} autres dans le `, `And ${liste.length - 15} more in the `), lien(t('registre', 'register'), 'registre.html'), '.'));
  const types = new Set(liste.flatMap((i) => i.donnees || [])), avis = el('ul', 'conseils');
  for (const c of conseils) if (!c.pour.length || c.pour.some((p) => types.has(p))) avis.append(el('li', '', EN ? c.en : c.fr, ' ', lien(EN ? c.nom_en : c.nom_fr, c.lien)));
  b.append(el('h3', '', t('Que faire', 'What to do')), avis);
  return b;
}

function chercher() {
  const noms = [...new Set(champ.value.split(/[,;]/).map((x) => x.trim()).filter((x) => simple(x).length > 1))].slice(0, 10);
  reponse.replaceChildren(...noms.map(bloc));
}

let attente;
champ.addEventListener('input', () => { clearTimeout(attente); attente = setTimeout(chercher, 250); });
Promise.all([fetch(BASE + 'data/registre.json', { cache: 'no-cache' }).then((r) => r.json()), fetch(BASE + 'conseils.json').then((r) => r.json())]).then(([d, c]) => {
  incidents = d.incidents.map((i) => ({ ...i, nom: simple(i.organisme || i.lieu), tiers: simple(i.via) })); conseils = c.conseils; chercher();
}).catch(() => { reponse.textContent = t('Le registre ne se charge pas. Réessayez dans quelques minutes.', 'The register failed to load. Try again in a few minutes.'); });
