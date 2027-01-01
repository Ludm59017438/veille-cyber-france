// Sur GitHub Pages (pseudo.github.io/depot), le lien de signalement se déduit de l'adresse du site.
const m = location.hostname.match(/^([\w-]+)\.github\.io$/), depot = location.pathname.split('/')[1];
if (m && depot) document.getElementById('lien-erreur').href = `https://github.com/${m[1]}/${depot}/issues/new`;
// Le numéro de version, avec un lien vers le détail des nouveautés.
fetch(BASE + 'data/etat.json', { cache: 'no-cache' }).then((r) => r.json()).then((e) => {
  if (!m || !depot || !/^\d+\.\d+\.\d+$/.test(e.version || '')) return;
  const p = document.getElementById('version'), a = document.createElement('a');
  a.href = `https://github.com/${m[1]}/${depot}/releases`; a.textContent = t('voir les nouveautés', 'see what changed (in French)');
  p.append(`Version ${e.version}, `, a, '.'); p.hidden = false;
}).catch(() => { /* hors ligne */ });
