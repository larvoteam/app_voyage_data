#!/usr/bin/env python3
"""Lieux « Pratique » d'un pays par Overpass (OpenStreetMap), découpés exactement à la frontière, pour l'onglet « Pratique »
d'« Autour de moi » (appli Mundoo, 0.84.0) : toilettes, distributeurs de billets, pharmacies, eau potable, laveries, Wi-Fi gratuit.
Sortie : une ligne JSON par lieu : {"i": "n123", "la", "lo", "cc": "FR", "k": "t|a|p|e|l|w", "t": {étiquettes utiles}}.
Un même objet peut donner plusieurs lignes (un café avec Wi-Fi et des toilettes publiques, une banque avec un distributeur…).
Usage : python3 overpass.py <code ISO du pays, ou d'une subdivision : US-CA> >> pratique.jsonl   (date sur la sortie d'erreur)"""
import datetime
import json
import sys
import time
import urllib.parse
import urllib.request

SERVEURS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]  # pas maps.mail.ru : données de mai 2026
UA = "Mundoo-app/1.0 (+https://github.com/larvoteam/app_voyage_data)"
# seulement ce que l'appli affiche (le reste alourdirait les carrés)
GARDE = {"name", "name:fr", "name:en", "amenity", "shop", "opening_hours", "fee", "charge", "wheelchair", "unisex", "changing_table",
         "drinking_water", "operator", "brand", "phone", "contact:phone", "addr:street", "addr:housenumber", "addr:city",
         "internet_access", "internet_access:fee", "self_service", "cash_in", "currency:EUR", "atm", "dispensing", "access", "seasonal"}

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
    q = (f'[out:json][timeout:900][maxsize:2000000000];{zone}->.a;('
         'nwr["amenity"~"^(toilets|atm|pharmacy|drinking_water)$"](area.a);'
         'nwr["amenity"="bank"]["atm"="yes"](area.a);'
         'nwr["amenity"="fountain"]["drinking_water"="yes"](area.a);'
         'nwr["shop"="laundry"](area.a);'
         'nwr["internet_access"~"^(wlan|wifi|yes|public)$"]["internet_access:fee"~"^(no|customers)$"](area.a);'
         ');out center tags;')
    err = None
    for essai in range(12):
        url = SERVEURS[essai % len(SERVEURS)]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=1000) as r:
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


def genres(t: dict) -> list:
    """Catégories d'un objet : t toilettes, a distributeur, p pharmacie, e eau potable, l laverie, w Wi-Fi gratuit."""
    a, k = t.get("amenity"), []
    if a == "toilets" and t.get("access") not in ("private", "no"):
        k.append("t")
    if a == "atm" or (a == "bank" and t.get("atm") == "yes"):
        k.append("a")
    if a == "pharmacy":
        k.append("p")
    if (a == "drinking_water" and t.get("drinking_water") != "no") or (a == "fountain" and t.get("drinking_water") == "yes"):
        k.append("e")
    if t.get("shop") == "laundry":
        k.append("l")
    if (t.get("internet_access") or "").lower() in ("wlan", "wifi", "yes", "public") and (t.get("internet_access:fee") or "").lower() in ("no", "customers"):
        k.append("w")
    return k


def main():
    cc = sys.argv[1]
    j = demande(cc)
    n = 0
    for o in j.get("elements", []):
        t = o.get("tags") or {}
        c = o if "lat" in o else o.get("center")
        if not c:
            continue
        tags = {k: v for k, v in t.items() if k in GARDE}
        for k in genres(t):
            print(json.dumps({"i": o["type"][0] + str(o["id"]), "la": round(c["lat"], 6), "lo": round(c["lon"], 6), "cc": cc, "k": k, "t": tags},
                             ensure_ascii=False, separators=(",", ":")))
            n += 1
    print(f"{cc} {(j.get('osm3s') or {}).get('timestamp_osm_base', '')} : {n} lieux pratiques ({j['serveur']})", file=sys.stderr)


if __name__ == "__main__":
    main()
