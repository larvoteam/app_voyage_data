#!/usr/bin/env python3
"""Stations-service (amenity=fuel) d'un extrait OpenStreetMap exporté par osmium en GeoJSON (une ligne par objet)
-> une ligne JSON par station : {"i": "n123", "la": .., "lo": .., "cc": "DE", "t": {étiquettes utiles}}.
Le tri, le nettoyage et le découpage en carrés se font ensuite dans l'appli (tools/carburant/europe.py).
Usage : python3 compacte.py <entrée.geojsonseq> <code pays> >> sortie.jsonl"""
import json
import sys

SKIP = ("name:", "old_name", "alt_name", "official_name:", "brand:", "operator:", "source", "note", "fixme", "FIXME",
        "check_date", "survey", "wikipedia", "wikimedia", "image", "mapillary", "ref:", "description:")


def point(g):
    """Point : lui-même. Contour (station dessinée comme une surface) : le centre de son rectangle."""
    t, c = g["type"], g["coordinates"]
    if t == "Point":
        return c
    ring = {"LineString": c, "MultiLineString": c[0], "Polygon": c[0], "MultiPolygon": c[0][0]}.get(t) or []
    if not ring:
        return None
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]


def main():
    src, cc = sys.argv[1], sys.argv[2]
    n = 0
    with open(src, encoding="utf-8") as f:
        for line in f:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            o = json.loads(line)
            p = o.get("properties") or {}
            if p.get("amenity") != "fuel" or not o.get("geometry"):
                continue
            pt = point(o["geometry"])
            if not pt:
                continue
            lo, la = pt
            typ, oid = p.get("@type", "?")[:1], p.get("@id")
            tags = {k: v for k, v in p.items() if not k.startswith("@") and not k.startswith(SKIP) and k != "amenity"}
            print(json.dumps({"i": f"{typ}{oid}", "la": round(la, 6), "lo": round(lo, 6), "cc": cc, "t": tags}, ensure_ascii=False, separators=(",", ":")))
            n += 1
    print(f"{src} : {n} stations", file=sys.stderr)


if __name__ == "__main__":
    main()
