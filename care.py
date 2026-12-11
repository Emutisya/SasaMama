"""Opt-in, transient nearby-hospital lookup. No model calls or location storage."""

import json
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GEOCODER = "https://nominatim.openstreetmap.org/search"
OSM_API = "https://api.openstreetmap.org/api/0.6"
DIRECTORY = Path(__file__).resolve().parent / "data" / "facilities.json"
RADIUS_KM = 25
_geocoder_lock = threading.Lock()
_last_geocode = 0.0


class CareUnavailable(RuntimeError):
    pass


def coordinates(latitude, longitude):
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError("Please choose a location in Kenya.")
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        raise ValueError("Please choose a location in Kenya.") from None
    if not (math.isfinite(lat) and math.isfinite(lon) and -4.8 <= lat <= 5.6 and 33.8 <= lon <= 42.1):
        raise ValueError("Nearby care currently supports locations in Kenya only.")
    return lat, lon


def read_json(url, timeout=5):
    request = Request(url, headers={"User-Agent": "SasaMama-local-assessment/1.0",
                                   "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise ValueError("Map response too large.")
        return json.loads(data)
    except (OSError, ValueError) as error:
        raise CareUnavailable("The map search is unavailable. Call 922 for urgent help; do not wait for these results.") from error


def geocode(place):
    global _last_geocode
    if (not isinstance(place, str) or not 2 <= len(place.strip()) <= 80
            or re.search(r"@|https?://|\d{7,}", place)):
        raise ValueError("Enter a town or area, not a phone number or full home address.")
    with _geocoder_lock:
        time.sleep(max(0, 1.05 - (time.monotonic() - _last_geocode)))
        _last_geocode = time.monotonic()
        rows = read_json(GEOCODER + "?" + urlencode({"q": place.strip(), "countrycodes": "ke",
                         "format": "jsonv2", "limit": 3, "addressdetails": 1}))
    if not isinstance(rows, list):
        raise CareUnavailable("The area search did not return usable results. Please try again.")
    preferred = [r for r in rows if isinstance(r, dict) and r.get("category", r.get("class")) in {"place", "boundary"}]
    places = []
    for row in preferred or rows:
        try:
            lat, lon = coordinates(row.get("lat"), row.get("lon"))
        except (ValueError, AttributeError):
            continue
        label = str(row.get("display_name", ""))[:250]
        if label and not any(abs(p["latitude"] - lat) + abs(p["longitude"] - lon) < .001 for p in places):
            places.append({"label": label, "latitude": lat, "longitude": lon})
    return places[:3]


def distance_km(lat, lon, other_lat, other_lon):
    a, b = math.radians(lat), math.radians(other_lat)
    dlat, dlon = b - a, math.radians(other_lon - lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


def hospital_cards(elements, lat, lon):
    cards = []
    for element in elements:
        if not isinstance(element, dict):
            continue
        tags = element.get("tags", {})
        if not isinstance(tags, dict):
            continue
        name = str(tags.get("name", "")).strip()[:160]
        if (not name or tags.get("amenity") != "hospital" or tags.get("healthcare") == "clinic" or tags.get("emergency") == "no"
                or tags.get("opening_hours") == "closed"
                or tags.get("operational_status") in {"closed", "non-operational", "not operational"}
                or any(tags.get(key) in {"yes", "hospital"} for key in ("disused", "abandoned", "proposed", "disused:amenity"))
                or re.search(r"\b(?:proposed|abandoned|closed|dispensary|clinic|pharmacy|chemist|children|paediatric|pediatric|dental)\b", name, re.I)):
            continue
        centre = element.get("center", element)
        try:
            other_lat, other_lon = coordinates(centre.get("lat"), centre.get("lon"))
            kind, identifier = element["type"], int(element["id"])
            if kind not in {"node", "way", "relation"} or identifier <= 0:
                continue
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        distance = distance_km(lat, lon, other_lat, other_lon)
        if distance > RADIUS_KM:
            continue
        phone = str(tags.get("contact:phone", tags.get("phone", ""))).split(";")[0].strip()
        telephone = re.sub(r"[\s().-]", "", phone)
        if not re.fullmatch(r"\+?\d{9,15}", telephone):
            phone = telephone = ""
        address = ", ".join(str(tags[key]) for key in ("addr:street", "addr:suburb", "addr:city") if tags.get(key))
        services = []
        if tags.get("emergency") == "yes":
            services.append("Emergency care listed on map")
        if re.search(r"obstetric|gynaecolog|gynecolog|maternity", str(tags.get("healthcare:speciality", "")), re.I):
            services.append("Maternity care listed on map")
        cards.append({"name": name, "distance_km": round(distance, 1), "address": address[:250],
                      "phone": phone, "call_url": "tel:" + telephone if telephone else "",
                      "directions_url": "https://www.google.com/maps/dir/?" + urlencode({"api": 1, "destination": f"{other_lat},{other_lon}"}),
                      "source_url": f"https://www.openstreetmap.org/{kind}/{identifier}",
                      "services": services, "service_status": "Services need confirmation",
                      "hours": str(tags.get("opening_hours", ""))[:80],
                      "_distance": distance, "_latitude": other_lat, "_longitude": other_lon})
    selected = []
    for card in sorted(cards, key=lambda p: p["_distance"]):
        if any(card["name"].casefold() == p["name"].casefold() and distance_km(
                card["_latitude"], card["_longitude"], p["_latitude"], p["_longitude"]) < .3 for p in selected):
            continue
        selected.append(card)
        if len(selected) == 3:
            break
    return [{key: value for key, value in card.items() if not key.startswith("_")} for card in selected]


@lru_cache(maxsize=1)
def load_directory():
    try:
        snapshot = json.loads(DIRECTORY.read_text(encoding="utf-8"))
        if not isinstance(snapshot.get("elements"), list):
            raise ValueError("Invalid facility snapshot.")
        return snapshot
    except (OSError, ValueError) as error:
        raise CareUnavailable("The hospital directory is unavailable. Call 922 for urgent help.") from error


@lru_cache(maxsize=256)
def current_map_record(kind, identifier, hour):
    # Cache only public hospital details, never a user's coordinates or search.
    data = read_json(f"{OSM_API}/{kind}/{identifier}.json", timeout=4)
    if not isinstance(data, dict) or not data.get("elements"):
        raise CareUnavailable("Hospital map details unavailable.")
    return data["elements"][0]


def find_care(body):
    if body.get("consent") is not True:
        raise ValueError("Please agree to share the selected location with the map search service.")
    if "place" in body:
        places = geocode(body["place"])
        if len(places) != 1:
            return {"places": places, "facilities": [], "choose_location": True}
        lat, lon = places[0]["latitude"], places[0]["longitude"]
        label = places[0]["label"]
    else:
        lat, lon = coordinates(body.get("latitude"), body.get("longitude"))
        label = "Your selected location"
    snapshot = load_directory()
    candidates = hospital_cards(snapshot["elements"], lat, lon)
    by_key = {(e["type"], str(e["id"])): e for e in snapshot["elements"]}

    def refresh(card):
        kind, identifier = card["source_url"].rsplit("/", 2)[-2:]
        original = by_key[(kind, identifier)]
        try:
            record = dict(current_map_record(kind, identifier, int(time.time() // 3600)))
            record["center"] = original["center"]
            updated = hospital_cards([record], lat, lon)
            return updated[0] if updated else None
        except CareUnavailable:
            return card

    with ThreadPoolExecutor(max_workers=3) as pool:
        facilities = [card for card in pool.map(refresh, candidates) if card is not None]
    return {"facilities": facilities, "choose_location": False,
            "location_label": label, "radius_km": RADIUS_KM,
            "data_as_of": snapshot.get("source_updated"),
            "attribution": "OpenStreetMap contributors", "attribution_url": "https://www.openstreetmap.org/copyright"}
