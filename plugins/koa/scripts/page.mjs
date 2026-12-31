#!/usr/bin/env node
/**
 * Ce qu'une page fait vivre à qui l'ouvre, mesuré au navigateur, pour une revue de service (`koa:revue`).
 *
 *   node page.mjs <url> --nom accueil [--vers mesures.json] [--captures dossier] [--passages 5] [--session etat.json]
 *
 * Deux visiteurs : un téléphone (390 px, processeur ralenti quatre fois, réseau mobile lent) et un ordinateur (1366 px, sans frein).
 * Playwright n'est pas installé par ce script : il le prend dans le projet, ou dans le dossier que nomme REVUE_OUTILS.
 * `--session` est un état de session Playwright (`storageState`), pour une page qui demande une connexion.
 */
import { createRequire } from 'node:module';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { lookup } from 'node:dns/promises';

const args = process.argv.slice(2);
const option = (nom, defaut) => { const i = args.indexOf(`--${nom}`); return i < 0 ? defaut : args[i + 1]; };
const url = args[0];
if (!url || !/^https?:\/\//.test(url)) { console.error('usage : page.mjs <url> --nom <nom> [--vers f] [--captures d]'); process.exit(2); }
const nom = option('nom', 'page');
const vers = option('vers');
const captures = option('captures');
const passages = Math.min(9, Math.max(1, Number(option('passages', 5))));
const session = option('session');

function trouver(paquet) {
  for (const base of [process.env.REVUE_OUTILS, process.cwd()].filter(Boolean)) {
    try { return createRequire(join(resolve(base), 'x.js')).resolve(paquet); } catch { /* le dossier suivant */ }
  }
  return null;
}
const charger = async (chemin) => { const m = await import('file://' + chemin.replace(/\\/g, '/')); return m.default ?? m; };

const chemin = trouver('playwright') ?? trouver('playwright-core') ?? trouver('@playwright/test');
if (!chemin) {
  console.error('pas mesuré : Playwright introuvable. Dans un dossier jetable : `npm i playwright-core axe-core`, puis REVUE_OUTILS=<ce dossier>.');
  process.exit(3);
}
const { chromium } = await charger(chemin);
const axe = trouver('axe-core');

/**
 * La résolution de nom est celle du poste qui mesure, pas du service : au premier essai réel, Chrome y perdait une seconde à chaque
 * ouverture quand le DNS répondait en 20 ms, et la revue l'aurait reprochée au site. Le nom est donc résolu ici, une fois.
 */
async function sansResolution() {
  const { hostname } = new URL(url);
  if (/^(localhost|[\d.]+|\[.*\])$/.test(hostname)) return [];
  try { const { address } = await lookup(hostname, { family: 4 }); return [`--host-resolver-rules=MAP ${hostname} ${address}`]; } catch { return []; }
}
const resolution = await sansResolution();

async function navigateur() {
  const essais = [{}, { channel: 'chrome' }, { channel: 'msedge' }, { channel: 'chromium' }];
  let derniere;
  for (const e of essais) { try { return await chromium.launch({ headless: true, args: resolution, ...e }); } catch (x) { derniere = x; } }
  console.error(`pas mesuré : aucun navigateur ne démarre (${String(derniere).split('\n')[0]})`);
  process.exit(3);
}

const VISITEURS = [
  { cle: 'téléphone', fichier: 'telephone', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, frein: true },
  { cle: 'ordinateur', fichier: 'ordinateur', viewport: { width: 1366, height: 768 }, isMobile: false, hasTouch: false, frein: false },
];

/** Posé avant la page : un observateur ajouté après le chargement manquerait les premières entrées. */
function observer() {
  const r = (window.__revue = { fcp: 0, titre: 0, lcp: 0, lcpQuoi: '', cls: 0, blocage: 0, taches: [] });
  const suivre = (type, f) => { try { new PerformanceObserver((l) => l.getEntries().forEach(f)).observe({ type, buffered: true }); } catch { /* type inconnu */ } };
  suivre('paint', (e) => { if (e.name === 'first-contentful-paint') r.fcp = e.startTime; });
  suivre('largest-contentful-paint', (e) => { r.lcp = e.startTime; r.lcpQuoi = e.element ? e.element.tagName.toLowerCase() : ''; });
  // CLS se compte par fenêtre : sauts à moins d'une seconde l'un de l'autre, cinq secondes au plus ; la pire fenêtre fait la note.
  let fenetre = 0, debut = 0, fin = 0;
  suivre('layout-shift', (e) => {
    if (e.hadRecentInput) return;
    if (e.startTime - fin > 1000 || e.startTime - debut > 5000) { fenetre = 0; debut = e.startTime; }
    fenetre += e.value; fin = e.startTime; r.cls = Math.max(r.cls, fenetre);
  });
  // Un contenu en fondu fausse FCP et LCP : l'instant où le titre entre dans la page, lui, ne dépend pas de l'opacité.
  const guetter = new MutationObserver(() => { if (document.querySelector('h1')) { r.titre = performance.now(); guetter.disconnect(); } });
  guetter.observe(document, { childList: true, subtree: true });
  suivre('longtask', (e) => { r.blocage += Math.max(0, e.duration - 50); });
}

function inspecter() {
  const visible = (e) => { const b = e.getBoundingClientRect(); const s = getComputedStyle(e); return b.width > 1 && b.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[aria-hidden="true"]'); };
  const dire = (e) => e.tagName.toLowerCase() + (e.id ? `#${e.id}` : typeof e.className === 'string' && e.className ? `.${e.className.trim().split(/\s+/)[0]}` : '');
  const montrer = (e) => { const t = (e.getAttribute('aria-label') || e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 24); return dire(e) + (t ? ` « ${t} »` : ''); };
  const nomme = (e) => !!(e.getAttribute('aria-label')?.trim() || e.getAttribute('title')?.trim() || e.textContent?.trim() || e.querySelector('img[alt]:not([alt=""]), svg title')
    || (e.getAttribute('aria-labelledby') || '').split(/\s+/).some((i) => i && document.getElementById(i)?.textContent.trim()));
  const tous = (s) => [...document.querySelectorAll(s)].filter(visible);
  const champs = tous('input:not([type=hidden]):not([type=submit]):not([type=button]), select, textarea');
  const niveaux = tous('h1,h2,h3,h4,h5,h6').map((h) => Number(h.tagName[1]));
  // Un lien pris dans une phrase est exempté de la taille minimale (WCAG 2.5.8).
  const dansPhrase = (e) => e.tagName === 'A' && getComputedStyle(e).display === 'inline' && !!e.parentElement
    && e.parentElement.textContent.trim().length > e.textContent.trim().length + 10;
  const cibles = tous('a[href], button, input:not([type=hidden]), select, [role=button]').filter((e) => { const b = e.getBoundingClientRect(); return (b.width < 24 || b.height < 24) && !dansPhrase(e); });
  const large = document.documentElement.clientWidth;
  const deborde = document.documentElement.scrollWidth > large + 1;
  const liste = (l) => [...new Set(l.map(dire))].slice(0, 6).join(', ');
  const images = tous('img').filter((i) => !i.hasAttribute('alt'));
  const muets = tous('button, a[href], [role=button]').filter((e) => !nomme(e));
  const sansEtiquette = champs.filter((c) => !(c.labels?.length || c.getAttribute('aria-label') || c.getAttribute('aria-labelledby') || c.title));
  return {
    langue: document.documentElement.lang, titre: document.title.trim(), h1: niveaux.filter((n) => n === 1).length,
    sauts: niveaux.filter((n, i) => i && n > niveaux[i - 1] + 1).length,
    images: [images.length, liste(images)], muets: [muets.length, liste(muets)], sansEtiquette: [sansEtiquette.length, liste(sansEtiquette)],
    cibles: [cibles.length, [...new Set(cibles.map(montrer))].slice(0, 6).join(', ')],
    deborde: [deborde ? document.documentElement.scrollWidth - large : 0, deborde ? liste(tous('body *').filter((e) => e.getBoundingClientRect().right > large + 1)) : ''],
  };
}

const mediane = (l) => [...l].sort((a, b) => a - b)[Math.floor((l.length - 1) / 2)];
const etat = (v, bon, mauvais) => (v === null ? 'pas mesuré' : v <= bon ? 'bon' : v > mauvais ? 'mauvais' : 'moyen');
const mesures = [];
// L'étendue des passages dit ce que vaut un écart : deux relevés dont les étendues se recouvrent ne prouvent aucun changement.
const ajouter = (n, valeur, unite, bon, mauvais, note, etendue) => mesures.push({
  ...(etendue ? { etendue } : {}),
  nom: `page / ${nom} / ${n}`, valeur, unite, ...(bon === undefined ? {} : { seuil: bon, etat: etat(valeur, bon, mauvais) }), ...(note ? { note } : {}),
});
const sansParametres = (u) => u.split(/[?#]/)[0];

const nav = await navigateur();
let code = 0;
for (const v of VISITEURS) {
  const releves = [];
  let vu, violations;
  const erreurs = new Set(), rates = new Set();
  try {
    for (let i = 0; i < passages; i++) {
      // Un contexte neuf par passage : cache froid, comme une première visite.
      const contexte = await nav.newContext({ viewport: v.viewport, isMobile: v.isMobile, hasTouch: v.hasTouch, ...(session ? { storageState: session } : {}) });
      const page = await contexte.newPage();
      page.setDefaultTimeout(60000);
      await page.addInitScript(observer);
      page.on('console', (m) => m.type() === 'error' && erreurs.add(sansParametres(m.text()).slice(0, 160)));
      page.on('pageerror', (e) => erreurs.add(String(e.message).slice(0, 160)));
      page.on('response', (r) => r.status() >= 400 && rates.add(`${r.status()} ${sansParametres(r.url())}`));
      page.on('requestfailed', (r) => rates.add(`échec ${sansParametres(r.url())}`));
      const cdp = await contexte.newCDPSession(page);
      await cdp.send('Network.enable');
      let octets = 0, requetes = 0;
      const poids = {}, types = {}, adresses = {}, images = [];
      cdp.on('Network.responseReceived', (e) => { types[e.requestId] = e.type; adresses[e.requestId] = e.response.url; });
      cdp.on('Network.requestWillBeSent', () => { requetes++; });
      cdp.on('Network.loadingFinished', (e) => { octets += e.encodedDataLength; const t = types[e.requestId] ?? 'Other'; poids[t] = (poids[t] ?? 0) + e.encodedDataLength; if (t === 'Image') images.push([e.encodedDataLength, adresses[e.requestId]]); });
      if (v.frein) {
        await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
        await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8 });
      }
      const reponse = await page.goto(url, { waitUntil: 'load' });
      if (!reponse || reponse.status() >= 400) throw new Error(`la page répond ${reponse?.status()}`);
      await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {});
      await page.waitForTimeout(500);
      releves.push({ ...(await page.evaluate(() => ({ ...window.__revue, octet: performance.getEntriesByType('navigation')[0].responseStart }))), octets, requetes, poids });
      if (i === passages - 1) {
        vu = await page.evaluate(inspecter);
        if (captures) {
          mkdirSync(captures, { recursive: true });
          await page.screenshot({ path: join(captures, `${nom}-${v.fichier}-premier-ecran.png`) });
          // Une image différée n'est demandée qu'au défilement : sans ce tour, la capture montre des trous que personne ne voit.
          await page.evaluate(async () => {
            for (let y = 0; y < document.documentElement.scrollHeight; y += innerHeight) { scrollTo(0, y); await new Promise((f) => setTimeout(f, 120)); }
            scrollTo(0, 0);
          });
          await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
          await page.screenshot({ path: join(captures, `${nom}-${v.fichier}.png`), fullPage: true });
        }
        if (images.length) {
          const [octetsImage, adresse] = images.sort((a, b) => b[0] - a[0])[0];
          // Le poids vient du protocole : d'une image servie par un autre site, la page elle-même ne lit que 0.
          const taille = await page.evaluate((u) => { const i = [...document.images].find((x) => x.currentSrc === u); return i ? `, ${i.naturalWidth} × ${i.naturalHeight} affichée en ${i.clientWidth} × ${i.clientHeight}` : ''; }, adresse);
          vu.image = { ko: Math.round(octetsImage / 1024), quoi: sansParametres(adresse).split('/').pop().slice(0, 60) + taille };
        }
        if (axe) {
          // Évalué par le protocole, pas par une balise : une politique de contenu stricte refuserait la balise.
          await page.evaluate(readFileSync(axe, 'utf8') + ';undefined');
          violations = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] }))
            .violations.map((x) => `${x.id} × ${x.nodes.length}`));
        }
      }
      await contexte.close();
    }
  } catch (e) {
    ajouter(`${v.cle} / LCP`, null, 'ms', 2500, 4000, `pas mesuré : ${String(e.message).split('\n')[0]}`);
    code = 3;
    continue;
  }
  const med = (f) => mediane(releves.map(f));
  const de = (f) => { const l = releves.map((x) => Math.round(f(x))); return [Math.min(...l), Math.max(...l)]; };
  ajouter(`${v.cle} / premier octet`, Math.round(med((r) => r.octet)), 'ms', undefined, undefined, 'connexion comprise, nom exclu', de((r) => r.octet));
  const freins = v.frein ? 'processeur ÷ 4, réseau 1,6 Mbit/s et 150 ms' : 'sans frein';
  const lcp = Math.round(med((r) => r.lcp));
  const fcp = Math.round(med((r) => r.fcp));
  ajouter(`${v.cle} / premier affichage (FCP)`, fcp || null, 'ms', 1800, 3000, `laboratoire, ${freins}, médiane de ${passages}`, de((r) => r.fcp));
  ajouter(`${v.cle} / titre dans la page`, Math.round(med((r) => r.titre)) || null, 'ms', undefined, undefined, '', de((r) => r.titre));
  ajouter(`${v.cle} / LCP`, lcp || null, 'ms', 2500, 4000, lcp ? `laboratoire, ${freins}, médiane de ${passages} ; élément : ${releves.at(-1).lcpQuoi || '?'}` : 'aucun rapporté : le contenu apparaît sans doute en fondu, juger sur le FCP et la capture', lcp ? de((r) => r.lcp) : undefined);
  ajouter(`${v.cle} / CLS`, Number(med((r) => r.cls).toFixed(3)), '', 0.1, 0.25);
  ajouter(`${v.cle} / blocage au chargement`, Math.round(med((r) => r.blocage)), 'ms', 200, 600);
  const detail = Object.entries(releves.at(-1).poids).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([t, o]) => `${t} ${Math.round(o / 1024)}`).join(', ');
  ajouter(`${v.cle} / poids transféré`, Math.round(med((r) => r.octets) / 1024), 'Ko', undefined, undefined, detail);
  if (vu.image) ajouter(`${v.cle} / image la plus lourde`, vu.image.ko, 'Ko', 200, 500, vu.image.quoi);
  ajouter(`${v.cle} / requêtes`, med((r) => r.requetes), '');
  ajouter(`${v.cle} / débordement horizontal`, vu.deborde[0], 'px', 0, 0, vu.deborde[1]);
  ajouter(`${v.cle} / cibles de moins de 24 px`, vu.cibles[0], '', 0, 3, vu.cibles[1]);
  ajouter(`${v.cle} / erreurs de console`, erreurs.size, '', 0, 0, [...erreurs].slice(0, 3).join(' | '));
  ajouter(`${v.cle} / requêtes en échec`, rates.size, '', 0, 0, [...rates].slice(0, 3).join(' | '));
  ajouter(`${v.cle} / violations axe`, violations ? violations.length : null, '', 0, 2, violations ? violations.join(', ') : 'axe-core introuvable : contrastes non vérifiés');
  if (v.cle === 'ordinateur') {
    ajouter('images sans alternative', vu.images[0], '', 0, 0, vu.images[1]);
    ajouter('boutons et liens sans nom', vu.muets[0], '', 0, 0, vu.muets[1]);
    ajouter('champs sans étiquette', vu.sansEtiquette[0], '', 0, 0, vu.sansEtiquette[1]);
    const structure = [!vu.langue && 'langue absente', !vu.titre && 'titre absent', vu.h1 !== 1 && `${vu.h1} titre(s) de niveau 1`, vu.sauts && `${vu.sauts} saut(s) de niveau`].filter(Boolean);
    ajouter('défauts de structure', structure.length, '', 0, 1, structure.join(', '));
  }
}
await nav.close();

if (vers) {
  const contenu = existsSync(vers) ? JSON.parse(readFileSync(vers, 'utf8')) : { mesures: [] };
  const neufs = new Set(mesures.map((m) => m.nom));
  contenu.mesures = [...(contenu.mesures ?? []).filter((m) => !neufs.has(m.nom)), ...mesures];
  contenu.date = new Date().toISOString();
  writeFileSync(vers, JSON.stringify(contenu, null, 2) + '\n');
}
for (const m of mesures) console.log(`${(m.etat ?? '').padEnd(11)} ${m.nom} : ${m.valeur === null ? '—' : `${m.valeur} ${m.unite}`.trim()}${m.etendue ? ` [${m.etendue.join(' à ')}]` : ''}${m.note ? `  (${m.note})` : ''}`);
process.exit(code);
