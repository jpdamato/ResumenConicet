"""
Who may edit the catalogue (and, optionally, see the site).

Configured with environment variables, never in the code:
    EDITORES="ana:clave larga;juan:otra clave"   users who may edit (user:password, ';' between)
    SITIO_PRIVADO=1                              the whole site needs a user, not only editing

/login asks for the user with the browser's own dialog (HTTP Basic) and then keeps a session
cookie (HttpOnly, SameSite=Strict, Secure behind HTTPS) for SESSION_HOURS.
"""
import hmac
import os
import secrets
import threading
import time

SESSION_HOURS = 12
COOKIE = "sesion"


def parse_users(text):
    users = {}
    for entry in (text or "").replace("\n", ";").split(";"):
        user, sep, password = entry.strip().partition(":")
        if user and sep and password:
            users[user.strip()] = password
    return users


class Auth:
    def __init__(self, users=None, private=False, open_editing=False):
        """open_editing: no users and only reachable from this machine, so anyone may edit."""
        self.users = users or {}
        self.private = private and bool(self.users)
        self.open_editing = open_editing and not self.users
        self.sessions = {}            # token -> (user, expiry)
        self.lock = threading.Lock()

    @classmethod
    def from_environment(cls, local):
        return cls(parse_users(os.environ.get("EDITORES")),
                   os.environ.get("SITIO_PRIVADO", "").strip().lower() in ("1", "si", "sí", "true", "yes"),
                   open_editing=local)

    @property
    def mode(self):
        if self.users:
            return "usuarios"
        return "abierto" if self.open_editing else "solo lectura"

    def check_basic(self, header):
        """The user of an "Authorization: Basic ..." header, if the password is right."""
        import base64
        if not header or not header.startswith("Basic "):
            return None
        try:
            user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except ValueError:
            return None
        expected = self.users.get(user)
        # compare_digest on bytes: the time taken does not tell how much of the password matched.
        if expected is not None and hmac.compare_digest(password.encode(), expected.encode()):
            return user
        return None

    def start(self, user):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.sessions = {t: s for t, s in self.sessions.items() if s[1] > now}
            self.sessions[token] = (user, now + SESSION_HOURS * 3600)
        return token

    def end(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def user(self, cookie_header):
        token = self.token(cookie_header)
        with self.lock:
            session = self.sessions.get(token)
        if session and session[1] > time.time():
            return session[0]
        return None

    @staticmethod
    def token(cookie_header):
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE:
                return value
        return None

    def can_edit(self, user):
        return self.open_editing or (user is not None and user in self.users)
