"""
The data a deployed server needs, in one file, and fetching it on the first start.

On your machine, pack the data (the database reduced with slim_database.py, and the
catalogue with your checks):

    python slim_database.py conicet.db conicet_slim.db
    python datos.py empaquetar datos.tar.gz --conicet conicet_slim.db --catalogo catalogo.db

Upload datos.tar.gz somewhere the server can download it (a GitHub release, a storage
bucket with a private link...) and set DATOS_URL to that address. On start, the container
runs `python datos.py preparar`: it downloads the file only if the data folder has no
conicet.db, and it never replaces a catalogo.db already there (it holds the checks made
on the site).
"""
import argparse
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request

DATA_DIR = os.environ.get("DATA_DIR", "/data")
NAMES = ("conicet.db", "catalogo.db", "textos.db")


def pack(target, conicet, catalogo=None, textos=None):
    with tarfile.open(target, "w:gz", compresslevel=6) as archive:
        for path, name in ((conicet, "conicet.db"), (catalogo, "catalogo.db"), (textos, "textos.db")):
            if path:
                print(f"{name} <- {path} ({os.path.getsize(path) / 2**20:,.0f} MB)", file=sys.stderr)
                archive.add(path, arcname=name)
    print(f"{target}: {os.path.getsize(target) / 2**20:,.0f} MB", file=sys.stderr)


def prepare(data_dir, url):
    os.makedirs(data_dir, exist_ok=True)
    if os.path.exists(os.path.join(data_dir, "conicet.db")):
        print(f"{data_dir}/conicet.db is there: nothing to download.", file=sys.stderr)
        return
    if not url:
        raise SystemExit(f"{data_dir}/conicet.db does not exist and DATOS_URL is not set. "
                         "See datos.py, or run dump_database.py with --db in that folder.")
    print("Downloading the data…", file=sys.stderr, flush=True)
    with tempfile.TemporaryDirectory(dir=data_dir) as work:
        archive_path = os.path.join(work, "datos.tar.gz")
        request = urllib.request.Request(url, headers={"User-Agent": "conicet-dashboard-deploy/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response, open(archive_path, "wb") as out:
            shutil.copyfileobj(response, out, 1 << 20)
        with tarfile.open(archive_path, "r:gz") as archive:
            for member in archive.getmembers():
                # Only the known files, flat: nothing written outside the data folder.
                if member.name not in NAMES or not member.isfile():
                    print(f"  skipped {member.name!r}", file=sys.stderr)
                    continue
                target = os.path.join(data_dir, member.name)
                if os.path.exists(target):
                    print(f"  kept the existing {member.name}", file=sys.stderr)
                    continue
                with archive.extractfile(member) as source, open(target + ".part", "wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
                os.replace(target + ".part", target)
                print(f"  {member.name}: {os.path.getsize(target) / 2**20:,.0f} MB", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pack or fetch the data of a deployed server.")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("empaquetar", help="pack the databases in one .tar.gz")
    p.add_argument("salida")
    p.add_argument("--conicet", required=True, help="the database (better reduced: slim_database.py)")
    p.add_argument("--catalogo", help="catalogo.db, with the checks made by hand")
    p.add_argument("--textos", help="textos.db (else the server builds it on its first start)")
    p = commands.add_parser("preparar", help="download DATOS_URL into DATA_DIR if it has no data")
    p.add_argument("--dir", default=DATA_DIR)
    args = parser.parse_args()
    if args.command == "empaquetar":
        pack(args.salida, args.conicet, args.catalogo, args.textos)
    else:
        prepare(args.dir, os.environ.get("DATOS_URL"))
