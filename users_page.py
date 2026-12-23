"""The /login page (with the first-time password) and /usuarios (own password; users, for the superadmin)."""

STYLE = r"""
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10); --critical: #dc3c3d; --good: #006c10;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10); --good: #53c556;
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
[hidden] { display: none !important; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh;
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px; }
main { max-width: 900px; margin: 0 auto; }
main.narrow { max-width: 380px; margin-top: 8vh; }
h1 { font-size: 22px; margin: 0 0 4px; font-weight: 600; }
h2 { font-size: 15px; margin: 0 0 8px; font-weight: 600; }
.sub, .note { color: var(--text-secondary); font-size: 13px; margin: 0 0 12px; }
a { color: var(--text-primary); text-decoration: underline; text-decoration-color: var(--axis); }
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 12px; }
label { display: block; font-size: 13px; color: var(--text-secondary); margin: 10px 0 4px; }
input { font: inherit; padding: 7px 9px; border-radius: 6px; border: 1px solid var(--axis); width: 100%;
  background: var(--surface-1); color: var(--text-primary); }
.inline { display: flex; gap: 8px; align-items: end; flex-wrap: wrap; }
.inline input { width: auto; flex: 1; min-width: 180px; }
.button { font: inherit; font-size: 13px; padding: 6px 14px; border-radius: 6px; cursor: pointer;
  border: 1px solid var(--axis); background: var(--surface-1); color: var(--text-primary); white-space: nowrap; }
.button:hover { border-color: var(--text-secondary); }
.button.primary { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
.button.small { font-size: 12px; padding: 2px 8px; }
form .button.primary { margin-top: 14px; }
.msg { font-size: 13px; margin-top: 10px; min-height: 1em; }
.msg.error { color: var(--critical); }
.msg.ok { color: var(--good); }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { padding: 7px 8px; border-bottom: 1px solid var(--grid); text-align: left; vertical-align: middle; }
th { color: var(--text-secondary); font-weight: 500; }
td.actions { white-space: nowrap; text-align: right; }
.tag { display: inline-block; font-size: 12px; padding: 1px 7px; border-radius: 4px; background: var(--grid); }
.tag.off { background: transparent; border: 1px dashed var(--axis); color: var(--text-secondary); }
.secret { font-family: ui-monospace, Consolas, monospace; font-size: 15px; padding: 2px 6px;
  background: var(--grid); border-radius: 4px; user-select: all; }
</style>
"""

SCRIPT_COMMON = r"""
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function post(path, body) {
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"},
                               body: JSON.stringify(body), cache: "no-store"});
  let data = {}; try { data = await r.json(); } catch (e) {}
  return {status: r.status, ok: r.ok, data};
}
function say(el, text, ok) { el.textContent = text || ""; el.className = "msg " + (ok ? "ok" : "error"); }
"""

LOGIN_PAGE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ingresar · Auditoría CONICET</title>
""" + STYLE + r"""
</head>
<body>
<div class="viz-root"><main class="narrow">
  <h1>Ingresar</h1>
  <p class="sub">Con tu usuario podés editar el catálogo de revistas.</p>
  <form class="card" id="f" autocomplete="on">
    <label for="u">Usuario</label>
    <input id="u" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required>
    <label for="p" id="p-label">Contraseña</label>
    <input id="p" name="password" type="password" autocomplete="current-password" required>
    <div id="first" hidden>
      <p class="note" style="margin:14px 0 0">Es tu primer ingreso (o te restablecieron la contraseña): elegí la tuya, de al menos 8 caracteres.</p>
      <label for="n1">Nueva contraseña</label>
      <input id="n1" type="password" autocomplete="new-password" minlength="8">
      <label for="n2">Repetila</label>
      <input id="n2" type="password" autocomplete="new-password" minlength="8">
    </div>
    <button class="button primary" type="submit" id="go">Ingresar</button>
    <div class="msg" id="msg" role="status"></div>
  </form>
  <p class="note"><a href="./">← Volver al dashboard</a></p>
</main></div>
<script>
""" + SCRIPT_COMMON + r"""
const params = new URLSearchParams(location.search);
let target = params.get("next") || "revistas";
if (!target.startsWith("/") || target.startsWith("//")) target = "revistas";
let first = false;
$("f").addEventListener("submit", async ev => {
  ev.preventDefault();
  const body = {usuario: $("u").value, clave: $("p").value};
  if (first) {
    if ($("n1").value !== $("n2").value) return say($("msg"), "Las dos contraseñas nuevas no coinciden.");
    body.nueva = $("n1").value;
  }
  $("go").disabled = true; say($("msg"), "Verificando…", true);
  const r = await post("api/login", body);
  $("go").disabled = false;
  if (r.ok) { say($("msg"), "Listo.", true); location.href = target; return; }
  if (r.status === 409) {
    first = true; $("first").hidden = false; $("p-label").textContent = "Contraseña temporal";
    $("u").readOnly = true; $("go").textContent = "Guardar contraseña e ingresar"; $("n1").focus();
    if (!body.nueva) return say($("msg"), "", true);
  }
  say($("msg"), r.data.error || "No se pudo ingresar.");
});
</script>
</body>
</html>
"""

USERS_PAGE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Usuarios · Auditoría CONICET</title>
""" + STYLE + r"""
</head>
<body>
<div class="viz-root"><main>
  <div class="top">
    <div><h1 id="title">Mi cuenta</h1><p class="sub" id="who"></p></div>
    <div><a href="revistas">Revistas</a> · <a href="./">Dashboard</a> · <a href="logout">Salir</a></div>
  </div>

  <section class="card" id="admin" hidden>
    <h2>Usuarios</h2>
    <p class="note">Los usuarios nuevos pueden editar el catálogo. Reciben una contraseña temporal y la cambian por la suya al primer ingreso. Pasásela por un canal privado: se muestra una sola vez.</p>
    <form class="inline" id="new">
      <div style="flex:1"><label for="nu">Usuario nuevo</label>
        <input id="nu" placeholder="ej.: maria.gomez" autocapitalize="none" spellcheck="false" required style="width:100%"></div>
      <button class="button primary" type="submit">Crear usuario</button>
    </form>
    <div class="msg" id="new-msg" role="status"></div>
    <div id="secret" class="card" style="background:var(--page)" hidden></div>
    <table style="margin-top:10px">
      <thead><tr><th>Usuario</th><th>Rol</th><th>Estado</th><th>Creado</th><th>Último ingreso</th><th></th></tr></thead>
      <tbody id="list"></tbody>
    </table>
    <div class="msg" id="list-msg" role="status"></div>
  </section>

  <section class="card">
    <h2>Cambiar mi contraseña</h2>
    <form id="pw" style="max-width:360px">
      <input type="text" autocomplete="username" id="pw-user" hidden>
      <label for="cur">Contraseña actual</label><input id="cur" type="password" autocomplete="current-password" required>
      <label for="np1">Nueva contraseña (8 o más caracteres)</label><input id="np1" type="password" autocomplete="new-password" minlength="8" required>
      <label for="np2">Repetila</label><input id="np2" type="password" autocomplete="new-password" minlength="8" required>
      <button class="button primary" type="submit">Cambiar contraseña</button>
      <div class="msg" id="pw-msg" role="status"></div>
    </form>
  </section>
</main></div>
<script>
""" + SCRIPT_COMMON + r"""
let me = null;
const STATE = u => !u.activo ? '<span class="tag off">Desactivado</span>'
  : u.debe_cambiar ? '<span class="tag off">Falta crear su contraseña</span>' : '<span class="tag">Activo</span>';
const date = s => s ? esc(s.slice(0, 16)) + " UTC" : "—";

async function load() {
  const r = await post("api/usuarios/lista", {});
  if (!r.ok) return say($("list-msg"), r.data.error || "No se pudo cargar la lista.");
  $("list").innerHTML = r.data.usuarios.map(u => {
    const self = u.usuario === me.usuario, name = esc(u.usuario);
    const actions = self || u.rol === "superadmin" ? "" :
      `<button class="button small" data-act="restablecer" data-u="${name}">Restablecer contraseña</button>
       <button class="button small" data-act="activo" data-on="${u.activo ? 0 : 1}" data-u="${name}">${u.activo ? "Desactivar" : "Activar"}</button>
       <button class="button small" data-act="borrar" data-u="${name}">Borrar</button>`;
    return `<tr><td><b>${name}</b>${self ? " (vos)" : ""}</td><td>${u.rol === "superadmin" ? "Superadmin" : "Editor"}</td>
      <td>${STATE(u)}</td><td>${date(u.creado_en)}${u.creado_por ? `<br><span class="note">por ${esc(u.creado_por)}</span>` : ""}</td>
      <td>${date(u.ultimo_ingreso)}</td><td class="actions">${actions}</td></tr>`;
  }).join("");
}

function showSecret(user, password, verb) {
  const box = $("secret"); box.hidden = false;
  box.innerHTML = `<b>${esc(user)}</b> ${verb}. Contraseña temporal: <span class="secret">${esc(password)}</span>
    <button class="button small" id="copy">Copiar</button> <button class="button small" id="hide">Ocultar</button>
    <p class="note" style="margin:8px 0 0">Al ingresar en <b>${esc(location.origin)}/login</b> se le va a pedir que elija su propia contraseña. No se vuelve a mostrar.</p>`;
  $("copy").onclick = () => navigator.clipboard.writeText(password).then(() => $("copy").textContent = "Copiada");
  $("hide").onclick = () => { box.hidden = true; box.innerHTML = ""; };
}

$("new").addEventListener("submit", async ev => {
  ev.preventDefault();
  const r = await post("api/usuarios/crear", {usuario: $("nu").value});
  if (!r.ok) return say($("new-msg"), r.data.error);
  say($("new-msg"), "", true); $("nu").value = "";
  showSecret(r.data.usuario, r.data.clave_temporal, "fue creado");
  load();
});

$("list").addEventListener("click", async ev => {
  const b = ev.target.closest("button[data-act]"); if (!b) return;
  const user = b.dataset.u, act = b.dataset.act;
  const ask = {restablecer: `¿Restablecer la contraseña de ${user}? Va a tener que elegir una nueva al ingresar.`,
               borrar: `¿Borrar al usuario ${user}? No se puede deshacer.`}[act];
  if (ask && !confirm(ask)) return;
  const r = await post("api/usuarios/" + act, {usuario: user, activo: b.dataset.on === "1"});
  if (!r.ok) return say($("list-msg"), r.data.error);
  say($("list-msg"), "", true);
  if (act === "restablecer") showSecret(user, r.data.clave_temporal, "tiene una contraseña nueva");
  load();
});

$("pw").addEventListener("submit", async ev => {
  ev.preventDefault();
  if ($("np1").value !== $("np2").value) return say($("pw-msg"), "Las dos contraseñas nuevas no coinciden.");
  const r = await post("api/cuenta/clave", {actual: $("cur").value, nueva: $("np1").value});
  if (!r.ok) return say($("pw-msg"), r.data.error);
  $("pw").reset(); say($("pw-msg"), "Contraseña cambiada. Las otras sesiones abiertas se cerraron.", true);
});

fetch("api/session", {cache: "no-store"}).then(r => r.json()).then(s => {
  if (!s.user) { location.href = "login?next=" + encodeURIComponent("/usuarios"); return; }
  me = {usuario: s.user, rol: s.rol};
  $("pw-user").value = s.user;
  $("who").textContent = `Ingresaste como ${s.user} (${s.rol === "superadmin" ? "superadministrador" : "editor"}).`;
  if (s.rol === "superadmin") { $("title").textContent = "Usuarios"; $("admin").hidden = false; load(); }
});
</script>
</body>
</html>
"""
