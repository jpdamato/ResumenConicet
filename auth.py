"""
Who may edit the catalogue (and, optionally, see the site).

Users live in their own SQLite file (usuarios.db by default), never in catalogo.db: that one
is packaged and shared, this one holds password hashes and stays where the server runs.

    superadmin   edits, and creates, resets, turns off and deletes users (page /usuarios)
    editor       edits

A user the superadmin creates gets a temporary password and must choose their own the first
time they sign in. Passwords are kept only as PBKDF2-SHA256 hashes.

The first superadmin comes from the environment, never from the code:
    SUPERADMIN="usuario:<hash>"   created when that user does not exist yet (its hash from
                                  `python auth.py hash`); later changes made on the site stay
    SITIO_PRIVADO=1               the whole site needs a user, not only editing
or, on this machine:  python auth.py superadmin <usuario> [--users usuarios.db]

Sessions are a cookie (HttpOnly, SameSite=Strict, Secure behind HTTPS) for SESSION_HOURS.
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone

SESSION_HOURS = 12
COOKIE = "sesion"
ROLES = ("superadmin", "editor")
ITERATIONS = 600_000
MIN_LENGTH = 8
USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{1,39}$")
MAX_FAILURES = 8                 # wrong passwords per user (or per address) ...
FAILURE_WINDOW = 15 * 60         # ... in this many seconds, then wait


class AuthError(Exception):
    """Something the person can fix: the message is shown to them."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- passwords

def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    b64 = lambda b: base64.b64encode(b).decode().rstrip("=")
    return f"pbkdf2_sha256${ITERATIONS}${b64(salt)}${b64(digest)}"


def verify_password(password, encoded):
    try:
        scheme, iterations, salt, digest = encoded.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        unb64 = lambda s: base64.b64decode(s + "=" * (-len(s) % 4))
        found = hashlib.pbkdf2_hmac("sha256", password.encode(), unb64(salt), int(iterations))
        return hmac.compare_digest(found, unb64(digest))
    except (ValueError, AttributeError):
        return False


# Checked when the user does not exist, so that takes as long as a wrong password.
_DUMMY = hash_password(secrets.token_urlsafe(16))


def check_new_password(password, username):
    if not isinstance(password, str) or len(password) < MIN_LENGTH:
        raise AuthError(f"La contraseña debe tener al menos {MIN_LENGTH} caracteres.")
    if len(password) > 200:
        raise AuthError("La contraseña es demasiado larga.")
    if username and password.strip().lower() == username.lower():
        raise AuthError("La contraseña no puede ser igual al usuario.")


def temporary_password():
    return secrets.token_urlsafe(9)          # 12 characters


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- the users file

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    usuario       TEXT PRIMARY KEY,
    hash          TEXT NOT NULL,
    rol           TEXT NOT NULL CHECK (rol IN ('superadmin', 'editor')),
    debe_cambiar  INTEGER NOT NULL DEFAULT 1,
    activo        INTEGER NOT NULL DEFAULT 1,
    creado_en     TEXT NOT NULL,
    creado_por    TEXT,
    ultimo_ingreso TEXT
);
"""


class Users:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def get(self, username):
        with self.connect() as db:
            row = db.execute("SELECT * FROM usuarios WHERE usuario = ?", (username,)).fetchone()
        return dict(row) if row else None

    def any_active(self):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM usuarios WHERE activo = 1 LIMIT 1").fetchone() is not None

    def list(self):
        with self.connect() as db:
            rows = db.execute("SELECT usuario, rol, debe_cambiar, activo, creado_en, creado_por, "
                              "ultimo_ingreso FROM usuarios ORDER BY rol DESC, usuario").fetchall()
        return [dict(r) for r in rows]

    def add(self, username, password_hash, role, must_change, created_by):
        with self.lock, self.connect() as db:
            try:
                db.execute("INSERT INTO usuarios (usuario, hash, rol, debe_cambiar, creado_en, creado_por) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (username, password_hash, role, int(must_change), now(), created_by))
            except sqlite3.IntegrityError:
                raise AuthError(f"Ya existe el usuario «{username}».") from None

    def update(self, username, **fields):
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.lock, self.connect() as db:
            db.execute(f"UPDATE usuarios SET {cols} WHERE usuario = ?", (*fields.values(), username))

    def delete(self, username):
        with self.lock, self.connect() as db:
            db.execute("DELETE FROM usuarios WHERE usuario = ?", (username,))

    def active_superadmins(self):
        with self.connect() as db:
            return db.execute("SELECT COUNT(*) FROM usuarios WHERE rol = 'superadmin' AND activo = 1"
                              ).fetchone()[0]


def clean_username(value):
    username = value.strip().lower() if isinstance(value, str) else ""
    if not USERNAME.match(username):
        raise AuthError("El usuario debe tener de 2 a 40 caracteres: letras minúsculas, números, «.», «_» o «-».")
    return username


# ---------------------------------------------------------------- sign in, sessions, admin

class Auth:
    def __init__(self, users=None, private=False, open_editing=False):
        """users: a Users file (None: nobody signs in).
        open_editing: nobody can sign in and only this machine reaches the server, so anyone may edit."""
        self.users = users
        self.private_wanted = private
        self.open_editing = open_editing
        self.sessions = {}            # token -> (username, expiry)
        self.failures = {}            # key -> [times]
        self.lock = threading.Lock()

    @classmethod
    def from_environment(cls, users_path, local):
        users = Users(users_path)
        seed = os.environ.get("SUPERADMIN", "").strip()
        if seed:
            name, _, encoded = seed.partition(":")
            name = clean_username(name)
            if not encoded.startswith("pbkdf2_sha256$"):
                raise SystemExit("SUPERADMIN must be usuario:<hash>; make the hash with: python auth.py hash")
            if users.get(name) is None:
                users.add(name, encoded, "superadmin", False, "SUPERADMIN")
        private = os.environ.get("SITIO_PRIVADO", "").strip().lower() in ("1", "si", "sí", "true", "yes")
        return cls(users, private, open_editing=local)

    # -- what the site does

    @property
    def has_users(self):
        return self.users is not None and self.users.any_active()

    @property
    def private(self):
        return self.private_wanted and self.has_users

    @property
    def mode(self):
        if self.has_users:
            return "usuarios"
        return "abierto" if self.open_editing else "solo lectura"

    def can_edit(self, user):
        if user is not None:
            return True
        return self.open_editing and not self.has_users

    @staticmethod
    def is_superadmin(user):
        return user is not None and user["rol"] == "superadmin"

    # -- signing in

    def _too_many(self, keys):
        cutoff = time.time() - FAILURE_WINDOW
        with self.lock:
            for key in keys:
                recent = [t for t in self.failures.get(key, ()) if t > cutoff]
                self.failures[key] = recent
                if len(recent) >= MAX_FAILURES:
                    return True
        return False

    def _failed(self, keys):
        with self.lock:
            for key in keys:
                self.failures.setdefault(key, []).append(time.time())

    def login(self, username, password, new_password=None, address=""):
        """A session token, or AuthError. With a temporary password the user must send
        new_password too: until then the answer is AuthError(status=409)."""
        if self.users is None:
            raise AuthError("No hay usuarios en este sitio.", 404)
        username = username.strip().lower() if isinstance(username, str) else ""
        keys = ("u:" + username, "a:" + address)
        if self._too_many(keys):
            raise AuthError("Demasiados intentos fallidos. Probá de nuevo en 15 minutos.", 429)
        record = self.users.get(username) if username else None
        right = verify_password(password if isinstance(password, str) else "",
                                record["hash"] if record else _DUMMY)
        if not record or not right or not record["activo"]:
            self._failed(keys)
            raise AuthError("Usuario o contraseña incorrectos.", 401)
        if record["debe_cambiar"]:
            if not new_password:
                raise AuthError("Es tu primer ingreso: elegí tu contraseña.", 409)
            check_new_password(new_password, username)
            if new_password == password:
                raise AuthError("Elegí una contraseña distinta de la temporal.")
            self.users.update(username, hash=hash_password(new_password), debe_cambiar=0)
            self.drop_sessions(username)
        self.users.update(username, ultimo_ingreso=now())
        with self.lock:
            self.failures.pop(keys[0], None)
        return self.start(username)

    def change_password(self, user, current, new_password):
        record = self.users.get(user["usuario"])
        if not record or not verify_password(current if isinstance(current, str) else "", record["hash"]):
            raise AuthError("La contraseña actual no es correcta.", 401)
        check_new_password(new_password, record["usuario"])
        self.users.update(record["usuario"], hash=hash_password(new_password), debe_cambiar=0)
        self.drop_sessions(record["usuario"])
        return self.start(record["usuario"])

    # -- sessions

    def start(self, username):
        token = secrets.token_urlsafe(32)
        with self.lock:
            t = time.time()
            self.sessions = {k: s for k, s in self.sessions.items() if s[1] > t}
            self.sessions[token] = (username, t + SESSION_HOURS * 3600)
        return token

    def end(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def drop_sessions(self, username):
        with self.lock:
            self.sessions = {k: s for k, s in self.sessions.items() if s[0] != username}

    def user(self, cookie_header):
        """{usuario, rol} of a live session whose user is still active, else None."""
        token = self.token(cookie_header)
        with self.lock:
            session = self.sessions.get(token)
        if not session or session[1] <= time.time() or self.users is None:
            return None
        record = self.users.get(session[0])
        if not record or not record["activo"] or record["debe_cambiar"]:
            return None
        return {"usuario": record["usuario"], "rol": record["rol"]}

    @staticmethod
    def token(cookie_header):
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE:
                return value
        return None

    # -- what only a superadmin does

    def admin(self, user, action, data):
        if not self.is_superadmin(user):
            raise AuthError("Solo el superadministrador gestiona usuarios.", 403)
        if action == "lista":
            return {"usuarios": self.users.list()}
        username = clean_username(data.get("usuario"))
        if action == "crear":
            temporary = temporary_password()
            self.users.add(username, hash_password(temporary), "editor", True, user["usuario"])
            return {"usuario": username, "clave_temporal": temporary}
        record = self.users.get(username)
        if record is None:
            raise AuthError(f"No existe el usuario «{username}».", 404)
        last = record["rol"] == "superadmin" and self.users.active_superadmins() <= 1
        if action == "restablecer":
            if username == user["usuario"]:
                raise AuthError("Para tu propia contraseña usá «Cambiar mi contraseña».")
            temporary = temporary_password()
            self.users.update(username, hash=hash_password(temporary), debe_cambiar=1)
            self.drop_sessions(username)
            return {"usuario": username, "clave_temporal": temporary}
        if action == "activo":
            active = bool(data.get("activo"))
            if not active and (username == user["usuario"] or last):
                raise AuthError("No podés desactivar al único superadministrador ni a vos mismo.")
            self.users.update(username, activo=int(active))
            if not active:
                self.drop_sessions(username)
            return {"usuario": username, "activo": active}
        if action == "borrar":
            if username == user["usuario"] or last:
                raise AuthError("No podés borrar al único superadministrador ni a vos mismo.")
            self.users.delete(username)
            self.drop_sessions(username)
            return {"usuario": username, "borrado": True}
        raise AuthError("Acción desconocida.", 404)


def main():
    import argparse
    import getpass
    parser = argparse.ArgumentParser(description="Usuarios del sitio.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hash", help="hash de una contraseña, para la variable SUPERADMIN")
    sa = sub.add_parser("superadmin", help="crea un superadministrador (o le cambia la contraseña)")
    sa.add_argument("usuario")
    sa.add_argument("--users", default="usuarios.db")
    args = parser.parse_args()
    # AUTH_PASSWORD lets a script pass it without a terminal; never put it in a command line.
    password = os.environ.get("AUTH_PASSWORD") or getpass.getpass("Contraseña: ")
    if args.command == "hash":
        check_new_password(password, "")
        print(hash_password(password))
        return
    name = clean_username(args.usuario)
    check_new_password(password, name)
    users = Users(args.users)
    if users.get(name):
        users.update(name, hash=hash_password(password), rol="superadmin", debe_cambiar=0, activo=1)
        print(f"{name}: contraseña cambiada (superadmin).")
    else:
        users.add(name, hash_password(password), "superadmin", False, "consola")
        print(f"{name}: creado como superadmin.")


if __name__ == "__main__":
    try:
        main()
    except AuthError as exc:
        raise SystemExit(str(exc))
