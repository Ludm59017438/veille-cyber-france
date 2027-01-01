// « Suis-je concerné ? » : la recherche se fait ici, dans le navigateur. Rien de ce qui est tapé ne part ailleurs.
'use strict';
const champ = document.getElementById('noms'), reponse = document.getElementById('reponse');
// « Leroy-Merlin » et « leroy merlin » se valent.
const simple = (s) => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
function el(balise, classe, ...enfants) { const e = document.createElement(balise); if (classe) e.className = classe; e.append(...enfants); return e; }
function lien(texte, url) { const a = el('a', '', texte); if (!/^[a-z]+:/i.test(url) || /^https:/.test(url)) a.href = url; return a; }
const jour = (s) => { const [a, m, j] = s.split('-').map(Number); return new Date(a, m - 1, j).toLocaleDateString(LOC, { day: 'numeric', month: 'long', year: 'numeric' }); };
let incidents = [], conseils = [], dpo = { noms: {} };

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
    if (i.organisme && !/^Une? /.test(i.organisme)) li.append(bouton(i));
    ul.append(li);
  }
  b.append(ul);
  if (liste.length > 15) b.append(el('p', '', t(`Et ${liste.length - 15} autres dans le `, `And ${liste.length - 15} more in the `), lien(t('registre', 'register'), 'registre.html'), '.'));
  const types = new Set(liste.flatMap((i) => i.donnees || [])), avis = el('ul', 'conseils');
  for (const c of conseils) if (!c.pour.length || c.pour.some((p) => types.has(p))) avis.append(el('li', '', EN ? c.en : c.fr, ' ', lien(EN ? c.nom_en : c.nom_fr, c.lien)));
  b.append(el('h3', '', t('Que faire', 'What to do')), avis);
  return b;
}

// ---------- Le courrier ----------
// Il est en français dans les deux langues : il s'adresse à un organisme français.
function texte(i, nom, repere) {
  const d = new Date(i.date + 'T12:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
  const via = i.via ? `, par l'intermédiaire d'un prestataire (${i.via})` : '';
  return `Madame, Monsieur,

Je suis client ou usager de votre organisme : ${i.organisme}.

Selon des informations publiées le ${d}, des données que vous détenez ${i.statut === 'Confirmé' ? 'ont été' : 'auraient été'} touchées par un incident de sécurité${via}.

En application des articles 12, 15 et 34 du règlement général sur la protection des données (RGPD), je vous demande de m'indiquer :

- si vous détenez des données à mon sujet et, si oui, de m'en envoyer une copie ;
- si mes données font partie de cet incident et, si oui, lesquelles ;
- la date de l'incident et ses conséquences probables pour moi ;
- les mesures que vous avez prises, et celles que vous me conseillez de prendre.

Pour me retrouver dans vos fichiers :
- nom et prénom : ${nom || '[à compléter]'}
- adresse e-mail ou numéro de client : ${repere || '[à compléter]'}

Je vous remercie de me répondre dans le délai d'un mois prévu par l'article 12 du RGPD. Sans réponse de votre part, je pourrai saisir la CNIL.

Je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées.

${nom || '[à compléter]'}`;
}

function bouton(i) {
  const b = el('button', 'ecrire', t('Lui écrire', 'Write to them'));
  b.type = 'button'; b.setAttribute('aria-expanded', 'false');
  b.setAttribute('aria-label', t('Écrire à ', 'Write to ') + i.organisme);
  b.addEventListener('click', () => {
    const ouvert = b.nextElementSibling;
    if (ouvert) ouvert.remove(); else b.after(courrier(i));
    b.setAttribute('aria-expanded', String(!ouvert));
  });
  return b;
}

function champTexte(nom, auto) { const e = el('input'); e.type = 'text'; e.autocomplete = auto; e.maxLength = 120; return [el('label', '', nom, e), e]; }

function courrier(i) {
  const c = dpo.noms[i.organisme], p = el('div', 'courrier', el('h3', '', t('Demander à ', 'Ask ') + i.organisme + t(' si vos données en font partie', ' whether your data is included')));
  if (c) {
    const ou = el('p', '', t('Contact déclaré à la CNIL par ', 'Contact declared to the CNIL by '), el('strong', '', c.nom), c.ville ? `, ${c.ville}` : '', t(' : ', ': '));
    if (c.mail) { const a = el('a', '', c.mail); a.href = 'mailto:' + c.mail; ou.append(a); }
    if (c.url) { const a = el('a', '', t('page de contact', 'contact page')); a.href = c.url; a.rel = 'noopener nofollow'; ou.append(c.mail ? t(' ou ', ' or ') : '', a); }
    p.append(ou, el('p', 'note', t('Vérifiez que c\'est bien l\'organisme que vous cherchez : le rapprochement est automatique.', 'Check that this is the organisation you mean: the match is automatic.')));
  } else {
    p.append(el('p', '', t('Nous n\'avons pas de contact sûr pour cet organisme. Cherchez « données personnelles » ou « politique de confidentialité » en bas de son site : l\'adresse doit y figurer.', 'We have no reliable contact for this organisation. Look for “données personnelles” or “politique de confidentialité” at the bottom of its website: the address must be there.')));
  }
  if (i.via) p.append(el('p', 'note', t('Écrivez à l\'organisme dont vous êtes client, pas à son prestataire : c\'est à lui de vous répondre.', 'Write to the organisation you deal with, not its supplier: it is the one that must answer you.')));
  const [ln, nom] = champTexte(t('Votre nom (facultatif)', 'Your name (optional)'), 'name'), [lr, repere] = champTexte(t('L\'adresse e-mail ou le numéro de client que cet organisme connaît (facultatif)', 'The email address or customer number this organisation knows (optional)'), 'email');
  const zone = el('textarea'); zone.lang = 'fr'; zone.spellcheck = false;
  const ecrire = () => { zone.value = texte(i, nom.value.trim(), repere.value.trim()); };
  nom.addEventListener('input', ecrire); repere.addEventListener('input', ecrire); ecrire();
  const copier = el('button', 'bouton', t('Copier le courrier', 'Copy the letter')); copier.type = 'button';
  copier.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(zone.value); } catch { zone.select(); document.execCommand('copy'); }
    copier.textContent = t('Copié', 'Copied'); setTimeout(() => { copier.textContent = t('Copier le courrier', 'Copy the letter'); }, 2000);
  });
  const ouvrir = el('button', 'bouton', t('Ouvrir dans ma messagerie', 'Open in my email app')); ouvrir.type = 'button';
  ouvrir.addEventListener('click', () => {
    location.href = `mailto:${c?.mail || ''}?subject=${encodeURIComponent('Demande d\'accès à mes données après un incident de sécurité')}&body=${encodeURIComponent(zone.value.replace(/\n/g, '\r\n'))}`;
  });
  p.append(ln, lr, el('label', '', t('Le courrier, que vous pouvez modifier', 'The letter, in French, which you can edit'), zone), el('div', 'gestes', copier, ouvrir),
    el('p', 'note', t('Ce que vous tapez ici reste dans votre navigateur. N\'envoyez pas de copie de pièce d\'identité, sauf si l\'organisme la demande et explique pourquoi. Ce modèle n\'est pas un conseil juridique.', 'What you type here stays in your browser. Do not send a copy of your ID unless the organisation asks for it and explains why. This template is not legal advice.')),
    el('p', 'note', t('Pas de réponse après un mois ? ', 'No answer after a month? '), lien(t('Adresser une plainte à la CNIL', 'File a complaint with the CNIL (in French)'), 'https://www.cnil.fr/fr/adresser-une-plainte'), '. ',
      t('La CNIL propose aussi ', 'The CNIL also offers '), lien(t('son propre modèle de courrier', 'its own template letter (in French)'), 'https://www.cnil.fr/fr/modele/courrier/exercer-son-droit-dacces'), '.'),
    el('p', 'note', t('Si votre messagerie coupe le message, utilisez « Copier le courrier ».', 'If your email app cuts the message short, use “Copy the letter”.')));
  return p;
}

// Un nom reçu de l'accueil ou d'une page d'incident. Un nom complet peut contenir une virgule : on ne le coupe pas.
function recu() {
  const m = location.hash.match(/^#nom=(.+)$/);
  if (!m) return;
  let v; try { v = decodeURIComponent(m[1]).slice(0, 300); } catch { return; }
  champ.value = incidents.some((i) => i.organisme === v) ? v.replace(/[,;]/g, ' ') : v;
}

function chercher() {
  const noms = [...new Set(champ.value.split(/[,;]/).map((x) => x.trim()).filter((x) => simple(x).length > 1))].slice(0, 10);
  reponse.replaceChildren(...noms.map(bloc));
}

let attente;
champ.addEventListener('input', () => { clearTimeout(attente); attente = setTimeout(chercher, 250); });
Promise.all([fetch(BASE + 'data/registre.json', { cache: 'no-cache' }).then((r) => r.json()), fetch(BASE + 'conseils.json').then((r) => r.json()),
  fetch(BASE + 'data/dpo.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : dpo)).catch(() => dpo)]).then(([d, c, contacts]) => {
  incidents = d.incidents.map((i) => ({ ...i, nom: simple(i.organisme || i.lieu), tiers: simple(i.via) })); conseils = c.conseils; if (contacts?.noms) dpo = contacts;
  recu(); chercher(); addEventListener('hashchange', () => { recu(); chercher(); });
}).catch(() => { reponse.textContent = t('Le registre ne se charge pas. Réessayez dans quelques minutes.', 'The register failed to load. Try again in a few minutes.'); });
