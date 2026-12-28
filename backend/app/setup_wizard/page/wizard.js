"use strict";
/* The installer's wizard (see ../server.py for how it is served and why it
   never sends the setup code). Plain JavaScript, no build step: this page
   has to work before anything is installed. */

// ---- texts ----

const TEXT = {
  en: {
    title: "DocuWaves setup",
    "step.server": "Your server", "step.address": "Address", "step.content": "Content",
    "step.care": "Backups and updates", "step.review": "Install",
    next: "Continue", back: "Back", copy: "Copy", copied: "Copied", recommended: "Recommended",
    "code.title": "Enter the setup code",
    "code.lead": "The installer printed it in the terminal, together with the link to this page.",
    "code.label": "Setup code", "code.wrong": "That is not the code from the terminal.",
    "server.title": "Let's set up DocuWaves",
    "server.lead": "A few questions, then DocuWaves installs itself. Your server is ready:",
    "server.system": "System", "server.docker": "Docker", "server.memory": "Memory", "server.disk": "Free disk space",
    "server.ports": "Web ports 80 and 443", "server.portsFree": "Free",
    "server.portsBusy": "In use: {ports}. DocuWaves can run behind the web server that is already here.",
    "server.memoryLow": "This server has little memory. DocuWaves runs from about 512 MB; other programs here may need some too.",
    "server.diskLow": "Less than 2 GB of disk space are free. Make some room before you continue.",
    "address.title": "Where will your docs live?",
    "address.lead": "This is the address your readers type in. You can change it later.",
    "address.domain": "On my own domain", "address.domainText": "With HTTPS. The certificate is fetched and renewed automatically.",
    "address.http": "Without a domain for now", "address.httpText": "At this server's IP address, without encryption. Good for trying it out.",
    "address.proxy": "Behind my existing web server", "address.proxyText": "nginx, Apache, Caddy or a control panel forwards to DocuWaves. You get the settings at the end.",
    "address.portsBusy": "Not possible: another web server uses port {ports}.",
    "address.label": "Domain", "address.labelOptional": "Domain readers will use (optional)", "address.check": "Check",
    "address.checking": "Checking {domain} …",
    "address.ok": "{domain} points at this server.", "address.okReach": "{domain} leads to this server. All set.",
    "address.none": "{domain} has no DNS entry yet.",
    "address.noneHow": "Create an A record for {domain} with the value {ip} at your domain provider, then check again. You can also continue: the certificate arrives as soon as the entry works.",
    "address.other": "{domain} also points somewhere else: {ips}",
    "address.otherHow": "Every A and AAAA record must lead to this server ({ip}), otherwise there is no certificate. Behind a service such as Cloudflare this can be right; then continue.",
    "address.httpWarn": "Your password will travel unencrypted. Before real use, add a domain with: docuwaves domain docs.example.com",
    "content.title": "Keep a copy of your content?",
    "content.lead": "DocuWaves stores every page as a file in a Git repository on this server. It can also push each change to GitHub, GitLab or another Git service.",
    "content.local": "Only on this server", "content.localText": "Nothing to set up. You can add a remote later.",
    "content.forgejo": "Also in my own Git server", "content.forgejoText": "Installs Forgejo on this server and connects it: browse files, see every change, work on them with others. No account anywhere needed.",
    "content.gitLabel": "Domain for Forgejo", "content.gitLabelOptional": "Domain for Forgejo (optional)",
    "content.gitHint": "A second name that leads to this server, next to the one for your docs.",
    "content.gitPort": "Forgejo will be at this server's IP address on port 3000. Open that port in your provider's firewall.",
    "content.forgejoSame": "It is on the same server, so it does not replace a backup elsewhere.",
    "content.forgejoMemory": "This server has less than 1 GB of memory. That is tight for DocuWaves and Forgejo together.",
    "content.remote": "Also push to GitHub, GitLab or another service", "content.remoteText": "A second copy elsewhere. Create an empty repository first, private if your docs are.",
    "content.label": "Address of the repository", "content.makeKey": "Create key",
    "content.how1": "Copy this key. It gives DocuWaves access to this one repository only.",
    "content.how2": "Add it to the repository as a deploy key, with write access.",
    "content.openKeyPage": "Open the key page", "content.how3": "Test the connection.",
    "content.test": "Test connection", "content.testing": "Testing …",
    "content.ok": "The connection works, and DocuWaves may write.",
    "content.okFull": "The connection works. The repository already has content; DocuWaves will use it.",
    "content.needTest": "Test the connection before you continue.",
    "repo.key_refused": "The Git service does not accept the key yet. Was it saved in the repository?",
    "repo.not_found": "The repository was not found, or the key was not added to it.",
    "repo.read_only": "The key may read but not write. Allow write access for it.",
    "repo.unreachable": "The Git service cannot be reached from this server.",
    "care.title": "Backups and updates", "care.lead": "Both can be changed at any time with the docuwaves command.",
    "care.backup": "Back up every night", "care.backupText": "Around 03:30, on this server. The last 7 are kept.",
    "care.noTimer": "This system has no systemd, so nightly backups are not available. Run docuwaves backup yourself.",
    "care.channel": "Which version?", "care.stable": "Stable", "care.stableText": "Released versions.",
    "care.latest": "Latest", "care.latestText": "New features right after they are finished. Can have rough edges.",
    "care.updateNote": "Updates only happen when you run docuwaves update. It makes a backup first and goes back if something fails.",
    "review.title": "Ready to install", "review.lead": "Check your choices. The installation takes a few minutes.",
    "review.address": "Address", "review.httpOnly": "The server's IP address, without HTTPS", "review.proxy": "Behind your web server",
    "review.content": "Content", "review.local": "On this server only", "review.forgejo": "On this server, with Forgejo", "review.backup": "Nightly backup", "review.on": "On", "review.off": "Off",
    "review.channel": "Version", "review.install": "Install now", "review.uncheckedDomain": "The domain does not lead here yet. The site opens once its DNS entry works.",
    "run.title": "Installing DocuWaves", "run.lead": "You can leave this page open and watch, or come back later.",
    "run.image": "Download", "run.files": "Save settings", "run.forgejo": "Set up Forgejo", "run.start": "Start DocuWaves", "run.open": "Open the address",
    "run.failed": "The installation stopped", "run.failedHow": "The terminal shows the details. Once that is fixed, start the installer again there.",
    "run.slow": "The address does not answer yet",
    "run.slowDomain": "Check that {domain} leads to this server and that ports 80 and 443 are open in your provider's firewall. This page keeps trying.",
    "run.slowHttp": "Check that port 80 is open in your provider's firewall. This page keeps trying.",
    "run.openAnyway": "Open it anyway",
    "done.title": "DocuWaves is running", "done.lead": "One thing is left: your administrator account. The setup code is filled in for you.",
    "done.open": "Create my account",
    "done.forgejo": "Forgejo is ready, too", "done.forgejoHow": "Its account is docuwaves; the password is in the terminal, where the installer has finished.",
    "done.forgejoProxy": "Forgejo listens on {listen}. Forward its domain there in the same way. Its account is docuwaves; the password is in the terminal.",
    "done.forgejoFailed": "Forgejo could not be set up", "done.forgejoFailedHow": "DocuWaves works without it. The terminal shows the reason. Try again there with: docuwaves forgejo install {domain}",
    "proxy.title": "DocuWaves is running. Now connect your web server",
    "proxy.lead": "DocuWaves listens on {listen}. Let your web server forward to it:",
    "proxy.after": "Then open the address and create your account.", "proxy.noDomain": "Then open /admin#setup={code} at the address you chose.",
    "error.domain_invalid": "That does not look like a domain. Example: docs.example.com",
    "error.git_domain_same": "Your docs already use this name. Forgejo needs one of its own, for example git.example.com",
    "error.repo_invalid": "That does not look like a repository. Example: https://github.com/name/docs",
    "error.already_started": "The installation is already running.",
    "error.lost": "The connection to the installer is gone. Is it still running in the terminal?",
    "error.other": "That did not work. Please try again.",
  },
  de: {
    title: "DocuWaves einrichten",
    "step.server": "Dein Server", "step.address": "Adresse", "step.content": "Inhalte",
    "step.care": "Backups und Updates", "step.review": "Installieren",
    next: "Weiter", back: "Zurück", copy: "Kopieren", copied: "Kopiert", recommended: "Empfohlen",
    "code.title": "Einrichtungscode eingeben",
    "code.lead": "Der Installer hat ihn im Terminal angezeigt, zusammen mit dem Link zu dieser Seite.",
    "code.label": "Einrichtungscode", "code.wrong": "Das ist nicht der Code aus dem Terminal.",
    "server.title": "DocuWaves einrichten",
    "server.lead": "Ein paar Fragen, dann installiert sich DocuWaves von selbst. Dein Server ist bereit:",
    "server.system": "System", "server.docker": "Docker", "server.memory": "Arbeitsspeicher", "server.disk": "Freier Speicherplatz",
    "server.ports": "Web-Ports 80 und 443", "server.portsFree": "Frei",
    "server.portsBusy": "Belegt: {ports}. DocuWaves kann hinter dem vorhandenen Webserver laufen.",
    "server.memoryLow": "Dieser Server hat wenig Arbeitsspeicher. DocuWaves läuft ab etwa 512 MB, andere Programme brauchen eventuell auch welchen.",
    "server.diskLow": "Weniger als 2 GB Speicherplatz sind frei. Schaffe erst etwas Platz.",
    "address.title": "Wo soll deine Doku erreichbar sein?",
    "address.lead": "Das ist die Adresse, die deine Leser eingeben. Du kannst sie später ändern.",
    "address.domain": "Auf meiner eigenen Domain", "address.domainText": "Mit HTTPS. Das Zertifikat wird automatisch geholt und erneuert.",
    "address.http": "Erst einmal ohne Domain", "address.httpText": "Über die IP-Adresse des Servers, ohne Verschlüsselung. Gut zum Ausprobieren.",
    "address.proxy": "Hinter meinem vorhandenen Webserver", "address.proxyText": "nginx, Apache, Caddy oder ein Panel leitet an DocuWaves weiter. Die Einstellungen bekommst du am Ende.",
    "address.portsBusy": "Nicht möglich: Ein anderer Webserver belegt Port {ports}.",
    "address.label": "Domain", "address.labelOptional": "Domain für die Leser (optional)", "address.check": "Prüfen",
    "address.checking": "{domain} wird geprüft …",
    "address.ok": "{domain} zeigt auf diesen Server.", "address.okReach": "{domain} führt zu diesem Server. Alles bereit.",
    "address.none": "{domain} hat noch keinen DNS-Eintrag.",
    "address.noneHow": "Lege bei deinem Domain-Anbieter einen A-Eintrag für {domain} mit dem Wert {ip} an und prüfe erneut. Du kannst auch weitermachen: Das Zertifikat kommt, sobald der Eintrag funktioniert.",
    "address.other": "{domain} zeigt auch woandershin: {ips}",
    "address.otherHow": "Alle A- und AAAA-Einträge müssen zu diesem Server führen ({ip}), sonst gibt es kein Zertifikat. Hinter einem Dienst wie Cloudflare kann das richtig sein, dann mach einfach weiter.",
    "address.httpWarn": "Dein Passwort wird unverschlüsselt übertragen. Richte vor dem echten Einsatz eine Domain ein: docuwaves domain docs.example.com",
    "content.title": "Eine Kopie deiner Inhalte?",
    "content.lead": "DocuWaves speichert jede Seite als Datei in einem Git-Repository auf diesem Server. Jede Änderung kann zusätzlich zu GitHub, GitLab oder einem anderen Git-Dienst gehen.",
    "content.local": "Nur auf diesem Server", "content.localText": "Nichts einzurichten. Ein Git-Dienst lässt sich später ergänzen.",
    "content.forgejo": "Zusätzlich in meinem eigenen Git-Server", "content.forgejoText": "Installiert Forgejo auf diesem Server und verbindet es: Dateien ansehen, jede Änderung nachvollziehen, gemeinsam daran arbeiten. Du brauchst nirgends ein Konto.",
    "content.gitLabel": "Domain für Forgejo", "content.gitLabelOptional": "Domain für Forgejo (optional)",
    "content.gitHint": "Ein zweiter Name, der zu diesem Server führt, neben dem für deine Doku.",
    "content.gitPort": "Forgejo ist dann über die IP-Adresse dieses Servers auf Port 3000 erreichbar. Öffne den Port in der Firewall deines Anbieters.",
    "content.forgejoSame": "Es läuft auf demselben Server und ersetzt deshalb kein Backup an einem anderen Ort.",
    "content.forgejoMemory": "Dieser Server hat weniger als 1 GB Arbeitsspeicher. Das ist knapp für DocuWaves und Forgejo zusammen.",
    "content.remote": "Zusätzlich zu GitHub, GitLab oder einem anderen Dienst", "content.remoteText": "Eine zweite Kopie an einem anderen Ort. Lege vorher ein leeres Repository an, privat, wenn deine Doku privat ist.",
    "content.label": "Adresse des Repositorys", "content.makeKey": "Schlüssel erstellen",
    "content.how1": "Kopiere diesen Schlüssel. Er gibt DocuWaves nur Zugriff auf dieses eine Repository.",
    "content.how2": "Trage ihn im Repository als Deploy-Key ein, mit Schreibrecht.",
    "content.openKeyPage": "Schlüssel-Seite öffnen", "content.how3": "Teste die Verbindung.",
    "content.test": "Verbindung testen", "content.testing": "Wird getestet …",
    "content.ok": "Die Verbindung steht, DocuWaves darf schreiben.",
    "content.okFull": "Die Verbindung steht. Das Repository hat schon Inhalte, DocuWaves übernimmt sie.",
    "content.needTest": "Teste die Verbindung, bevor es weitergeht.",
    "repo.key_refused": "Der Git-Dienst nimmt den Schlüssel noch nicht an. Ist er im Repository gespeichert?",
    "repo.not_found": "Das Repository wurde nicht gefunden, oder der Schlüssel fehlt dort noch.",
    "repo.read_only": "Der Schlüssel darf lesen, aber nicht schreiben. Erlaube ihm das Schreiben.",
    "repo.unreachable": "Der Git-Dienst ist von diesem Server aus nicht erreichbar.",
    "care.title": "Backups und Updates", "care.lead": "Beides lässt sich jederzeit mit dem Befehl docuwaves ändern.",
    "care.backup": "Jede Nacht sichern", "care.backupText": "Gegen 03:30 Uhr, auf diesem Server. Die letzten 7 bleiben erhalten.",
    "care.noTimer": "Dieses System hat kein systemd, deshalb gibt es keine nächtlichen Backups. Starte docuwaves backup selbst.",
    "care.channel": "Welche Version?", "care.stable": "Stabil", "care.stableText": "Veröffentlichte Versionen.",
    "care.latest": "Neueste", "care.latestText": "Neue Funktionen, sobald sie fertig sind. Kann noch Ecken und Kanten haben.",
    "care.updateNote": "Updates kommen nur, wenn du docuwaves update ausführst. Vorher wird gesichert, und bei Problemen geht es zurück zur alten Version.",
    "review.title": "Bereit zur Installation", "review.lead": "Prüfe deine Auswahl. Die Installation dauert ein paar Minuten.",
    "review.address": "Adresse", "review.httpOnly": "IP-Adresse des Servers, ohne HTTPS", "review.proxy": "Hinter deinem Webserver",
    "review.content": "Inhalte", "review.local": "Nur auf diesem Server", "review.forgejo": "Auf diesem Server, mit Forgejo", "review.backup": "Nächtliches Backup", "review.on": "An", "review.off": "Aus",
    "review.channel": "Version", "review.install": "Jetzt installieren", "review.uncheckedDomain": "Die Domain führt noch nicht hierher. Die Seite öffnet sich, sobald der DNS-Eintrag funktioniert.",
    "run.title": "DocuWaves wird installiert", "run.lead": "Du kannst hier zusehen oder später zurückkommen.",
    "run.image": "Herunterladen", "run.files": "Einstellungen speichern", "run.forgejo": "Forgejo einrichten", "run.start": "DocuWaves starten", "run.open": "Adresse öffnen",
    "run.failed": "Die Installation wurde abgebrochen", "run.failedHow": "Im Terminal stehen die Details. Starte den Installer dort neu, sobald das behoben ist.",
    "run.slow": "Die Adresse antwortet noch nicht",
    "run.slowDomain": "Prüfe, ob {domain} zu diesem Server führt und ob die Ports 80 und 443 in der Firewall deines Anbieters offen sind. Diese Seite versucht es weiter.",
    "run.slowHttp": "Prüfe, ob Port 80 in der Firewall deines Anbieters offen ist. Diese Seite versucht es weiter.",
    "run.openAnyway": "Trotzdem öffnen",
    "done.title": "DocuWaves läuft", "done.lead": "Es fehlt nur noch dein Administrator-Konto. Der Einrichtungscode ist schon eingetragen.",
    "done.open": "Konto anlegen",
    "done.forgejo": "Forgejo ist auch bereit", "done.forgejoHow": "Das Konto heißt docuwaves. Das Passwort steht im Terminal, wo der Installer fertig ist.",
    "done.forgejoProxy": "Forgejo lauscht auf {listen}. Leite seine Domain genauso dorthin weiter. Das Konto heißt docuwaves, das Passwort steht im Terminal.",
    "done.forgejoFailed": "Forgejo konnte nicht eingerichtet werden", "done.forgejoFailedHow": "DocuWaves läuft auch ohne. Der Grund steht im Terminal. Versuche es dort noch einmal mit: docuwaves forgejo install {domain}",
    "proxy.title": "DocuWaves läuft. Verbinde jetzt deinen Webserver",
    "proxy.lead": "DocuWaves lauscht auf {listen}. Dein Webserver leitet dorthin weiter:",
    "proxy.after": "Öffne danach die Adresse und lege dein Konto an.", "proxy.noDomain": "Öffne danach /admin#setup={code} unter deiner Adresse.",
    "error.domain_invalid": "Das sieht nicht wie eine Domain aus. Beispiel: docs.example.com",
    "error.git_domain_same": "Diesen Namen nutzt schon deine Doku. Forgejo braucht einen eigenen, zum Beispiel git.example.com",
    "error.repo_invalid": "Das sieht nicht wie ein Repository aus. Beispiel: https://github.com/name/docs",
    "error.already_started": "Die Installation läuft bereits.",
    "error.lost": "Die Verbindung zum Installer ist weg. Läuft er noch im Terminal?",
    "error.other": "Das hat nicht geklappt. Bitte versuche es noch einmal.",
  },
};

let lang = (navigator.language || "en").toLowerCase().startsWith("de") ? "de" : "en";

function t(key, values = {}) {
  const text = TEXT[lang][key] ?? TEXT.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (whole, name) => values[name] ?? whole);
}

// ---- signing ----
// crypto.subtle only exists on https:// pages, which this one is not yet.

function sha256(bytes) {
  const K = sha256.K || (sha256.K = primes(64).map((p) => frac(Math.cbrt(p))));
  const h = primes(8).map((p) => frac(Math.sqrt(p)));
  const length = bytes.length;
  const padded = new Uint8Array(((length + 72) >> 6) << 6);
  padded.set(bytes);
  padded[length] = 0x80;
  const view = new DataView(padded.buffer);
  view.setUint32(padded.length - 8, Math.floor(length / 0x20000000));
  view.setUint32(padded.length - 4, length << 3);
  const w = new Uint32Array(64);
  const rotate = (x, n) => (x >>> n) | (x << (32 - n));
  for (let offset = 0; offset < padded.length; offset += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(offset + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = rotate(w[i - 15], 7) ^ rotate(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotate(w[i - 2], 17) ^ rotate(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    let [a, b, c, d, e, f, g, k] = h;
    for (let i = 0; i < 64; i++) {
      const s1 = rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25);
      const t1 = (k + s1 + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const s0 = rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22);
      const t2 = (s0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      k = g; g = f; f = e; e = (d + t1) | 0;
      d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    [a, b, c, d, e, f, g, k].forEach((value, i) => { h[i] = (h[i] + value) | 0; });
  }
  const out = new Uint8Array(32);
  h.forEach((value, i) => new DataView(out.buffer).setInt32(i * 4, value));
  return out;
}
function primes(count) {
  const found = [];
  for (let n = 2; found.length < count; n++) if (found.every((p) => n % p)) found.push(n);
  return found;
}
function frac(x) { return ((x - Math.floor(x)) * 0x100000000) | 0; }

const hex = (bytes) => Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");

function hmac(key, message) {
  const encoder = new TextEncoder();
  const block = new Uint8Array(64);
  const keyBytes = encoder.encode(key);
  block.set(keyBytes.length > 64 ? sha256(keyBytes) : keyBytes);
  const join = (pad, data) => {
    const out = new Uint8Array(64 + data.length);
    out.set(block.map((b) => b ^ pad));
    out.set(data, 64);
    return out;
  };
  return hex(sha256(join(0x5c, sha256(join(0x36, encoder.encode(message))))));
}

let code = "";

async function call(path, data = {}) {
  const body = JSON.stringify(data);
  const nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Nonce": nonce, "X-Signature": hmac(code, `${nonce}\n${path}\n${body}`) },
      body,
    });
  } catch {
    throw new Error("lost");
  }
  const answer = await response.json().catch(() => ({ error: "other" }));
  if (!response.ok) throw new Error(answer.error || "other");
  return answer;
}

function errorText(error) {
  return TEXT.en[`error.${error.message}`] ? t(`error.${error.message}`) : t("error.other");
}

// ---- building the page ----

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === false || value === null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const main = document.getElementById("main");

function show(titleKey, leadText, body, actions = [], focus = true) {
  const heading = el("h1", { tabindex: "-1" }, t(titleKey));
  main.replaceChildren(
    heading,
    leadText ? el("p", { class: "lead" }, leadText) : "",
    el("div", { class: "body" }, body),
    actions.length ? el("div", { class: "actions" }, actions) : "",
  );
  if (focus) heading.focus();
}

function note(kind, title, text, role = "status") {
  return el("div", { class: `note ${kind}`, role }, title ? el("strong", {}, title) : null, text ? el("span", {}, text) : null);
}

function choice({ type = "radio", name, value, checked, disabled, title, text, tag, onchange }) {
  return el("label", { class: "choice" },
    el("input", { type, name, value, checked: Boolean(checked), disabled: Boolean(disabled), onchange }),
    el("span", {}, el("strong", {}, title, tag ? el("span", { class: "tag" }, tag) : null), el("span", {}, text)));
}

function copyButton(text) {
  const button = el("button", { type: "button", class: "btn small", onclick: () => {
    // navigator.clipboard is missing on http:// pages, like crypto.subtle.
    const area = el("textarea", { readonly: "" });
    area.value = text;
    document.body.append(area);
    area.select();
    const done = document.execCommand("copy");
    area.remove();
    button.focus();
    if (!done) return;
    button.textContent = t("copied");
    setTimeout(() => { button.textContent = t("copy"); }, 2000);
  } }, t("copy"));
  return button;
}

const primary = (label, onclick, disabled = false) => el("button", { type: "button", class: "btn primary", onclick, disabled }, label);
const backButton = () => el("button", { type: "button", class: "btn", onclick: () => go(-1) }, t("back"));

// ---- state ----

const STEPS = ["server", "address", "content", "care", "review"];
let facts = {};
let instanceId = "";
let running = null; // the answers, once the installation has started
let redraw = () => {};
let state = { step: 0, mode: "domain", domain: "", keep: "local", gitDomain: "", repo: "", backup: true, channel: "stable" };
let domainCheck = null; // {kind, title, text} for state.domain
let gitCheck = null;    // the same for state.gitDomain
let repoKey = null;     // {repo, public_key, key_page}
let repoCheck = null;   // {ok, ...} for state.repo

function remember() { sessionStorage.setItem("docuwaves-setup", JSON.stringify(state)); }

const portsBusy = () => facts.PORTS_BUSY || "";
const serverIp = () => (/^[\d.]+$|:/.test(location.hostname) && !location.hostname.startsWith("127.") ? location.hostname : (facts.IPS || "").split(" ")[0]);

function drawRail() {
  document.documentElement.lang = lang;
  document.title = t("title");
  for (const button of document.querySelectorAll("[data-lang]")) button.setAttribute("aria-pressed", String(button.dataset.lang === lang));
  const current = running ? STEPS.length - 1 : state.step;
  document.getElementById("steps").replaceChildren(...STEPS.map((step, i) =>
    el("li", { class: i < current ? "done" : "", "aria-current": i === current ? "step" : undefined },
      el("span", { class: "dot", "aria-hidden": "true" }, i < current ? "✓" : String(i + 1)), el("span", { class: "label" }, t(`step.${step}`)))));
}

function go(by) {
  state.step = Math.max(0, Math.min(STEPS.length - 1, state.step + by));
  remember();
  draw();
}

function draw() {
  drawRail();
  redraw = SCREENS[STEPS[state.step]];
  redraw();
}

// ---- the steps ----

const SCREENS = {
  server() {
    const memory = Number(facts.MEM_MB || 0), disk = Number(facts.DISK_MB || 0);
    const gb = (mb) => `${(mb / 1024).toLocaleString(lang, { maximumFractionDigits: 1 })} GB`;
    const rows = [
      ["system", `${facts.OS || "Linux"} (${facts.ARCH || "?"})`],
      ["docker", facts.DOCKER || "✓"],
      memory ? ["memory", gb(memory)] : null,
      disk ? ["disk", gb(disk)] : null,
      ["ports", portsBusy() ? t("server.portsBusy", { ports: portsBusy() }) : t("server.portsFree")],
    ].filter(Boolean);
    show("server.title", t("server.lead"), [
      el("dl", { class: "facts" }, rows.map(([key, value]) => [el("dt", {}, t(`server.${key}`)), el("dd", {}, value)])),
      memory && memory < 700 ? note("warn", "", t("server.memoryLow")) : null,
      disk && disk < 2048 ? note("warn", "", t("server.diskLow")) : null,
    ], [primary(t("next"), () => go(1))]);
  },

  address(focus = true) {
    const pick = (mode) => () => {
      if (state.mode !== mode) domainCheck = null;
      state.mode = mode;
      remember();
      SCREENS.address(false);
      main.querySelector(`input[value="${mode}"]`).focus();
    };
    const busy = Boolean(portsBusy());
    const needsDomain = state.mode === "domain";
    const input = el("input", {
      type: "text", id: "domain", placeholder: "docs.example.com", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
      oninput: () => { state.domain = input.value; domainCheck = null; remember(); result.replaceChildren(); update(); },
      onkeydown: (event) => { if (event.key === "Enter" && input.value.trim()) check(); },
    });
    input.value = state.domain;
    const result = el("div", { "aria-live": "polite" }, domainCheck ? note(domainCheck.kind, domainCheck.title, domainCheck.text) : null);
    const forward = primary(t("next"), async () => {
      // A typed domain is looked at once before moving on; what the look
      // finds is shown, and the second click continues either way.
      if (state.mode === "domain" && !domainCheck) {
        if ((await check()) !== "ok") return;
      } else if (state.mode === "proxy" && state.domain.trim()) {
        try {
          state.domain = (await call("/api/check-domain", { domain: state.domain, via: location.hostname })).domain;
        } catch (error) {
          result.replaceChildren(note("bad", "", errorText(error), "alert"));
          return;
        }
      }
      go(1);
    });
    const update = () => { forward.disabled = needsDomain && !state.domain.trim(); };
    async function check() {
      result.replaceChildren(note("", "", t("address.checking", { domain: state.domain.trim() })));
      forward.disabled = true;
      const asked = state.domain;
      try {
        domainCheck = await lookAt(asked);
      } catch (error) {
        result.replaceChildren(note("bad", "", errorText(error), "alert"));
        update();
        return "bad";
      }
      if (state.domain !== asked) return "changed"; // edited meanwhile
      state.domain = input.value = domainCheck.domain;
      remember();
      result.replaceChildren(note(domainCheck.kind, domainCheck.title, domainCheck.text));
      update();
      return domainCheck.kind;
    }
    show("address.title", t("address.lead"), [
      el("fieldset", { class: "choices", "aria-label": t("address.title") },
        choice({ name: "mode", value: "domain", checked: state.mode === "domain", disabled: busy, onchange: pick("domain"), title: t("address.domain"),
          tag: busy ? "" : t("recommended"), text: busy ? t("address.portsBusy", { ports: portsBusy().replace(" ", ", ") }) : t("address.domainText") }),
        choice({ name: "mode", value: "proxy", checked: state.mode === "proxy", onchange: pick("proxy"), title: t("address.proxy"), text: t("address.proxyText") }),
        choice({ name: "mode", value: "http", checked: state.mode === "http", disabled: busy, onchange: pick("http"), title: t("address.http"),
          text: busy ? t("address.portsBusy", { ports: portsBusy().replace(" ", ", ") }) : t("address.httpText") })),
      state.mode === "http" ? note("warn", "", t("address.httpWarn")) : el("div", { class: "field" },
        el("label", { for: "domain" }, t(needsDomain ? "address.label" : "address.labelOptional")),
        el("div", { class: "row" }, input, needsDomain ? el("button", { type: "button", class: "btn", onclick: () => input.value.trim() && check() }, t("address.check")) : null),
        result),
    ], [backButton(), forward], focus);
    update();
  },

  content(focus = true) {
    const pick = (keep) => () => {
      state.keep = keep;
      if (keep === "forgejo" && !state.gitDomain && state.mode === "domain") state.gitDomain = gitNameFor(state.domain);
      remember();
      SCREENS.content(false);
      main.querySelector(`input[value="${keep}"]`).focus();
    };
    const result = el("div", { "aria-live": "polite" });
    const fail = (error) => result.replaceChildren(note("bad", "", errorText(error), "alert"));
    const input = el("input", {
      type: "text", id: "repo", placeholder: "https://github.com/name/docs", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
      oninput: () => {
        state.repo = input.value;
        remember();
        if (repoKey || repoCheck) { repoKey = repoCheck = null; SCREENS.content(false); const again = document.getElementById("repo"); again.focus(); again.setSelectionRange(again.value.length, again.value.length); }
      },
      onkeydown: (event) => { if (event.key === "Enter" && input.value.trim()) makeKey(); },
    });
    input.value = state.repo;
    async function makeKey() {
      try {
        repoKey = await call("/api/deploy-key", { repo: input.value });
        state.repo = repoKey.repo;
        repoCheck = null;
        remember();
        SCREENS.content(false);
        document.getElementById("key").focus();
      } catch (error) { fail(error); }
    }
    async function test(event) {
      const button = event.target;
      button.disabled = true;
      button.textContent = t("content.testing");
      try {
        repoCheck = await call("/api/check-repo", { repo: state.repo });
        SCREENS.content(false);
        document.getElementById("test").focus();
      } catch (error) {
        fail(error);
        button.disabled = false;
        button.textContent = t("content.test");
      }
    }
    const git = forgejoFields();
    const tested = repoCheck && (repoCheck.ok
      ? note("ok", "", t(repoCheck.empty ? "content.ok" : "content.okFull"))
      : note("bad", t(`repo.${repoCheck.reason}`), repoCheck.detail));
    show("content.title", t("content.lead"), [
      el("fieldset", { class: "choices", "aria-label": t("content.title") },
        ["local", "forgejo", "remote"].map((keep) =>
          choice({ name: "keep", value: keep, checked: state.keep === keep, onchange: pick(keep), title: t(`content.${keep}`), text: t(`content.${keep}Text`) }))),
      state.keep === "forgejo" ? git.body : null,
      state.keep === "remote" ? el("div", { class: "field" },
        el("label", { for: "repo" }, t("content.label")),
        el("div", { class: "row" }, input, repoKey ? null : el("button", { type: "button", class: "btn", onclick: () => input.value.trim() && makeKey() }, t("content.makeKey"))),
        repoKey ? el("ol", { class: "how" },
          el("li", {}, t("content.how1"), el("pre", { class: "wrap", id: "key", tabindex: "0" }, repoKey.public_key), copyButton(repoKey.public_key)),
          el("li", {}, el("p", {}, t("content.how2")),
            repoKey.key_page ? el("a", { class: "btn small", href: repoKey.key_page, target: "_blank", rel: "noreferrer" }, t("content.openKeyPage")) : null),
          el("li", {}, el("p", {}, t("content.how3")), el("button", { type: "button", id: "test", class: "btn small", onclick: test }, t("content.test")))) : null,
        result, tested) : null,
    ], [backButton(), primary(t("next"), async () => {
      if (state.keep === "forgejo" && !(await git.ready())) return;
      if (state.keep === "remote" && !repoCheck?.ok) { result.replaceChildren(note("warn", "", t("content.needTest"), "alert")); return; }
      go(1);
    })], focus);
  },

  care() {
    const timer = facts.BACKUP_TIMER !== "0";
    show("care.title", t("care.lead"), [
      timer ? choice({ type: "checkbox", name: "backup", value: "backup", checked: state.backup, title: t("care.backup"), text: t("care.backupText"),
        onchange: (event) => { state.backup = event.target.checked; remember(); } }) : note("warn", "", t("care.noTimer")),
      el("h2", {}, t("care.channel")),
      el("fieldset", { class: "choices", "aria-label": t("care.channel") }, ["stable", "latest"].map((channel) =>
        choice({ name: "channel", value: channel, checked: state.channel === channel, title: t(`care.${channel}`), text: t(`care.${channel}Text`),
          tag: channel === "stable" ? t("recommended") : "", onchange: () => { state.channel = channel; remember(); } }))),
      el("p", { class: "hint note" }, t("care.updateNote")),
    ], [backButton(), primary(t("next"), () => go(1))]);
  },

  review() {
    const address = state.mode === "domain" ? `https://${state.domain}`
      : state.mode === "http" ? t("review.httpOnly")
        : t("review.proxy") + (state.domain ? `: https://${state.domain}` : "");
    const gitDomain = state.keep === "forgejo" && state.mode !== "http" ? state.gitDomain : "";
    const rows = [
      ["address", address],
      ["content", state.keep === "remote" ? state.repo : state.keep === "forgejo" ? t("review.forgejo") + (gitDomain ? `: https://${gitDomain}` : "") : t("review.local")],
      ["backup", t(state.backup && facts.BACKUP_TIMER !== "0" ? "review.on" : "review.off")],
      ["channel", t(`care.${state.channel}`)],
    ];
    const result = el("div", {});
    const install = primary(t("review.install"), async () => {
      install.disabled = true;
      try {
        await call("/api/install", { mode: state.mode, domain: state.domain, repo: state.keep === "remote" ? state.repo : "", forgejo: state.keep === "forgejo", git_domain: gitDomain, channel: state.channel, backup: state.backup });
      } catch (error) {
        if (error.message !== "already_started") {
          result.replaceChildren(note("bad", "", errorText(error), "alert"));
          install.disabled = false;
          return;
        }
      }
      follow();
    });
    show("review.title", t("review.lead"), [
      el("dl", { class: "facts" }, rows.map(([key, value]) => [el("dt", {}, t(`review.${key}`)), el("dd", {}, value)])),
      state.mode === "domain" && domainCheck?.kind !== "ok" ? note("warn", "", t("review.uncheckedDomain")) : null,
      result,
    ], [backButton(), install]);
  },
};

/** docs.example.com -> git.example.com, but example.co.uk -> git.example.co.uk */
const gitNameFor = (domain) => `git.${domain.replace(/^(docs?|doku|wiki|help|docuwaves)\.(?=[^.]+\.)/, "")}`;

/** What the content step asks when Forgejo is chosen: its domain, where
 *  DocuWaves has one too. ready() says whether the page may move on. */
function forgejoFields() {
  const notes = [Number(facts.MEM_MB || 0) && Number(facts.MEM_MB) < 900 ? note("warn", "", t("content.forgejoMemory")) : null,
    el("p", { class: "hint note" }, t("content.forgejoSame"))];
  if (state.mode === "http") return { body: el("div", {}, note("", "", t("content.gitPort")), notes), ready: async () => true };

  const needed = state.mode === "domain";
  const result = el("div", { "aria-live": "polite" }, gitCheck ? note(gitCheck.kind, gitCheck.title, gitCheck.text) : null);
  const input = el("input", {
    type: "text", id: "git-domain", placeholder: "git.example.com", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
    oninput: () => { state.gitDomain = input.value; gitCheck = null; remember(); result.replaceChildren(); },
    onkeydown: (event) => { if (event.key === "Enter") check(); },
  });
  input.value = state.gitDomain;
  async function check() {
    const asked = input.value;
    try {
      if (asked.trim().toLowerCase() === state.domain) throw new Error("git_domain_same");
      result.replaceChildren(note("", "", t("address.checking", { domain: asked.trim() })));
      const found = needed ? await lookAt(asked)
        : { domain: (await call("/api/check-domain", { domain: asked, via: location.hostname })).domain, kind: "ok" };
      if (state.gitDomain !== asked) return false; // edited meanwhile
      state.gitDomain = input.value = found.domain;
      remember();
      if (found.domain === state.domain) throw new Error("git_domain_same");
      gitCheck = needed ? found : null;
      result.replaceChildren(needed ? note(found.kind, found.title, found.text) : "");
      return found.kind === "ok";
    } catch (error) {
      result.replaceChildren(note("bad", "", errorText(error), "alert"));
      return false;
    }
  }
  return {
    body: el("div", { class: "field" },
      el("label", { for: "git-domain" }, t(needed ? "content.gitLabel" : "content.gitLabelOptional")),
      el("div", { class: "row" }, input, needed ? el("button", { type: "button", class: "btn", onclick: check }, t("address.check")) : null),
      needed ? el("p", { class: "hint" }, t("content.gitHint")) : null, result, notes),
    // As with the first domain: looked at once, and a second click goes on.
    ready: async () => (!needed && !input.value.trim()) || Boolean(gitCheck) || check(),
  };
}

/** What DNS says about a domain, and whether this browser gets to the
 *  wizard through it (only possible while the wizard is on port 80). */
async function lookAt(domain) {
  const found = await call("/api/check-domain", { domain, via: location.hostname });
  const values = { domain: found.domain, ip: serverIp(), ips: found.other.join(", ") };
  let reached = false;
  if (found.addresses.length && facts.WIZARD_PORT === "80") {
    try {
      const response = await fetch(`http://${found.domain}/ping`, { cache: "no-store", signal: AbortSignal.timeout(6000) });
      reached = (await response.json()).id === instanceId;
    } catch { /* not reachable that way, or the browser insists on https */ }
  }
  if (reached) return { domain: found.domain, kind: "ok", title: "", text: t("address.okReach", values) };
  if (!found.addresses.length) return { domain: found.domain, kind: "warn", title: t("address.none", values), text: t("address.noneHow", values) };
  if (found.other.length) return { domain: found.domain, kind: "warn", title: t("address.other", values), text: t("address.otherHow", values) };
  return { domain: found.domain, kind: "ok", title: "", text: t("address.ok", values) };
}

// ---- the installation ----

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Where DocuWaves will answer, seen from this browser. */
function siteAddress() {
  if (running.MODE !== "http") return running.DOMAIN ? `https://${running.DOMAIN}` : "";
  // On port 80 it takes over this page's own address (also through a tunnel).
  return facts.WIZARD_PORT === "80" ? location.origin : `http://${location.hostname.includes(":") ? `[${serverIp()}]` : location.hostname}`;
}

async function follow() {
  let progress = {};
  let failures = 0;
  const tasks = () => ["image", "files", ...(running?.FORGEJO === "1" ? ["forgejo"] : []), "start", ...(running?.MODE === "proxy" ? [] : ["open"])];
  let slow = false;
  redraw = (focus = false) => {
    drawRail();
    const failed = Object.values(progress).find((step) => step.state === "failed");
    show("run.title", t("run.lead"), [
      el("ul", { class: "tasks" }, tasks().map((task) => {
        const status = progress[task]?.state || "";
        return el("li", { class: status }, el("span", { class: "mark", "aria-hidden": "true" }, { done: "✓", failed: "!", skipped: "!" }[status] || ""), t(`run.${task}`),
          status === "running" && progress[task].text ? el("span", { class: "hint" }, progress[task].text) : null);
      })),
      failed ? el("div", { class: "note bad", role: "alert" }, el("strong", {}, t("run.failed")), failed.text ? el("p", {}, failed.text) : null, el("p", {}, t("run.failedHow"))) : null,
      !failed && failures > 4 ? note("warn", "", t("error.lost")) : null,
      slow ? note("warn", t("run.slow"), t(running.MODE === "domain" ? "run.slowDomain" : "run.slowHttp", { domain: running.DOMAIN })) : null,
    ], slow ? [el("a", { class: "btn", href: `${siteAddress()}/admin#setup=${code}` }, t("run.openAnyway"))] : [], focus);
    return Boolean(failed);
  };
  let first = true;
  let last = "";
  for (;;) {
    try {
      const answer = await call("/api/state");
      running = answer.answers || running || {};
      facts = answer.facts;
      progress = answer.progress;
      failures = 0;
    } catch { failures++; }
    const shown = JSON.stringify([progress, failures > 4]);
    if (shown !== last) {
      last = shown;
      const failed = redraw(first);
      first = false;
      if (failed) return;
    }
    // The installer stops this wizard once DocuWaves is up: the page then
    // carries on by itself.
    if (progress.start?.state === "done" || (progress.start && failures > 8)) break;
    await sleep(1200);
  }
  if (running.MODE === "proxy") { finished(true, progress.forgejo); return; }

  progress.open = { state: "running", text: "" };
  redraw();
  const since = Date.now();
  for (;;) {
    if (await answers(siteAddress())) break;
    if (!slow && Date.now() - since > 90_000) { slow = true; redraw(); }
    await sleep(2000);
  }
  finished(false, progress.forgejo);
}

async function answers(address) {
  const own = address === location.origin;
  try {
    // From http:// to https:// the answer itself is not readable, but it
    // only arrives at all when the name, the port and the certificate work.
    const response = await fetch(`${address}/health`, { mode: own ? "cors" : "no-cors", cache: "no-store", signal: AbortSignal.timeout(8000) });
    return own ? response.ok : true;
  } catch { return false; }
}

/** How it went with Forgejo, for the last page. `task` is its line of the
 *  progress; the text is the port, where it has one. */
function forgejoResult(task) {
  if (!task) return null;
  const domain = running.GIT_DOMAIN;
  if (task.state !== "done") return note("warn", t("done.forgejoFailed"), t("done.forgejoFailedHow", { domain }));
  if (running.MODE === "proxy") return note("ok", t("done.forgejo"), t("done.forgejoProxy", { listen: `${(facts.LISTEN || "127.0.0.1").split(":")[0]}:${task.text}` }));
  const address = domain ? `https://${domain}` : `http://${location.hostname}:${task.text}`;
  return el("div", { class: "note ok" }, el("strong", {}, t("done.forgejo")),
    el("p", {}, el("a", { href: address, target: "_blank", rel: "noreferrer" }, address)), el("p", {}, t("done.forgejoHow")));
}

function finished(behindProxy, forgejo) {
  const address = siteAddress();
  const open = address ? [el("a", { class: "btn primary", href: `${address}/admin#setup=${code}` }, t("done.open"))] : [];
  redraw = (focus = false) => {
    drawRail();
    if (!behindProxy) { show("done.title", t("done.lead"), [note("ok", address, ""), forgejoResult(forgejo)], open, focus); return; }
    const listen = facts.LISTEN || "127.0.0.1:8091";
    const name = running.DOMAIN || "docs.example.com";
    const snippets = {
      nginx: `location / {\n    proxy_pass http://${listen};\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-Host $host;\n    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n    proxy_set_header X-Forwarded-Proto $scheme;\n    client_max_body_size 50m;\n}`,
      Caddy: `${name} {\n    reverse_proxy ${listen}\n}`,
      Apache: `ProxyPreserveHost On\nRequestHeader set X-Forwarded-Proto "https"\nProxyPass / http://${listen}/\nProxyPassReverse / http://${listen}/`,
    };
    show("proxy.title", t("proxy.lead", { listen }), [
      Object.entries(snippets).map(([server, text]) => [el("h2", {}, server), el("pre", { tabindex: "0" }, text), copyButton(text)]),
      forgejoResult(forgejo),
      el("p", { class: "note" }, address ? t("proxy.after") : t("proxy.noDomain", { code })),
    ], open, focus);
  };
  redraw(true);
}

// ---- start ----

function askCode(wrong) {
  redraw = () => askCode(wrong);
  drawRail();
  const input = el("input", { type: "text", id: "code", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
    onkeydown: (event) => { if (event.key === "Enter") submit(); } });
  const submit = () => { code = input.value.trim(); if (code) begin(); };
  show("code.title", t("code.lead"), el("div", { class: "field" }, el("label", { for: "code" }, t("code.label")), input,
    wrong ? note("bad", "", t("code.wrong"), "alert") : null), [primary(t("next"), submit)]);
  input.focus();
}

async function begin() {
  let answer;
  try {
    answer = await call("/api/state");
  } catch (error) {
    if (error.message === "code_invalid") askCode(true);
    else show("server.title", "", note("bad", "", errorText(error), "alert"));
    return;
  }
  history.replaceState(null, "", `#${code}`); // so that a reload finds it
  facts = answer.facts;
  instanceId = answer.id;
  if (answer.answers) { running = answer.answers; follow(); return; }
  if (portsBusy() && state.mode !== "proxy") state.mode = "proxy";
  draw();
}

for (const button of document.querySelectorAll("[data-lang]")) {
  button.addEventListener("click", () => {
    lang = button.dataset.lang;
    sessionStorage.setItem("docuwaves-setup-lang", lang);
    domainCheck = gitCheck = null; // its text is in the other language
    drawRail();
    redraw();
    button.focus();
  });
}

if (["de", "en"].includes(sessionStorage.getItem("docuwaves-setup-lang"))) lang = sessionStorage.getItem("docuwaves-setup-lang");
try {
  state = { ...state, ...JSON.parse(sessionStorage.getItem("docuwaves-setup") || "{}") };
} catch { /* start from the beginning */ }
// The checks are not kept across a reload, so go back to the step they are on.
if (state.step > 2 && state.keep !== "local") state.step = 2;
code = location.hash.slice(1);
if (code) begin();
else askCode(false);
