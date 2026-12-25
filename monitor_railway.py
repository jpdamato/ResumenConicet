"""
Who is using the site on Railway: a summary of its HTTP logs.

    python monitor_railway.py                 # last 24 hours
    python monitor_railway.py --since 7d
    python monitor_railway.py --since 1h --watch 300    # again every 5 minutes

Needs the Railway CLI, logged in and linked to the project (run it from this folder).
Visitors are counted by IP + browser and only as a number: no IP is printed or saved.

Where they come from (country, province, city) is looked up on this machine, in the free
DB-IP Lite database, so no visitor's IP is sent anywhere (needs: pip install maxminddb):
    geo/dbip-city-lite.mmdb      from https://db-ip.com/db/download/ip-to-city-lite (CC BY 4.0)
"""
import argparse
import collections
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

PAGES = {"/": "Dashboard", "/revistas": "Revistas", "/login": "Ingresar", "/usuarios": "Usuarios"}


PAGE = 5000                      # the most Railway returns per call
GEO_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geo", "dbip-city-lite.mmdb")


class Geo:
    """IP -> (country, region, city), offline. Without the database, every place is unknown."""

    def __init__(self, path=GEO_DB):
        self.reader = None
        try:
            import maxminddb
            self.reader = maxminddb.open_database(path)
        except (ImportError, OSError, ValueError):
            pass
        self.cache = {}

    def place(self, ip):
        if ip not in self.cache:
            found = None
            if self.reader and ip:
                try:
                    found = self.reader.get(ip)
                except ValueError:
                    pass
            found = found or {}
            label = lambda part: (part.get("names") or {}).get("es") or (part.get("names") or {}).get("en")
            country = label(found.get("country") or {})
            region = label((found.get("subdivisions") or [{}])[0])
            city = label(found.get("city") or {})
            self.cache[ip] = (country or "Desconocido", region or "", city or "")
        return self.cache[ip]


def fetch(service, since, lines):
    """Every HTTP log row since then (up to lines), in pages of PAGE going back in time."""
    railway = shutil.which("railway") or shutil.which("railway.cmd")
    if not railway:
        raise SystemExit("No encuentro la CLI de Railway (railway).")
    rows, seen, until = [], set(), None
    while len(rows) < lines:
        command = [railway, "logs", "--service", service, "--http", "--since", since,
                   "--lines", str(PAGE), "--json"] + (["--until", until] if until else [])
        out = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        page = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("requestId") not in seen:
                    seen.add(row.get("requestId"))
                    page.append(row)
        if not page and out.returncode and not rows:
            raise SystemExit((out.stdout + out.stderr).strip() or "railway logs falló")
        rows.extend(page)
        if len(page) < PAGE // 2 or not page:
            break
        until = min(r["timestamp"] for r in page)
    return rows[:lines]


def device(ua):
    ua = ua or ""
    if not ua or "bot" in ua.lower() or "spider" in ua.lower() or "crawl" in ua.lower():
        return "bot/otro"
    if "python-requests" in ua or "curl" in ua.lower():
        return "script"
    return "móvil" if "Mobile" in ua or "Android" in ua else "escritorio"


def local(ts):
    return datetime.fromisoformat(ts[:19]).replace(tzinfo=timezone.utc).astimezone()


def report(rows, since, limit, geo=None, cities_shown=15):
    if not rows:
        print(f"Sin pedidos en las últimas {since}.")
        return
    rows.sort(key=lambda r: r["timestamp"])
    visitors = {(r.get("srcIp"), r.get("clientUa")) for r in rows}
    views = [r for r in rows if r.get("path") in PAGES and r.get("method") == "GET"]
    viewers = {(r.get("srcIp"), r.get("clientUa")) for r in views}
    api = [r for r in rows if r.get("path", "").startswith("/api/")]
    errors = [r for r in rows if r.get("httpStatus", 0) >= 500]
    denied = [r for r in rows if r.get("httpStatus") in (401, 403, 429)]
    durations = [r["totalDuration"] for r in api if isinstance(r.get("totalDuration"), int)]
    first, last = local(rows[0]["timestamp"]), local(rows[-1]["timestamp"])

    print(f"Railway · últimas {since} · {first:%d/%m %H:%M} a {last:%d/%m %H:%M} (hora local)")
    if len(rows) >= limit:
        print(f"  (se leyeron {limit:,} pedidos, el máximo: subí --lines para ver todo)")
    print(f"  Pedidos totales     {len(rows):>8,}")
    print(f"  Visitantes          {len(visitors):>8,}   (IP + navegador distintos)")
    print(f"  Páginas vistas      {len(views):>8,}   por {len(viewers):,} visitantes")
    print(f"  Consultas a la API  {len(api):>8,}")
    if durations:
        q = statistics.quantiles(durations, n=20) if len(durations) > 1 else durations * 19
        print(f"  Demora de la API    mediana {statistics.median(durations):,.0f} ms · 95 % < {q[-1]:,.0f} ms")
    print(f"  Errores del servidor (5xx) {len(errors):,}   ·   accesos rechazados (401/403/429) {len(denied):,}")

    print("\n  Páginas")
    for path, n in collections.Counter(r["path"] for r in views).most_common():
        print(f"    {PAGES[path]:<12} {n:>6,}")
    print("\n  Lo más consultado")
    for path, n in collections.Counter(r.get("path") for r in api).most_common(8):
        print(f"    {path:<28} {n:>6,}")
    print("\n  Dispositivos (visitantes)")
    for kind, n in collections.Counter(device(ua) for _, ua in visitors).most_common():
        print(f"    {kind:<12} {n:>6,}")
    if geo and geo.reader:
        places = {v: geo.place(v[0]) for v in visitors if device(v[1]) not in ("bot/otro", "script")}
        print("\n  Origen de los visitantes (sin bots ni scripts)")
        for country, n in collections.Counter(p[0] for p in places.values()).most_common(10):
            print(f"    {country[:34]:<34} {n:>5,}")
        print("\n  Ciudades")
        cities = collections.Counter(f"{p[2]}, {p[1]}" if p[1] and p[1] != p[2] else p[2] or p[1]
                                     for p in places.values() if p[2] or p[1])
        for city, n in cities.most_common(cities_shown or None):
            print(f"    {city[:40]:<40} {n:>5,}")
        print("    (ubicación aproximada: es la del proveedor de internet, no la de la persona)")
    else:
        print("\n  (Para ver el origen: pip install maxminddb y la base en geo/dbip-city-lite.mmdb)")
    print("\n  Por hora (pedidos · visitantes)")
    by_hour = collections.defaultdict(list)
    for r in rows:
        by_hour[local(r["timestamp"]).strftime("%d/%m %H h")].append(r)
    top = max(len(v) for v in by_hour.values())
    for hour, items in by_hour.items():
        who = len({(r.get("srcIp"), r.get("clientUa")) for r in items})
        print(f"    {hour}  {len(items):>6,} · {who:>3}  {'█' * max(1, round(30 * len(items) / top))}")
    if errors:
        print("\n  Últimos errores 5xx")
        for r in errors[-5:]:
            print(f"    {local(r['timestamp']):%d/%m %H:%M}  {r.get('httpStatus')}  {r.get('method')} {r.get('path')}")
    logins = [r for r in rows if r.get("path") == "/api/login" and r.get("method") == "POST"]
    if logins:
        ok = sum(r.get("httpStatus") == 200 for r in logins)
        print(f"\n  Ingresos: {ok} correctos, {len(logins) - ok} fallidos o pendientes de clave nueva")


def main():
    parser = argparse.ArgumentParser(description="Resumen de las visitas al sitio en Railway.")
    parser.add_argument("--since", default="24h", help="1h, 24h, 7d... (default: %(default)s)")
    parser.add_argument("--service", default="web")
    parser.add_argument("--lines", type=int, default=20000, help="máximo de pedidos a leer")
    parser.add_argument("--ciudades", type=int, default=15, metavar="N",
                        help="cuántas ciudades mostrar (0: todas)")
    parser.add_argument("--watch", type=int, metavar="SEGUNDOS", help="repetir cada tantos segundos")
    args = parser.parse_args()
    geo = Geo()
    while True:
        report(fetch(args.service, args.since, args.lines), args.since, args.lines, geo, args.ciudades)
        if not args.watch:
            break
        sys.stdout.flush()
        time.sleep(args.watch)
        print("\n" + "-" * 60)


if __name__ == "__main__":
    main()
