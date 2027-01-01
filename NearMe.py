from datetime import datetime
from flask import Flask, render_template, request, jsonify
import json
import math
import re
import requests

app = Flask(__name__)

CATEGORIES = {
    "hospital": [("amenity", "hospital"), ("amenity", "clinic")],
    "pharmacy": [("amenity", "pharmacy")],
    "fuel": [("amenity", "fuel")],
    "atm": [("amenity", "atm")],
    "restaurant": [("amenity", "restaurant"), ("amenity", "fast_food")],
    "cafe": [("amenity", "cafe")],
    "grocery": [("shop", "supermarket"), ("shop", "convenience"), ("shop", "general")],
    "salon": [("shop", "hairdresser"), ("shop", "beauty")],
    "stationery": [("shop", "stationery")],
    "park": [("leisure", "park")],
    "hotel": [("tourism", "hotel"), ("tourism", "guest_house")],
    "bank": [("amenity", "bank")],

    # Nayi categories
    "school": [("amenity", "school")],
    "college": [("amenity", "college"), ("amenity", "university")],
    "xerox": [("shop", "copyshop")],
    "dairy": [("shop", "dairy")],
    "bakery": [("shop", "bakery")],
    "gym": [("leisure", "fitness_centre")],
    "mobile": [("shop", "mobile_phone")],
    "electronics": [("shop", "electronics")],
    "hardware": [("shop", "hardware")],
    "clothes": [("shop", "clothes")],
    "mechanic": [("shop", "car_repair"), ("shop", "motorcycle_repair")],
    "laundry": [("shop", "laundry"), ("shop", "dry_cleaning")],
    "police": [("amenity", "police")],
    "post office": [("amenity", "post_office")],
    "cinema": [("amenity", "cinema")],
    "worship": [("amenity", "place_of_worship")],
}

ALIASES = {
    "medical": "pharmacy",
    "chemist": "pharmacy",
    "petrol pump": "fuel",
    "general store": "grocery",
    "stationary": "stationery",
    "clinic": "hospital",

    # Naye aliases
    "doodh dairy": "dairy",
    "doodh": "dairy",
    "milk": "dairy",
    "milk dairy": "dairy",
    "photocopy": "xerox",
    "print": "xerox",
    "printing": "xerox",
    "copyshop": "xerox",
    "university": "college",
    "kirana": "grocery",
    "supermarket": "grocery",
    "sweet shop": "bakery",
    "cake": "bakery",
    "fitness": "gym",
    "mobile shop": "mobile",
    "phone repair": "mobile",
    "garage": "mechanic",
    "puncture": "mechanic",
    "bike repair": "mechanic",
    "car repair": "mechanic",
    "kapde": "clothes",
    "dry cleaner": "laundry",
    "mandir": "worship",
    "masjid": "worship",
    "temple": "worship",
    "mosque": "worship",
    "church": "worship",
    "movie": "cinema",
    "theatre": "cinema",
    "thana": "police",
}

SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "NearMe/1.0"}

DAYS_MAP = {"Mo": 0, "Tu": 1, "We": 2, "Th": 3, "Fr": 4, "Sa": 5, "Su": 6}


def distance_m(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    dlat, dlon = b - a, math.radians(lon2 - lon1)
    h = math.sin(dlat / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(dlon / 2) ** 2
    return round(12742000 * math.asin(math.sqrt(min(1, h))))


def check_open_status(hours_str):
    if not hours_str:
        return "Unknown"
    s = hours_str.strip()
    if s.lower() == "24/7":
        return "Open"

    now = datetime.now()
    today_idx = now.weekday()  # 0=Mon ... 6=Sun
    now_mins = now.hour * 60 + now.minute

    for rule in s.split(";"):
        rule = rule.strip()
        if not rule:
            continue

        match = re.match(
            r"^(?:([A-Za-z]{2}(?:-[A-Za-z]{2})?(?:,[A-Za-z]{2})*)\s+)?(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})$",
            rule,
        )
        if not match:
            continue

        days_part, start_str, end_str = match.groups()
        day_ok = True
        if days_part:
            day_ok = False
            for part in days_part.split(","):
                if "-" in part:
                    d1, d2 = part.split("-", 1)
                    if d1 in DAYS_MAP and d2 in DAYS_MAP:
                        i1, i2 = DAYS_MAP[d1], DAYS_MAP[d2]
                        if (i1 <= i2 and i1 <= today_idx <= i2) or (
                            i1 > i2 and (today_idx >= i1 or today_idx <= i2)
                        ):
                            day_ok = True
                elif part in DAYS_MAP and DAYS_MAP[part] == today_idx:
                    day_ok = True

        if not day_ok:
            continue

        try:
            sh, sm = map(int, start_str.split(":"))
            eh, em = map(int, end_str.split(":"))
            start_mins = sh * 60 + sm
            end_mins = eh * 60 + em
            if end_mins > start_mins:
                if start_mins <= now_mins <= end_mins:
                    return "Open"
            else:
                if now_mins >= start_mins or now_mins <= end_mins:
                    return "Open"
        except ValueError:
            continue

    return "Closed"


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/directions")
def directions():
    return render_template("directions.html")


@app.route("/locations")
def locations():
    q = request.args.get("q", "").strip()
    if not 2 <= len(q) <= 100:
        return jsonify(error="Enter a city or area name."), 400
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "json", "limit": 5},
            headers=HEADERS,
            timeout=12,
        )
        response.raise_for_status()
        return jsonify([
            {"name": p["display_name"], "lat": float(p["lat"]), "lng": float(p["lon"])}
            for p in response.json()
        ])
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Locations error: {e}")
        return jsonify(error="Location search is unavailable. Try again later."), 502


@app.route("/address")
def get_address():
    try:
        lat = float(request.args["lat"])
        lng = float(request.args["lng"])
    except (KeyError, ValueError):
        return jsonify(address=""), 400
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lng, "format": "json"},
            headers=HEADERS,
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        return jsonify(address=data.get("display_name", ""))
    except (requests.RequestException, ValueError):
        return jsonify(address=""), 502


@app.route("/search")
def search():
    q = request.args.get("q", "").strip().lower()
    try:
        lat = float(request.args["lat"])
        lng = float(request.args["lng"])
        radius = int(request.args.get("radius", 5000))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180 and 100 <= radius <= 10000):
            raise ValueError()
    except (KeyError, ValueError, OverflowError):
        return jsonify(error="Valid location and radius are required."), 400
    if not q or len(q) > 80:
        return jsonify(error="Enter a place or category name."), 400

    category = ALIASES.get(q, q)
    around = f"(around:{radius},{lat},{lng})"
    if category in CATEGORIES:
        selectors = [f'["{key}"="{value}"]' for key, value in CATEGORIES[category]]
    else:
        selectors = ['["name"~' + json.dumps(q) + ',i]']

    clauses = "".join(
        f"{kind}{selector}{around};"
        for selector in selectors
        for kind in ("node", "way", "relation")
    )
    query = f"[out:json][timeout:10][maxsize:16Mi];({clauses});out center 80;"

    elements = []
    for server in SERVERS:
        try:
            response = requests.post(server, data={"data": query}, headers=HEADERS, timeout=15)
            response.raise_for_status()
            elements = response.json().get("elements", [])
            break
        except (requests.RequestException, ValueError) as e:
            print(f"Overpass error on {server}: {e}")
            continue
    else:
        return jsonify(error="The place service is busy. Please try again shortly."), 502

    results = []
    for el in elements:
        point = el.get("center", el)
        if "lat" not in point or "lon" not in point:
            continue
        tags = el.get("tags", {})
        plat, plng = point["lat"], point["lon"]
        dist = distance_m(lat, lng, plat, plng)
        hours = tags.get("opening_hours", "")
        address = tags.get("addr:full") or ", ".join(filter(None, [
            tags.get("addr:housenumber"),
            tags.get("addr:street"),
            tags.get("addr:neighbourhood") or tags.get("addr:suburb"),
            tags.get("addr:place"),
            tags.get("addr:city") or tags.get("addr:district"),
            tags.get("addr:postcode"),
        ]))
        results.append({
            "id": f'{el["type"]}/{el["id"]}',
            "name": tags.get("name") or category.title(),
            "address": address,
            "lat": plat,
            "lng": plng,
            "distance": dist,
            "distance_km": round(dist / 1000, 2),
            "hours": hours,
            "open_status": check_open_status(hours),
            "category": category,
            "maps_url": f"https://www.google.com/maps/search/?api=1&query={plat},{plng}",
        })
    return jsonify(sorted(results, key=lambda p: p["distance"])[:40])


if __name__ == "__main__":
    app.run(debug=True)