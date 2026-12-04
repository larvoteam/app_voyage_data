#!/usr/bin/env python3
"""Prix des stations-service du Mexique pour l'appli Mundoo (0.59.0).

Source : Comisión Nacional de Energía (CNE, ex-CRE), données ouvertes publiées chaque jour :
  publicacionexterna.azurewebsites.net/publicaciones/places (stations : nom légal, coordonnées)
  publicacionexterna.azurewebsites.net/publicaciones/prices (prix déclarés : regular = Magna 87, premium = 91+, diesel)
Chaque station officielle reçoit la marque, les horaires et l'adresse de la station OpenStreetMap la plus proche (moins de
120 m, carrés v2/carbu de main), et la subdivision (MX-CMX…) de la plus proche à moins de 40 km (fuseau horaire).
Sortie : <dossier>/mx/index.json et <dossier>/mx/c/<lat>_<lon>.json (carrés de 1°, comme v2/carbu).
Ligne : id|lat|lon|nom|marque|horaires|adresse|ville|cc|regular|premium|diesel (prix en pesos, vides si absents).
Usage : mexique.py places.xml prices.xml <dépôt avec v2/carbu> <dossier de sortie>
"""
import hashlib, json, math, re, sys, datetime
import xml.etree.ElementTree as ET
from pathlib import Path

places_f, prices_f, repo, out = sys.argv[1:5]
out = Path(out) / "mx"
(out / "c").mkdir(parents=True, exist_ok=True)

# stations OSM du Mexique (pour la marque, les horaires, l'adresse et la subdivision)
grid = {}
for f in (Path(repo) / "v2/carbu/c").glob("*.json"):
    la0, lo0 = map(int, f.stem.split("_"))
    if not (14 <= la0 <= 32 and -119 <= lo0 <= -86):
        continue
    for line in json.loads(f.read_text())["s"]:
        p = line.split("|")
        if len(p) < 10 or not p[9].startswith("MX"):
            continue
        la, lo = float(p[1]), float(p[2])
        grid.setdefault((math.floor(la * 10), math.floor(lo * 10)), []).append((la, lo, p))


def dist(a, b, c, d):
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2))
    return 6371000 * math.hypot(x, math.radians(c - a))


def proche(la, lo, rmax):
    best, bd = None, rmax
    r = max(1, math.ceil(rmax / 11000))
    A, B = math.floor(la * 10), math.floor(lo * 10)
    for i in range(A - r, A + r + 1):
        for j in range(B - r, B + r + 1):
            for q in grid.get((i, j), ()):
                d = dist(la, lo, q[0], q[1])
                if d < bd:
                    best, bd = q, d
    return best


LEGAL = re.compile(r"[\s,.]*(?:S\.?\s*A\.?\s*P?\.?\s*I?\.?\s+DE\s+C\.?\s*V\.?|S\.?\s+DE\s+R\.?\s*L\.?(?:\s+(?:MI\s+|DE\s+)?C\.?\s*V\.?)?|S\.?\s*A\.?|S\.?\s*C\.?)\s*$", re.I)


def nom_court(n):
    n = re.sub(r"\s+", " ", n or "").strip().strip(",")
    for _ in range(2):
        n = LEGAL.sub("", n).strip().strip(",")
    return n


prix = {}
for pl in ET.parse(prices_f).getroot().iter("place"):
    d = prix.setdefault(pl.get("place_id"), {})
    for g in pl.iter("gas_price"):
        try:
            v = float(g.text)
        except (TypeError, ValueError):
            continue
        if 5 < v < 60:
            d[g.get("type")] = v

tiles, n = {}, 0
for pl in ET.parse(places_f).getroot().iter("place"):
    pid = pl.get("place_id")
    pr = prix.get(pid)
    if not pr:
        continue
    try:
        lo, la = float(pl.findtext("location/x")), float(pl.findtext("location/y"))
    except (TypeError, ValueError):
        continue
    if not (14 < la < 33 and -118.5 < lo < -86):
        continue
    nom = nom_court(pl.findtext("name"))
    q = proche(la, lo, 120)
    marque, oh, adr, ville = (q[2][4] or q[2][3], q[2][5], q[2][6], q[2][7]) if q else ("", "", "", "")
    qc = q or proche(la, lo, 40000)
    cc = qc[2][9] if qc else "MX"
    f = lambda t: ("%g" % pr[t]) if t in pr else ""
    line = "|".join(str(x).replace("|", " ") for x in [pid, f"{la:.5f}", f"{lo:.5f}", nom, marque, oh, adr, ville, cc, f("regular"), f("premium"), f("diesel")])
    tiles.setdefault(f"{math.floor(la)}_{math.floor(lo)}", []).append(line)
    n += 1

maj = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
idx = {"v": 1, "maj": maj, "n": n, "c": {}, "_note": "Prix des stations du Mexique : Comisión Nacional de Energía (données ouvertes), marques et horaires : © contributeurs OpenStreetMap (ODbL)."}
for k, lines in sorted(tiles.items()):
    body = json.dumps({"d": maj, "s": sorted(lines)}, separators=(",", ":"), ensure_ascii=False)
    (out / "c" / f"{k}.json").write_text(body)
    idx["c"][k] = hashlib.sha1(body.encode()).hexdigest()[:8]
(out / "index.json").write_text(json.dumps(idx, separators=(",", ":"), ensure_ascii=False))
avec = sum(1 for ls in tiles.values() for l in ls if l.split("|")[4])
print(f"Mexique : {n} stations avec prix, {len(tiles)} carrés, {avec} avec marque OSM ({100 * avec / max(n, 1):.0f} %)")
