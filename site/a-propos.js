// Sur GitHub Pages (pseudo.github.io/depot), le lien de signalement se déduit de l'adresse du site.
const m = location.hostname.match(/^([\w-]+)\.github\.io$/), depot = location.pathname.split('/')[1];
if (m && depot) document.getElementById('lien-erreur').href = `https://github.com/${m[1]}/${depot}/issues/new`;
