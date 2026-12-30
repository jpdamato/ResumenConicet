"""What every page shares: colours, type, controls and the navigation bar on top.

Each page puts STYLE in its <head>, topbar(<current page>) at the start of .viz-root and
SESSION_SCRIPT at the end of its script; its own <style> only adds what no other page has.
No web fonts or outside files: the static dashboard.html has to work offline.
"""

STYLE = r"""<style>
.viz-root {
  color-scheme: light;
  --page: #f2f6f7; --surface-1: #ffffff; --surface-2: #eaf1f2;
  --text-primary: #13282e; --text-secondary: #52676d;
  --grid: #e1e9eb; --axis: #b9c7cb; --border: #dbe5e7;
  --accent: #0b6670; --accent-hover: #084f57; --on-accent: #ffffff; --accent-soft: #dcefef;
  --bar: #0c3b43; --bar-text: #ffffff; --bar-muted: #b5d0d3; --bar-active: rgba(255,255,255,.15);
  --s-int: #00959b; --s-nac: #e0702a; --s-none: #b9c7cb;
  --critical: #c2322f; --good: #17703a; --warn: #ad4a0c;
  --shadow: 0 1px 2px rgba(12,59,67,.05), 0 4px 14px rgba(12,59,67,.05);
  --shadow-up: 0 10px 30px rgba(12,59,67,.18);
  --chevron: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' fill='none' stroke='%2352676d' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M1.5 1.5 6 6l4.5-4.5'/%3E%3C/svg%3E");
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0c181c; --surface-1: #14252b; --surface-2: #1d333a;
    --text-primary: #e8f1f2; --text-secondary: #9fb5ba;
    --grid: #24393f; --axis: #48626a; --border: #263d44;
    --accent: #5cc6c8; --accent-hover: #83d8d9; --on-accent: #08262b; --accent-soft: #1b4047;
    --bar: #0a2a30;
    --s-int: #1fa3a5; --s-nac: #dd7430; --s-none: #56707a;
    --critical: #ff8a80; --good: #6fd08c; --warn: #f0a06a;
    --shadow: none; --shadow-up: 0 10px 30px rgba(0,0,0,.5);
    --chevron: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' fill='none' stroke='%239fb5ba' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M1.5 1.5 6 6l4.5-4.5'/%3E%3C/svg%3E");
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
[hidden] { display: none !important; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh;
  font: 15px/1.5 "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif; }
main { max-width: 1240px; margin: 0 auto; padding: 36px 24px 64px; }
h1, h2, h3 { font-family: "Segoe UI Variable Display", "Segoe UI", system-ui, -apple-system, sans-serif;
  text-wrap: balance; }
h1 { font-size: clamp(28px, 3.6vw, 38px); line-height: 1.15; letter-spacing: -.02em; font-weight: 700; margin: 0 0 8px; }
h2 { font-size: 22px; line-height: 1.25; letter-spacing: -.01em; font-weight: 650; margin: 0 0 4px; }
h3 { font-size: 17px; line-height: 1.3; font-weight: 650; margin: 20px 0 8px; }
.sub, .note { color: var(--text-secondary); font-size: 14px; margin: 0 0 14px; }
.sub { font-size: 15px; max-width: 100ch; }
a { color: var(--accent); text-decoration: underline; text-decoration-color: var(--axis); text-underline-offset: 3px; }
a:hover { color: var(--accent-hover); text-decoration-color: currentColor; }
code { font-size: .92em; background: var(--surface-2); border-radius: 4px; padding: 1px 5px; }
mark { background: #ffe08a; color: #1a1a1a; border-radius: 3px; padding: 0 2px; }
.viz-root :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.topbar :focus-visible { outline-color: #ffffff; }

/* Navigation */
.topbar { position: sticky; top: 0; z-index: 8; background: var(--bar); color: var(--bar-text); }
.topbar-in { max-width: 1240px; margin: 0 auto; padding: 0 24px; min-height: 60px;
  display: flex; align-items: center; gap: 8px 28px; }
.topbar a { color: inherit; text-decoration: none; }
.brand { font-weight: 700; font-size: 17px; letter-spacing: -.01em; white-space: nowrap; }
.nav { display: flex; gap: 4px; flex: 1; min-width: 0; overflow-x: auto; scrollbar-width: none; padding: 4px; }
.nav a { padding: 7px 14px; border-radius: 8px; font-weight: 500; color: var(--bar-muted); white-space: nowrap; }
.nav a:hover { color: var(--bar-text); background: var(--bar-active); }
.nav a[aria-current="page"] { color: var(--bar-text); background: var(--bar-active); font-weight: 600; }
.session { font-size: 14px; color: var(--bar-muted); white-space: nowrap; }
.session .enter { display: inline-block; background: #ffffff; color: #0c3b43; font-weight: 600; padding: 7px 16px; border-radius: 8px; }
.session .enter:hover { background: #dcefef; }
.menu { position: relative; }
.menu summary { list-style: none; cursor: pointer; display: flex; align-items: center; gap: 8px; color: var(--bar-text);
  padding: 7px 12px; border-radius: 8px; font-weight: 500; }
.menu summary::-webkit-details-marker { display: none; }
.menu summary::after { content: ""; width: 7px; height: 7px; border: solid currentColor; border-width: 0 1.8px 1.8px 0;
  transform: translateY(-2px) rotate(45deg); }
.menu summary:hover, .menu[open] summary { background: var(--bar-active); }
.menu-list { position: absolute; right: 0; top: calc(100% + 8px); min-width: 190px; padding: 6px; background: var(--surface-1);
  color: var(--text-primary); border: 1px solid var(--border); border-radius: 12px; box-shadow: var(--shadow-up); }
.menu-list a { display: block; padding: 9px 12px; border-radius: 8px; }
.menu-list a:hover { background: var(--accent-soft); color: var(--text-primary); }
.menu-list a:focus-visible { outline-color: var(--accent); }
@media (max-width: 760px) {
  .topbar-in { flex-wrap: wrap; justify-content: space-between; padding: 10px 16px 6px; }
  .nav { order: 3; flex: 1 0 100%; margin: 0 -4px; }
  .nav a { padding: 7px 11px; }
  main { padding: 24px 16px 48px; }
}

/* Surfaces */
.card, .tile { background: var(--surface-1); border: 1px solid var(--border); border-radius: 14px; box-shadow: var(--shadow); }
.card { padding: 24px; min-width: 0; scroll-margin-top: 80px; }
.tile { padding: 18px 20px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; margin-bottom: 20px; }
.tile .label { color: var(--text-secondary); font-size: 14px; font-weight: 500; }
.tile .value { font-size: 32px; line-height: 1.2; letter-spacing: -.02em; font-weight: 700; margin-top: 4px; }
.tile .hint { color: var(--text-secondary); font-size: 13px; margin-top: 2px; }
@media (max-width: 760px) { .card { padding: 18px 16px; scroll-margin-top: 120px; } }

/* Controls */
.filters { display: flex; flex-wrap: wrap; gap: 14px 18px; align-items: center; margin: 24px 0 20px; padding: 14px 20px;
  background: var(--surface-1); border: 1px solid var(--border); border-radius: 14px; box-shadow: var(--shadow); }
.filters label, .filters .label, .check { color: var(--text-secondary); font-size: 14px; font-weight: 500; }
.check { display: flex; gap: 8px; align-items: center; cursor: pointer; }
input[type="checkbox"] { accent-color: var(--accent); width: 16px; height: 16px; margin: 0; }
input:not([type="checkbox"]), select, textarea { font: inherit; font-size: 14px; color: var(--text-primary); background-color: var(--surface-1);
  border: 1px solid var(--axis); border-radius: 9px; padding: 8px 12px; transition: border-color .12s, box-shadow .12s; }
select { appearance: none; -webkit-appearance: none; cursor: pointer; padding-right: 34px; max-width: 100%;
  background-image: var(--chevron); background-repeat: no-repeat; background-position: right 12px center; }
.filters select { margin-left: 6px; }
input:not([type="checkbox"]):hover, select:hover, textarea:hover { border-color: var(--accent); }
.viz-root input:not([type="checkbox"]):focus, .viz-root select:focus, .viz-root textarea:focus {
  outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
::placeholder { color: var(--text-secondary); opacity: .85; }
input[type="search"] { flex: 1 1 280px; min-width: 0; max-width: 460px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 14px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { font: inherit; font-size: 14px; padding: 5px 14px; border-radius: 999px; cursor: pointer;
  border: 1px solid var(--axis); background: transparent; color: var(--text-secondary); transition: background-color .12s, border-color .12s; }
.chip:hover { border-color: var(--accent); color: var(--text-primary); }
.chip[aria-pressed="true"] { background: var(--accent-soft); color: var(--accent); border-color: var(--accent); font-weight: 600; }
.button { font: inherit; font-size: 14px; font-weight: 500; padding: 7px 16px; border-radius: 9px; cursor: pointer; text-decoration: none;
  white-space: nowrap; border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary);
  transition: background-color .12s, border-color .12s; }
.button:hover { border-color: var(--accent); background: var(--accent-soft); color: var(--text-primary); }
.button.primary { background: var(--accent); color: var(--on-accent); border-color: var(--accent); font-weight: 600; }
.button.primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); color: var(--on-accent); }
.button.small { font-size: 13px; padding: 4px 11px; border-radius: 7px; }
.button.small + .button.small { margin-left: 6px; }
.more { margin-top: 14px; }

/* Tables and text */
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { padding: 10px; border-bottom: 1px solid var(--grid); }
th { color: var(--text-secondary); font-weight: 600; font-size: 13px; border-bottom-color: var(--axis); }
.scroll-x { overflow-x: auto; }
.sub2 { color: var(--text-secondary); font-size: 13px; }
.tag { display: inline-block; font-size: 13px; padding: 2px 9px; margin: 1px 4px 1px 0; border-radius: 6px;
  background: var(--surface-2); color: var(--text-primary); white-space: nowrap; }
.tag.off, .tag.listed { background: transparent; border: 1px dashed var(--axis); color: var(--text-secondary); }
.msg { font-size: 14px; }
.msg.error { color: var(--critical); }
.msg.ok { color: var(--good); }

/* Charts */
.legend { display: flex; gap: 18px; flex-wrap: wrap; font-size: 14px; color: var(--text-secondary); margin: 6px 0 14px; }
.legend i { display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: 7px; vertical-align: -1px; }
svg { display: block; width: 100%; overflow: visible; }
svg text { fill: var(--text-secondary); font-size: 13px; }
svg .row-label { fill: var(--text-primary); }
svg .hit { fill: transparent; }
.tip { position: fixed; pointer-events: none; z-index: 10; display: none; max-width: 300px; font-size: 14px; padding: 10px 14px;
  background: var(--surface-1); color: var(--text-primary); border: 1px solid var(--border); border-radius: 10px; box-shadow: var(--shadow-up); }
.tip .k { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; scroll-behavior: auto !important; } }
</style>
"""

LINKS = [("panel", "./", "Panel"), ("autores", "./#autores", "Autores"),
         ("grupos", "./#grupos", "Grupos"), ("revistas", "revistas", "Revistas")]


def topbar(current=None):
    """The bar on top of every page. The links need the server: the static dashboard hides them."""
    links = "".join(f'<a href="{href}"{" aria-current=" + chr(34) + "page" + chr(34) if key == current else ""}>{label}</a>'
                    for key, href, label in LINKS)
    return (f'<header class="topbar"><div class="topbar-in"><a class="brand" href="./">Producción Científica</a>'
            f'<nav class="nav live-only" aria-label="Secciones">{links}</nav>'
            f'<div class="session live-only" id="session"></div></div></header>')


# Who is signed in; needs an esc() that escapes HTML.
SESSION_SCRIPT = r"""
// ------------------------------------------------------------ session (who may edit)
fetch("api/session", {cache: "no-store"}).then(r => r.json()).then(s => {
  const el = document.getElementById("session"); if (!el) return;
  const next = encodeURIComponent(location.pathname + location.search + location.hash);
  el.innerHTML = s.user ? `<details class="menu"><summary title="Sesión iniciada">${esc(s.user)}</summary><div class="menu-list">
      <a href="usuarios">${s.rol === "superadmin" ? "Usuarios y mi cuenta" : "Mi cuenta"}</a><a href="logout">Salir</a></div></details>`
    : s.login ? `<a class="enter" href="login?next=${next}">Ingresar</a>`
    : s.can_edit ? "" : "Solo lectura";
}).catch(() => {});
document.addEventListener("click", e => document.querySelectorAll(".menu[open]").forEach(m => {
  if (!m.contains(e.target)) m.open = false; }));
document.addEventListener("keydown", e => { if (e.key === "Escape") document.querySelectorAll(".menu[open]").forEach(m => {
  m.open = false; m.querySelector("summary").focus(); }); });
"""
