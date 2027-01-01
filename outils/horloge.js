// Horloge du site, installée sur Cloudflare (programme « veille-cyber-horloge »).
// Le calendrier de GitHub peut tarder : ce programme demande à GitHub de lancer la collecte à l'heure.
// Déclencheur Cron : 13,43 * * * *
// Secret CLE_GITHUB : clé limitée à ce dépôt, avec le seul droit « Actions : lecture et écriture ».
const ADRESSE = "https://api.github.com/repos/Ludm59017438/veille-cyber-france/actions/workflows/mise-a-jour.yml/dispatches";

export default {
  async scheduled(evenement, env) {
    const reponse = await fetch(ADRESSE, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.CLE_GITHUB}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "veille-cyber-horloge",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    if (!reponse.ok) throw new Error(`GitHub a refusé le lancement : ${reponse.status}`);
  },
  // Rien à voir sur l'adresse publique du programme.
  async fetch() {
    return new Response("Rien ici", { status: 404 });
  },
};
