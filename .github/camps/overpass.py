#!/usr/bin/env python3
"""Campings et aires de camping-car gratuits d'un pays par Overpass (OpenStreetMap), découpés exactement à la frontière :
tourism=camp_site|caravan_site avec fee=no seulement (pas de camping sauvage ni de spots improvisés).
Sortie : une ligne JSON par lieu : {"i": "n123", "la", "lo", "cc": "FR", "t": {étiquettes utiles}}.
Usage : python3 overpass.py <code ISO du pays, ou d'une subdivision : US-CA> >> camps.jsonl   (date des données écrite sur la sortie d'erreur)"""
import datetime
import json
import sys
import time
import urllib.parse
import urllib.request

SERVEURS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]  # pas maps.mail.ru : données de mai 2026
UA = "Mundoo-app/1.0 (+https://github.com/larvoteam/app_voyage_data)"
SKIP = ("name:", "old_name", "alt_name", "official_name:", "brand:", "operator:", "source", "note", "fixme", "FIXME",
        "check_date", "survey", "wikipedia", "wikimedia", "image", "mapillary", "ref:", "description:")


# territoires américains : ils ont leur code pays (PR, GU…) mais pas de frontière de niveau 2 dans OSM
TERRITOIRES = {"PR": "US-PR", "GU": "US-GU", "VI": "US-VI", "AS": "US-AS", "MP": "US-MP", "UM": "US-UM"}


SANS_NIVEAU_2 = {"HK", "MO", "RE", "YT", "GP", "MQ", "GF", "PM", "BL", "MF", "NC", "PF", "WF", "AW", "CW", "SX", "BQ", "GL",
                 "BM", "KY", "VG", "TC", "MS", "AI", "FK", "SH", "IO", "CK", "NU", "TK", "NF", "CX", "CC", "EH"}


def demande(cc: str) -> dict:
    # « US-CA » : une subdivision (État, province) pour les grands pays ; sinon le pays entier
    sub = TERRITOIRES.get(cc, cc)
    # Hong Kong, Macao (niveau 3 sous la Chine), territoires d'outre-mer français, néerlandais, britanniques, Groenland :
    # pas de frontière de niveau 2 à leur code -> sans admin_level
    niveau = "" if cc in SANS_NIVEAU_2 else "[admin_level=2]"
    zone = f'area["ISO3166-2"="{sub}"]' if "-" in sub else f'area["ISO3166-1"="{cc}"]{niveau}'
    T = '["tourism"~"^(camp_site|caravan_site)$"]'
    # seulement les campings et aires officiellement gratuits (fee=no) ; pas de camping sauvage ni de spots improvisés
    # (choix de Sebastien, 8 décembre 2026 : ne rien proposer qui puisse être interdit selon les règles locales)
    q = f'[out:json][timeout:600];{zone}->.a;nwr{T}["fee"="no"](area.a);out center tags;'
    err = None
    for essai in range(12):
        url = SERVEURS[essai % len(SERVEURS)]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=700) as r:
                j = json.load(r)
            if "remark" in j and "runtime error" in j["remark"]:
                raise RuntimeError(j["remark"][:200])
            # certains serveurs ont une base ancienne ou abîmée (Royaume-Uni à 30 stations, Suisse à 0, données de juillet) :
            # on refuse une base de plus de 10 jours ou une réponse vide, et on essaie le serveur suivant
            base = (j.get("osm3s") or {}).get("timestamp_osm_base", "")
            try:
                age = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(base.replace("Z", "+00:00"))).days
            except ValueError:
                age = 999
            if age > 10:
                raise RuntimeError(f"données trop anciennes ({base or 'date inconnue'})")
            if "elements" not in j:
                raise RuntimeError("réponse sans éléments")
            j["serveur"] = url
            return j
        except Exception as e:  # serveur occupé : on essaie le suivant, puis on attend
            err = e
            print(f"{cc} : {url} -> {e}", file=sys.stderr)
            time.sleep(min(20 * (essai + 1), 120))
    raise SystemExit(f"{cc} : échec ({err})")


def main():
    cc = sys.argv[1]
    j = demande(cc)
    n = 0
    for o in j.get("elements", []):
        t = o.get("tags") or {}
        if t.get("tourism") not in ("camp_site", "caravan_site"):
            continue
        c = o if "lat" in o else o.get("center")
        if not c:
            continue
        tags = {k: v for k, v in t.items() if not k.startswith(SKIP)}
        print(json.dumps({"i": o["type"][0] + str(o["id"]), "la": round(c["lat"], 6), "lo": round(c["lon"], 6), "cc": cc, "t": tags},
                         ensure_ascii=False, separators=(",", ":")))
        n += 1
    print(f"{cc} {(j.get('osm3s') or {}).get('timestamp_osm_base', '')} : {n} lieux gratuits ({j['serveur']})", file=sys.stderr)



if __name__ == "__main__":
    main()
