// Tipp den Richtigen – Frontend (Vanilla JS, kein Build-Schritt nötig)

const $ = (sel, el = document) => el.querySelector(sel);
const view = $("#view");
const state = { me: null, config: null, leagues: [], pollTimer: null };

const TZ = "Europe/Zurich";
const fmtDay = new Intl.DateTimeFormat("de-CH", { weekday: "long", day: "numeric", month: "long", timeZone: TZ });
const fmtTime = new Intl.DateTimeFormat("de-CH", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
const fmtShort = new Intl.DateTimeFormat("de-CH", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: TZ });
const FINISHED = ["FT", "AET", "PEN"];
const NOT_PLAYED = { PST: "Verschoben", CANC: "Abgesagt", ABD: "Abgebrochen", SUSP: "Unterbrochen" };

// ---------------------------------------------------------------- API
async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !path.includes("login")) { showAuth(); throw new Error(data.error); }
  if (!res.ok) throw new Error(data.error || "Etwas ist schiefgelaufen");
  return data;
}

function toast(msg, isError = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("error", isError);
  t.hidden = false;
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.hidden = true), 2600);
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Ersatz-Wappen, falls kein Logo vorhanden ist (Demo-Modus / Bild lädt nicht)
function crest(name) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
  const initials = name.replace(/^(FC|AS|SC|CS|US|RC|JS|MC|CR|ES|AC|SSC|BSC)\s+/i, "").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return `<svg class="fallback" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 1 29 5v10c0 8-6 13-13 16C9 28 3 23 3 15V5z" fill="hsl(${h} 22% 38%)"/>
    <text x="16" y="20" text-anchor="middle" font-family="Archivo, sans-serif" font-weight="700" font-size="11" fill="#fff">${esc(initials)}</text></svg>`;
}
function logo(url, name) {
  if (!url) return crest(name);
  return `<img src="${esc(url)}" alt="" loading="lazy" onerror="this.outerHTML=window.crestFor(${esc(JSON.stringify(name))})">`;
}
// Vereinswappen auf einheitlicher runder Plakette (size: "", "sm", "xs")
const plate = (url, name, size = "") => `<span class="crest ${size}" title="${esc(name)}">${logo(url, name)}</span>`;
window.crestFor = crest;

// ---------------------------------------------------------------- Login
function showAuth() {
  $("#app").hidden = true;
  $("#auth").hidden = false;
}

$("#auth-switch").addEventListener("click", () => {
  const btn = $("#auth-form button[type=submit]");
  const register = btn.dataset.mode === "login";
  btn.dataset.mode = register ? "register" : "login";
  btn.textContent = register ? "Konto erstellen" : "Einloggen";
  $("#auth-switch").textContent = register ? "Schon ein Konto? Einloggen" : "Neu hier? Konto erstellen";
  $("#auth-title").textContent = register ? "Konto erstellen" : "Einloggen";
  $("#auth-sub").textContent = register ? "Nur Benutzername und Passwort – keine E-Mail nötig." : "Schön, dass du wieder da bist.";
  $("#auth-form input[name=password]").autocomplete = register ? "new-password" : "current-password";
  $("#auth-error").textContent = "";
});

$("#auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  const mode = $("#auth-form button[type=submit]").dataset.mode;
  try {
    const res = await api(`/api/${mode}`, { method: "POST", body: { username: form.get("username"), password: form.get("password") } });
    sessionStorage.setItem("greet", res.new ? "new" : "back");
    if (location.hash && location.hash !== "#ligen") history.replaceState(null, "", "#ligen");
    $("#auth-error").textContent = "";
    start();
  } catch (err) {
    $("#auth-error").textContent = err.message;
  }
});

$("#logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" });
  sessionStorage.removeItem("greet");
  showAuth();
});

// ---------------------------------------------------------------- Kopfzeile
async function loadMe() {
  const me = await api("/api/me");
  state.me = me;
  $("#me-points").textContent = me.points;
  $("#me-name").textContent = me.user.username;
  $("#admin-tab").hidden = !me.is_admin;
  $("#me-rank").textContent = me.rank.name;
  $("#me-rank").title = me.rank.next ? `Noch ${me.rank.next.min - me.points} Punkte bis ${me.rank.next.name}` : "Höchster Rang erreicht";
  $("#rank-bar").style.width = `${me.rank.progress * 100}%`;
  if (me.new_hits.length) celebrate(me.new_hits);
}

// ---------------------------------------------------------------- Router
const routes = { ligen: renderHome, liga: renderFixtures, tipps: renderTips, rangliste: renderLeaderboard, info: renderInfo, admin: renderAdmin };

function route() {
  clearInterval(state.pollTimer);
  const [name, id] = (location.hash.slice(1) || "ligen").split("/");
  document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("active", a.dataset.tab === (name === "liga" ? "ligen" : name)));
  window.scrollTo(0, 0);
  (routes[name] || renderHome)(id);
}
window.addEventListener("hashchange", route);

// ---------------------------------------------------------------- Ansicht: Hauptmenü
// Oben die eigenen Tippeinsätze, darunter alle Ligen mit Original-Wappen.
async function renderHome() {
  view.innerHTML = `<p class="empty">Hauptmenü wird geladen …</p>`;
  let tips = [];
  try { tips = await api("/api/tips"); } catch { /* ohne Tipps trotzdem Ligen zeigen */ }
  const open = tips.filter((t) => t.points == null);
  const done = tips.filter((t) => t.points != null);
  // Offene Tipps: laufende zuerst, dann nach Anpfiff aufsteigend
  open.sort((x, y) => (y.live - x.live) || x.kickoff.localeCompare(y.kickoff));
  const openByLeague = open.reduce((m, t) => ((m[t.league_id] = (m[t.league_id] || 0) + 1), m), {});
  const s = state.me.stats;

  const leagueTile = (l) => `
    <a class="league" href="#liga/${l.id}">
      <span class="league-logo">${logo(l.logo, l.name)}</span>
      <div><b>${esc(l.name)}</b><small><span class="code">${esc(l.code)}</span> ${esc(l.country)}</small></div>
      ${openByLeague[l.id] ? `<span class="badge" title="Offene Tipps in dieser Liga">${openByLeague[l.id]}</span>` : ""}
    </a>`;
  const regions = state.config.regions.map((r) => {
    const tiles = state.leagues.filter((l) => l.region === r).map(leagueTile).join("");
    return tiles ? `<h3 class="region">${esc(r)}</h3><div class="league-list">${tiles}</div>` : "";
  }).join("");

  const name = esc(state.me.user.username);
  const greet = sessionStorage.getItem("greet");
  const title = greet === "new" ? `Willkommen, ${name}!` : `Hallo ${name}, willkommen zurück!`;
  const nextTip = open.find((t) => !t.live);
  const sub = open.some((t) => t.live) ? "Gerade läuft ein Spiel, auf das du getippt hast."
    : greet === "new" ? `Neu hier? <a href="#info">So funktioniert Tipp den Richtigen</a>.`
    : "Wähle eine Liga und tippe die nächsten Spiele.";

  view.innerHTML = `
    <div class="hello">
      <div><h1>${title}</h1><p>${sub}</p></div>
      ${nextTip ? `<div class="next">Nächster Tipp: <b>${esc(nextTip.home_name)} – ${esc(nextTip.away_name)}</b>, ${fmtShort.format(new Date(nextTip.kickoff))}</div>` : ""}
    </div>
    <section class="panel">
      <div class="panel-head"><h2>Deine Tippeinsätze</h2>${tips.length ? `<a href="#tipps">Alle Tipps</a>` : ""}</div>
      <div class="stats">
        <div><b>${open.length}</b><span>offen</span></div>
        <div><b>${s.exact || 0}</b><span>Volltreffer</span></div>
        <div><b>${s.tendency || 0}</b><span>Tendenz</span></div>
        <div class="gold"><b>${state.me.points}</b><span>Punkte</span></div>
      </div>
      ${tips.length ? `
        <h3 class="tip-group">Anstehende Spiele <span class="count">${open.length}</span></h3>
        ${open.length ? `<div class="tip-cards">${open.map(tipCard).join("")}</div>`
          : `<p class="empty">Keine offenen Tipps. Wähle unten eine Liga.</p>`}
        <h3 class="tip-group">Bereits gespielt <span class="count">${done.length}</span></h3>
        ${done.length ? `<div class="tip-cards">${done.slice(0, 6).map(tipCard).join("")}</div>`
          : `<p class="empty">Noch kein getipptes Spiel ist fertig.</p>`}`
        : `<p class="empty">Noch keine Tipps. Wähle unten eine Liga und tippe dein erstes Spiel.</p>`}
    </section>
    <h2>Liga wählen</h2>
    <p class="lead">Exaktes Resultat: ${state.config.points_exact} Punkte × Quote. Nur Sieger oder Unentschieden richtig: ${state.config.points_tendency} Punkte × Quote. <a href="#info">Mehr dazu</a></p>
    ${regions}`;
}

function tipCard(t) {
  let status;
  if (t.points != null) {
    status = `<span class="final">Endstand ${t.goals_home}:${t.goals_away}</span><span class="points-pill ${t.result_type}">+${t.points}</span>`;
  } else if (t.live) {
    status = `<span class="live-badge">${t.status === "HT" ? "Pause" : `${t.elapsed ?? ""}'`}</span><b class="live-score">${t.goals_home ?? 0}:${t.goals_away ?? 0}</b>`;
  } else {
    status = `<span class="time">${fmtShort.format(new Date(t.kickoff))}</span>`;
  }
  return `<a class="tip-card ${t.live ? "is-live" : ""} ${t.points != null ? "done" : ""}" href="#liga/${t.league_id}">
    <div class="tip-league">${t.league_logo ? logo(t.league_logo, t.league || "") : ""}<span>${esc(t.league_code || t.league || "")}</span></div>
    <div class="tip-teams">
      <div class="tip-team">${plate(t.home_logo, t.home_name, "sm")}<span>${esc(t.home_name)}</span></div>
      <div class="tip-team">${plate(t.away_logo, t.away_name, "sm")}<span>${esc(t.away_name)}</span></div>
    </div>
    <div class="tip-score"><small>Dein Tipp</small><b>${t.tip_home}:${t.tip_away}</b><small>Quote ${t.quote.toFixed(2)}</small></div>
    <div class="tip-status">${status}</div>
  </a>`;
}

// ---------------------------------------------------------------- Ansicht: Spiele einer Liga
async function renderFixtures(leagueId) {
  view.innerHTML = `<p class="empty">Spiele werden geladen …</p>`;
  let data;
  try {
    data = await api(`/api/leagues/${leagueId}/fixtures`);
  } catch (err) {
    view.innerHTML = `<p class="empty">${esc(err.message)}</p>`;
    return;
  }
  const league = state.leagues.find((l) => l.id === Number(leagueId));
  if (!league) { location.hash = "ligen"; return; }
  let lastDay = "";
  const rows = data.fixtures.map((f) => {
    const day = fmtDay.format(new Date(f.kickoff));
    const header = day !== lastDay ? `<div class="day">${esc(day)}</div>` : "";
    lastDay = day;
    return header + matchRow(f);
  }).join("");

  view.innerHTML = `
    <a class="back" href="#ligen">Hauptmenü</a>
    <div class="league-head"><span class="league-logo">${logo(league.logo, league.name)}</span><div><h1>${esc(league.name)}</h1><span class="rules"><span class="code">${esc(league.code)}</span> ${esc(league.country)}</span></div></div>
    <p class="lead">Anstehende Spiele: Tippe das Resultat. Getippt werden kann bis zum Anpfiff.</p>
    <div class="matches">${rows || `<p class="empty">${data.loading
      ? "Die echten Spielpläne werden gerade geladen. Das dauert beim allerersten Start ein paar Minuten …"
      : "Gerade keine anstehenden Spiele in dieser Liga (Winterpause?)."}</p>`}</div>`;

  view.querySelectorAll(".match[data-open='1']").forEach(bindTipRow);

  // Live: alle 60 s neu laden, solange ein Spiel läuft (oder die Spiele noch geladen werden)
  if (data.loading || data.fixtures.some((f) => f.live)) {
    state.pollTimer = setInterval(() => {
      if (!document.activeElement?.closest(".board")) renderFixtures(leagueId);
    }, 60000);
  }
}

function matchRow(f) {
  const tip = f.tip;
  const time = f.live
    ? `<span class="live-badge">${f.status === "HT" ? "Pause" : `${f.elapsed ?? ""}'`}</span>`
    : FINISHED.includes(f.status) ? `<span class="time">Ende</span>`
    : NOT_PLAYED[f.status] ? `<span class="time off">${NOT_PLAYED[f.status]}</span>`
    : `<span class="time">${fmtTime.format(new Date(f.kickoff))}</span>`;

  let middle, side;
  if (f.open) {
    middle = `<div class="board">
        <input type="number" min="0" max="20" inputmode="numeric" aria-label="Tore ${esc(f.home_name)}" value="${tip ? tip.tip_home : ""}">
        <span class="colon">:</span>
        <input type="number" min="0" max="20" inputmode="numeric" aria-label="Tore ${esc(f.away_name)}" value="${tip ? tip.tip_away : ""}">
      </div>`;
    side = `${oddsHtml(f)}<div class="potential"></div>
      <button class="btn btn-primary save ${tip ? "saved" : ""}">${tip ? "Gespeichert" : "Tipp speichern"}</button>`;
  } else {
    middle = `<div class="board result ${f.live ? "live" : ""}"><b>${f.goals_home ?? "–"}</b><span class="colon">:</span><b>${f.goals_away ?? "–"}</b></div>`;
    side = tip
      ? `<span class="mytip">Dein Tipp ${tip.tip_home}:${tip.tip_away}</span>${tip.points != null ? `<span class="points-pill ${tip.result_type}">+${tip.points}</span>` : ""}`
      : `<span class="mytip">Nicht getippt</span>`;
  }
  return `<div class="match ${f.live ? "is-live" : ""}" data-id="${f.id}" data-open="${f.open ? 1 : 0}"
      data-odds='${JSON.stringify([f.odd_home, f.odd_draw, f.odd_away])}'>
    ${time}
    <div class="team home"><span>${esc(f.home_name)}</span>${plate(f.home_logo, f.home_name)}</div>
    ${middle}
    <div class="team away">${plate(f.away_logo, f.away_name)}<span>${esc(f.away_name)}</span></div>
    <div class="side">${side}</div>
  </div>`;
}

function oddsHtml(f) {
  const o = (v) => (v ? v.toFixed(2) : "–");
  return `<div class="odds" title="Quoten: 1 = Heimsieg, X = Unentschieden, 2 = Auswärtssieg">
    <span data-t="1">1 <b>${o(f.odd_home)}</b></span><span data-t="X">X <b>${o(f.odd_draw)}</b></span><span data-t="2">2 <b>${o(f.odd_away)}</b></span></div>`;
}

function bindTipRow(row) {
  const [inHome, inAway] = row.querySelectorAll("input");
  const btn = row.querySelector(".save");
  const odds = JSON.parse(row.dataset.odds);

  const update = () => {
    const h = inHome.value, a = inAway.value;
    row.querySelectorAll(".odds span").forEach((s) => s.classList.remove("picked"));
    if (h === "" || a === "") { row.querySelector(".potential").textContent = ""; return; }
    const t = +h > +a ? "1" : +h < +a ? "2" : "X";
    row.querySelector(`.odds span[data-t="${t}"]`).classList.add("picked");
    const q = Math.min(10, Math.max(1, odds[{ 1: 0, X: 1, 2: 2 }[t]] || 2));
    row.querySelector(".potential").innerHTML =
      `Exakt <b>${Math.round(state.config.points_exact * q)}</b>, Tendenz <b>${Math.round(state.config.points_tendency * q)}</b> Punkte`;
  };
  const dirty = () => { btn.classList.remove("saved"); btn.textContent = "Tipp speichern"; update(); };
  inHome.addEventListener("input", dirty);
  inAway.addEventListener("input", dirty);
  update();

  btn.addEventListener("click", async () => {
    if (inHome.value === "" || inAway.value === "") return toast("Bitte beide Torzahlen eintragen", true);
    btn.disabled = true;
    try {
      await api("/api/tips", { method: "POST", body: { fixture_id: row.dataset.id, home: inHome.value, away: inAway.value } });
      btn.classList.add("saved");
      btn.textContent = "Gespeichert";
      toast("Tipp gespeichert");
    } catch (err) {
      toast(err.message, true);
    } finally {
      btn.disabled = false;
    }
  });
}

// ---------------------------------------------------------------- Ansicht: Meine Tipps
async function renderTips() {
  const tips = await api("/api/tips");
  const label = { exact: "Volltreffer", tendency: "Tendenz", wrong: "Daneben", void: "Abgesagt" };
  const open = tips.filter((t) => t.points == null).sort((x, y) => (y.live - x.live) || x.kickoff.localeCompare(y.kickoff));
  const done = tips.filter((t) => t.points != null);
  const table = (rows, played) => `<table class="table">
      <thead><tr><th>Anpfiff</th><th>Spiel</th><th class="num">Dein Tipp</th><th class="num">${played ? "Resultat" : "Stand"}</th><th class="num">Quote</th><th class="num">Punkte</th></tr></thead>
      <tbody>${rows.map((t) => `<tr>
        <td>${fmtShort.format(new Date(t.kickoff))}<br><small>${esc(t.league_code ? `${t.league_code} · ${t.league}` : t.league)}</small></td>
        <td><div class="tbl-match">${plate(t.home_logo, t.home_name, "xs")}<span>${esc(t.home_name)}</span><span class="dash">–</span>${plate(t.away_logo, t.away_name, "xs")}<span>${esc(t.away_name)}</span></div></td>
        <td class="num"><b>${t.tip_home}:${t.tip_away}</b></td>
        <td class="num">${t.goals_home != null ? `${t.live ? `<span class="live-score">${t.goals_home}:${t.goals_away}</span>` : `${t.goals_home}:${t.goals_away}`}` : "–"}</td>
        <td class="num">${t.quote.toFixed(2)}</td>
        <td class="num">${t.points != null ? `<span class="points-pill ${t.result_type}" title="${label[t.result_type]}">+${t.points}</span>` : t.live ? `<span class="live-badge">live</span>` : "offen"}</td>
      </tr>`).join("")}</tbody></table>`;
  view.innerHTML = `
    <h1>Meine Tipps</h1>
    <p class="lead">${state.me.stats.exact || 0} Volltreffer und ${state.me.stats.tendency || 0} richtige Tendenzen aus ${state.me.stats.total || 0} ausgewerteten Tipps.</p>
    ${tips.length ? `
      <h2>Anstehende Spiele <small class="muted">(${open.length})</small></h2>
      ${open.length ? table(open, false) : `<p class="empty">Keine offenen Tipps. <a href="#ligen">Liga wählen</a></p>`}
      <h2>Bereits gespielt <small class="muted">(${done.length})</small></h2>
      ${done.length ? table(done, true) : `<p class="empty">Noch kein getipptes Spiel ist fertig.</p>`}`
      : `<div class="empty">Noch keine Tipps. <a href="#ligen">Wähle eine Liga</a> und tippe dein erstes Spiel.</div>`}`;
}

// ---------------------------------------------------------------- Ansicht: Rangliste
async function renderLeaderboard() {
  const rows = await api("/api/leaderboard");
  view.innerHTML = `
    <h1>Rangliste</h1>
    <p class="lead">Bei Punktegleichstand entscheiden die Volltreffer.</p>
    <table class="table">
      <thead><tr><th>Platz</th><th>Spieler</th><th>Rang</th><th class="num">Volltreffer</th><th class="num">Tendenz</th><th class="num">Punkte</th></tr></thead>
      <tbody>${rows.map((r) => `<tr class="${r.me ? "is-me" : ""}">
        <td class="place">${r.place}</td>
        <td><b>${esc(r.username)}</b>${r.me ? " (du)" : ""}</td>
        <td>${esc(r.rank.name)}</td>
        <td class="num">${r.exact}</td><td class="num">${r.tendency}</td>
        <td class="pts">${r.points}</td></tr>`).join("")}</tbody>
    </table>
    <h2>Alle Ränge</h2>
    <div class="ranks">${state.config.ranks.map((k) =>
      `<span class="${k.name === state.me.rank.name ? "current" : ""}">${esc(k.name)} ab ${k.min}</span>`).join("")}</div>`;
}

// ---------------------------------------------------------------- Ansicht: Admin
// Nur für Benutzer in ADMIN_USERS. Passwörter sind gehasht: anzeigen geht nicht, nur neu setzen.
async function renderAdmin() {
  view.innerHTML = `<p class="empty">Konten werden geladen …</p>`;
  let data;
  try { data = await api("/api/admin/users"); } catch (err) {
    view.innerHTML = `<p class="empty">${esc(err.message)}</p>`;
    return;
  }
  const when = (v) => (v ? fmtShort.format(new Date(v.includes("T") || v.endsWith("Z") ? v : v.replace(" ", "T") + "Z")) : "–");
  view.innerHTML = `
    <h1>Admin: Konten</h1>
    <p class="lead">${data.users.length} Konten gespeichert in ${esc(data.database)}.
      Passwörter sind verschlüsselt gespeichert und können nur neu gesetzt werden.</p>
    ${data.temp_db ? `<p class="admin-warn">Achtung: Keine dauerhafte Datenbank verbunden. Konten gehen beim nächsten Neustart verloren.</p>` : ""}
    <table class="table admin-table">
      <thead><tr><th>Benutzer</th><th>Registriert</th><th>Letzter Login</th><th class="num">Tipps</th><th class="num">Punkte</th><th>Aktionen</th></tr></thead>
      <tbody>${data.users.map((u) => `<tr data-id="${u.id}" data-name="${esc(u.username)}" class="${u.me ? "is-me" : ""}">
        <td><b>${esc(u.username)}</b>${u.is_admin ? " (Admin)" : ""}</td>
        <td>${when(u.created_at)}</td><td>${when(u.last_login)}</td>
        <td class="num">${u.tips}</td><td class="num">${u.points}</td>
        <td class="admin-actions">
          <input type="text" placeholder="Neues Passwort" minlength="6" autocomplete="off" aria-label="Neues Passwort für ${esc(u.username)}">
          <button class="btn btn-small" data-action="pw">Setzen</button>
          ${u.me ? "" : `<button class="btn btn-small btn-danger" data-action="del">Löschen</button>`}
        </td></tr>`).join("")}</tbody>
    </table>`;
  view.querySelectorAll(".admin-table button").forEach((btn) => btn.addEventListener("click", async () => {
    const row = btn.closest("tr");
    const { id, name } = row.dataset;
    try {
      if (btn.dataset.action === "pw") {
        const pw = $("input", row).value;
        await api(`/api/admin/users/${id}/password`, { method: "POST", body: { password: pw } });
        $("input", row).value = "";
        toast(`Neues Passwort für ${name} gesetzt`);
      } else {
        if (!confirm(`Konto „${name}" mit allen Tipps endgültig löschen?`)) return;
        await api(`/api/admin/users/${id}`, { method: "DELETE" });
        toast(`${name} gelöscht`);
        renderAdmin();
      }
    } catch (err) { toast(err.message, true); }
  }));
}

// ---------------------------------------------------------------- Ansicht: So geht's
function renderInfo() {
  const c = state.config;
  const ex = (q) => `<div><b>${q.toFixed(2)}</b>Quote → exakt ${Math.round(c.points_exact * q)}, Tendenz ${Math.round(c.points_tendency * q)} Punkte</div>`;
  const byRegion = c.regions.map((r) => `<li><b>${esc(r)}:</b> ${state.leagues.filter((l) => l.region === r).map((l) => esc(l.name)).join(", ")}</li>`).join("");
  view.innerHTML = `
    <div class="info-hero">
      <img src="/static/img/logo.svg" alt="">
      <div><h1>So geht's</h1>
      <p><b>Tipp den Richtigen</b> ist ein kostenloses Tippspiel unter Freunden. Du tippst die Resultate echter Fussballspiele, sammelst Punkte und steigst in der Rangliste auf. Es geht nie um Geld.</p></div>
    </div>

    <ol class="steps">
      <li><span class="n">1</span><b>Liga wählen</b><p>Im Hauptmenü siehst du alle ${state.leagues.length} Ligen. Ein Klick zeigt die anstehenden Spiele.</p></li>
      <li><span class="n">2</span><b>Resultat tippen</b><p>Trag die Tore ein und speichere. Bis zum Anpfiff kannst du den Tipp ändern.</p></li>
      <li><span class="n">3</span><b>Spiel abwarten</b><p>Laufende Spiele siehst du live. Nach dem Schlusspfiff wird dein Tipp automatisch ausgewertet.</p></li>
      <li><span class="n">4</span><b>Punkte sammeln</b><p>Für Punkte steigst du in Rängen auf – vom ${esc(c.ranks[0].name)} bis zur ${esc(c.ranks[c.ranks.length - 1].name)}.</p></li>
    </ol>

    <h2>Punkte und Quoten</h2>
    <div class="prose">
      <p><b>Exaktes Resultat</b> (du tippst 2:1, es endet 2:1): ${c.points_exact} Punkte × Quote.<br>
      <b>Richtige Tendenz</b> (du tippst 2:1, es endet 3:0 – Sieger stimmt): ${c.points_tendency} Punkte × Quote.<br>
      <b>Daneben</b>: 0 Punkte. Wird ein Spiel abgesagt, zählt der Tipp nicht.</p>
      <p>Die Quote zeigt, wie überraschend ein Ausgang ist. Sie wird aus allen Resultaten der laufenden Saison berechnet. Wer auf den Aussenseiter setzt und recht hat, bekommt mehr Punkte. Gibt es noch zu wenige Spiele für eine faire Quote, zählt ${c.default_quote ? c.default_quote.toFixed(1) : "2.0"}.</p>
      <div class="example">${ex(1.5)}${ex(3.2)}${ex(6.0)}</div>
    </div>

    <h2>Die Ligen</h2>
    <div class="prose"><ul>${byRegion}</ul></div>

    <h2>Gut zu wissen</h2>
    <div class="prose"><ul>
      <li>Spielpläne und Resultate kommen von TheSportsDB und werden laufend aktualisiert.</li>
      <li>Alle Anstosszeiten sind in Schweizer Zeit angegeben.</li>
      <li>Bei Punktegleichstand in der Rangliste entscheiden die Volltreffer.</li>
      <li>Kein Geld, keine Einsätze, keine Auszahlungen. Gespeichert werden nur Benutzername, Passwort (nur als sicherer Hash) und deine Tipps.</li>
    </ul></div>`;
}

// ---------------------------------------------------------------- Animation bei richtigem Tipp
function celebrate(hits) {
  if (!$("#celebrate").hidden) return; // läuft schon
  const total = hits.reduce((s, h) => s + h.points, 0);
  const best = hits.find((h) => h.result_type === "exact") || hits[0];
  $("#celebrate-title").textContent = best.result_type === "exact" ? "Volltreffer!" : "Richtig getippt!";
  $("#celebrate-match").textContent = hits.length === 1
    ? `${best.home_name} ${best.goals_home}:${best.goals_away} ${best.away_name} – dein Tipp ${best.tip_home}:${best.tip_away}`
    : `${hits.length} Tipps richtig`;
  const box = $("#celebrate");
  box.hidden = false;
  // SVG-Animation neu starten
  const goal = $(".goal");
  goal.replaceWith(goal.cloneNode(true));

  countUp($("#celebrate-points"), total);
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) confetti($("#confetti"));
  $("#celebrate-close").focus();
}

function countUp(el, target) {
  const start = performance.now();
  const step = (t) => {
    const p = Math.min(1, (t - start - 700) / 900);
    el.textContent = Math.round(Math.max(0, p) * target);
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function confetti(canvas) {
  const ctx = canvas.getContext("2d");
  const W = (canvas.width = innerWidth), H = (canvas.height = innerHeight);
  const colors = ["#e3b955", "#ffffff", "#a9cdb9", "#2f7a5c", "#f4ead3"];
  const parts = Array.from({ length: 180 }, () => ({
    x: W / 2, y: H / 2.2, r: 4 + Math.random() * 5,
    vx: (Math.random() - 0.5) * 16, vy: -Math.random() * 16 - 4,
    rot: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3,
    c: colors[(Math.random() * colors.length) | 0],
  }));
  let frame = 0;
  (function draw() {
    ctx.clearRect(0, 0, W, H);
    for (const p of parts) {
      p.vy += 0.35; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.rot += p.vr;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot);
      ctx.fillStyle = p.c; ctx.fillRect(-p.r, -p.r / 2, p.r * 2, p.r);
      ctx.restore();
    }
    if (frame++ < 200 && !$("#celebrate").hidden) requestAnimationFrame(draw);
    else ctx.clearRect(0, 0, W, H);
  })();
}

$("#celebrate-close").addEventListener("click", async () => {
  $("#celebrate").hidden = true;
  await api("/api/me/seen", { method: "POST" });
});

// ---------------------------------------------------------------- Demo
$("#demo-finish").addEventListener("click", async () => {
  const { finished } = await api("/api/demo/finish", { method: "POST" });
  if (!finished) return toast("Du hast noch keine offenen Tipps", true);
  await loadMe();
  route();
});

// ---------------------------------------------------------------- Start
async function start() {
  try {
    await loadMe();
  } catch {
    return showAuth();
  }
  const [status, config, leagues] = await Promise.all([api("/api/status"), api("/api/config"), api("/api/leagues")]);
  state.config = config;
  state.leagues = leagues;
  $("#demo-bar").hidden = !status.demo;
  $("#db-bar").hidden = !status.temp_db;
  $("#auth").hidden = true;
  $("#app").hidden = false;
  route();
  // Punkte/Treffer regelmässig prüfen (neue Endresultate -> Animation)
  setInterval(loadMe, 120000);
}

start();
