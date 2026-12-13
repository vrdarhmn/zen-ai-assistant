"""Where you are, what's around you, and how to get somewhere.

* Exact location: Windows' own location service (Wi-Fi/GPS, usually within ~100 m),
  turned into a street address with OpenStreetMap. Falls back to your internet
  connection's city if Windows location is off.
* Nearby: food, cafes, shopping, hotels, universities, hospitals, pharmacies, ATMs,
  mosques, parks, petrol... from OpenStreetMap, nearest first.
* Routes: the shortest and the fastest way there by car, on foot or by bike
  (OpenStreetMap routing). With a free TomTom key (TOMTOM_API_KEY in .env) it also
  uses live traffic: travel time now, and how much traffic is adding.
* "Show it on the map" opens Google Maps with the route, where live traffic is drawn.

All of these are free. Your position is only sent to these map services when you
ask a location question; Zen doesn't track you in the background.
"""

import json
import math
import os
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.request

from skills import skill, publish

UA = {"User-Agent": "Zen-Assistant/2.0 (personal desktop assistant)"}
_cache = {"at": 0.0, "pos": None}
_nominatim_lock = threading.Lock()
_nominatim_last = [0.0]


# ---- small helpers ----------------------------------------------------------------

def _get(url, data=None, timeout=15, headers=None):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _nominatim(path, **params):
    """OpenStreetMap's address service (its rules: at most one request a second)."""
    with _nominatim_lock:
        wait = 1.05 - (time.time() - _nominatim_last[0])
        if wait > 0:
            time.sleep(wait)
        _nominatim_last[0] = time.time()
    return _get(f"https://nominatim.openstreetmap.org/{path}?" + urllib.parse.urlencode({"format": "jsonv2", "accept-language": "en", **params}))


FAR_M = 300_000   # beyond this, a place whose name doesn't match what was said is a guess, not an answer


def _plain(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def distance_m(a, b):
    """Straight-line distance in metres between two (lat, lon) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def say_distance(m):
    if m < 950:
        return f"{int(round(m / 10.0) * 10)} metres"
    km = m / 1000
    return f"{km:.1f} kilometres" if km < 20 else f"{round(km)} kilometres"


def say_minutes(seconds):
    minutes = max(1, round(seconds / 60))
    if minutes < 60:
        return f"{minutes} minute{'s' * (minutes != 1)}"
    h, m = divmod(minutes, 60)
    return f"{h} hour{'s' * (h != 1)}" + (f" {m} minutes" if m else "")


# ---- where am I --------------------------------------------------------------------

WINDOWS_LOCATION = r"""
Add-Type -AssemblyName System.Device
$w = New-Object System.Device.Location.GeoCoordinateWatcher([System.Device.Location.GeoPositionAccuracy]::High)
$w.Start()
for ($i = 0; $i -lt 24 -and $w.Position.Location.IsUnknown; $i++) { Start-Sleep -Milliseconds 500 }
$c = $w.Position.Location
if (-not $c.IsUnknown) { "{0} {1} {2}" -f $c.Latitude.ToString([cultureinfo]::InvariantCulture), $c.Longitude.ToString([cultureinfo]::InvariantCulture), [math]::Round($c.HorizontalAccuracy) }
$w.Stop()
"""


def _windows_position():
    """(lat, lon, accuracy_m) from Windows' location service, or None if it's off."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_LOCATION],
                             capture_output=True, text=True, timeout=25,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        lat, lon, acc = out.split()[:3]
        return float(lat), float(lon), float(acc)
    except Exception:
        return None


def _ip_position():
    try:
        d = _get("https://get.geojs.io/v1/ip/geo.json", timeout=6)
        return float(d["latitude"]), float(d["longitude"]), 5000.0
    except Exception:
        return None


def position(fresh=False):
    """Where the laptop is: (lat, lon, accuracy_m, source) or None. Cached for 2 minutes."""
    if not fresh and _cache["pos"] and time.time() - _cache["at"] < 120:
        return _cache["pos"]
    pos = _windows_position()
    source = "windows"
    if pos is None:
        pos, source = _ip_position(), "internet"
    if pos is None:
        return None
    _cache.update(at=time.time(), pos=(*pos, source))
    return _cache["pos"]


def address_of(lat, lon):
    """A short spoken address for a point, e.g. 'Shahrah-e-Faisal, PECHS, Karachi'."""
    try:
        d = _nominatim("reverse", lat=lat, lon=lon, zoom=18, addressdetails=1)
    except Exception:
        return ""
    a = d.get("address", {})
    road = a.get("road") or a.get("pedestrian") or a.get("neighbourhood")
    area = a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or a.get("city_district")
    city = (a.get("city") or a.get("town") or a.get("village") or a.get("state_district") or a.get("state") or "").replace(" Division", "")
    place = d.get("name") if d.get("name") and d.get("name") != road else None
    out = []
    for p in (road, area, city):   # no repeats
        if p and p not in out:
            out.append(p)
    where = ", ".join(out)
    return f"{where}, near {place}" if place and where else (where or place or "")


@skill("Find exactly where the user is right now: their street address and area (uses Windows location, "
       "falling back to the internet connection's city).")
def my_location():
    pos = position(fresh=True)
    if not pos:
        return "I couldn't work out where we are. Is Windows location turned on?"
    lat, lon, acc, source = pos
    where = address_of(lat, lon) or f"{lat:.4f}, {lon:.4f}"
    publish("location", {"lat": lat, "lon": lon, "accuracy": acc, "address": where})
    if source == "windows":
        return f"You're at {where}, give or take {say_distance(acc)}."
    return (f"Roughly {where}. That's only from your internet connection; turn on Windows location "
            "in Settings, Privacy, Location for your exact spot.")


# ---- what's nearby -----------------------------------------------------------------

# spoken category -> OpenStreetMap tags
CATEGORIES = {
    "food": [("amenity", "restaurant|fast_food|food_court|cafe")],
    "restaurant": [("amenity", "restaurant|food_court")],
    "fast food": [("amenity", "fast_food")],
    "cafe": [("amenity", "cafe")],
    "dessert": [("shop", "bakery|confectionery|pastry|ice_cream"), ("amenity", "ice_cream")],
    "shopping": [("shop", "mall|department_store|supermarket|clothes|shoes|electronics|mobile_phone|books|gift|jewelry")],
    "mall": [("shop", "mall|department_store")],
    "clothes": [("shop", "clothes|boutique|fashion|fashion_accessories|shoes|fabric|tailor")],
    "grocery": [("shop", "supermarket|convenience|greengrocer|grocery")],
    "hotel": [("tourism", "hotel|guest_house|hostel|motel|apartment")],
    "university": [("amenity", "university|college")],
    "school": [("amenity", "school")],
    "hospital": [("amenity", "hospital|clinic")],
    "pharmacy": [("amenity", "pharmacy"), ("shop", "chemist")],
    "atm": [("amenity", "atm|bank")],
    "bank": [("amenity", "bank")],
    "petrol": [("amenity", "fuel")],
    "mosque": [("amenity", "place_of_worship")],
    "park": [("leisure", "park|garden")],
    "gym": [("leisure", "fitness_centre|sports_centre")],
    "library": [("amenity", "library")],
    "police": [("amenity", "police")],
    "bus": [("highway", "bus_stop"), ("amenity", "bus_station")],
    "parking": [("amenity", "parking")],
    "cinema": [("amenity", "cinema")],
    "salon": [("shop", "hairdresser|beauty")],
}
ALIASES = {
    "restaurants": "restaurant", "eat": "food", "eating": "food", "lunch": "food", "dinner": "food", "breakfast": "food",
    "cafes": "cafe", "coffee": "cafe", "shops": "shopping", "shop": "shopping", "store": "shopping", "stores": "shopping",
    "malls": "mall", "supermarket": "grocery", "groceries": "grocery", "hotels": "hotel", "stay": "hotel",
    "universities": "university", "uni": "university", "college": "university", "colleges": "university",
    "schools": "school", "hospitals": "hospital", "clinic": "hospital", "doctor": "hospital", "medical store": "pharmacy",
    "pharmacies": "pharmacy", "chemist": "pharmacy", "medicine": "pharmacy", "atms": "atm", "cash": "atm",
    "banks": "bank", "fuel": "petrol", "gas": "petrol", "gas station": "petrol", "petrol pump": "petrol",
    "mosques": "mosque", "masjid": "mosque", "parks": "park", "gyms": "gym", "libraries": "library",
    "police station": "police", "bus stop": "bus", "bus stops": "bus", "movies": "cinema", "cinemas": "cinema",
    "salons": "salon", "parlour": "salon", "bakery": "dessert", "ice cream": "dessert", "sweets": "dessert",
    "pizza": "food", "burger": "food", "biryani": "food", "everything": "everything", "anything": "everything",
    "shopping mall": "mall", "shopping malls": "mall", "shopping centre": "mall", "shopping center": "mall",
    "clothing": "clothes", "clothing shop": "clothes", "clothing shops": "clothes", "clothing store": "clothes",
    "clothes shop": "clothes", "clothes shops": "clothes", "boutique": "clothes", "boutiques": "clothes",
    "fashion": "clothes", "dresses": "clothes", "dress": "clothes", "shoes": "clothes", "shoe shop": "clothes",
    "shoe shops": "clothes", "garments": "clothes", "kapray": "clothes",     "coffee shop": "cafe", "coffee shops": "cafe", "tea": "cafe", "chai": "cafe", "dhaba": "food",
}
FOOD_KINDS = {"pizza", "burger", "burgers", "biryani", "bbq", "chinese", "italian", "pakistani", "indian", "sushi",
              "shawarma", "chicken", "steak", "seafood", "karahi", "nihari", "haleem", "paratha", "sandwich", "pasta"}
PLURAL = {"food": "food places", "fast food": "fast food places", "cafe": "cafes", "dessert": "dessert shops",
          "shopping": "shops", "mall": "malls", "clothes": "clothing shops", "grocery": "grocery stores", "hotel": "hotels", "university": "universities",
          "school": "schools", "hospital": "hospitals and clinics", "pharmacy": "pharmacies", "atm": "ATMs and banks",
          "bank": "banks", "petrol": "petrol pumps", "mosque": "mosques", "park": "parks", "gym": "gyms",
          "library": "libraries", "police": "police stations", "bus": "bus stops", "parking": "parking spots",
          "cinema": "cinemas", "salon": "salons", "restaurant": "restaurants"}
EVERYTHING = ("food", "cafe", "shopping", "grocery", "hotel", "university", "hospital", "pharmacy", "atm", "petrol", "mosque", "park")


def category_of(text):
    t = re.sub(r"[^a-z ]", "", str(text).lower()).strip()
    t = re.sub(r"\b(places?|the|nearest|closest|good|some|any|near me|nearby|around)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if t in ("", "things", "stuff", "here", "whats", "what is", "everything", "all"):
        return "everything"
    if t in CATEGORIES:
        return t
    if t in ALIASES:
        return ALIASES[t]
    for phrase in sorted((k for k in ALIASES if " " in k), key=len, reverse=True):   # "shopping malls" before "shopping"
        if re.search(rf"\b{phrase}\b", t):
            return ALIASES[phrase]
    for word in t.split():
        if word in CATEGORIES:
            return word
        if word in ALIASES:
            return ALIASES[word]
    if t.endswith("s") and t[:-1] in CATEGORIES:
        return t[:-1]
    return None


_overpass_down = [0.0]   # when the places servers failed, skip them for a while


def _overpass(lat, lon, radius, tags, limit=60, quick=False):
    """Places from OpenStreetMap's places servers; if they're down, from its address service instead."""
    if time.time() > _overpass_down[0]:
        clauses = "".join(f'nwr["{k}"~"^({v})$"]["name"](around:{radius},{lat},{lon});' for k, v in tags)
        query = f"[out:json][timeout:15];({clauses});out center {limit};"
        data = urllib.parse.urlencode({"data": query}).encode()
        for server in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
            try:
                return _get(server, data=data, timeout=7).get("elements", [])
            except Exception:   # busy or broken server: try the next
                pass
        _overpass_down[0] = time.time() + 600
    return _nominatim_places(lat, lon, radius, tags, quick)


def _nominatim_places(lat, lon, radius, tags, quick=False):
    """The same answer from Nominatim: search each kind of place inside a box around the user."""
    d = radius / 111000
    box = f"{lon - d},{lat + d},{lon + d},{lat - d}"
    elements = []
    for key, values in tags:
        wanted = values.split("|")
        for value in wanted[:1 if quick else 4]:   # one request a second is allowed, so ask for the main kinds only
            for r in _nominatim("search", q=value.replace("_", " "), viewbox=box, bounded=1, limit=40,
                                extratags=1, namedetails=1):
                if r.get("category") != key or r.get("type") not in wanted:
                    continue
                names, extra = r.get("namedetails") or {}, r.get("extratags") or {}
                name = names.get("name:en") or r.get("name") or names.get("name")
                if not name:
                    continue
                elements.append({"lat": float(r["lat"]), "lon": float(r["lon"]),
                                 "tags": {"name": name, key: r["type"], "cuisine": extra.get("cuisine", ""),
                                          "religion": extra.get("religion")}})
    return elements


def _needle(text):
    t = str(text).lower().strip()
    return t[:-1] if len(t) > 4 and t.endswith("s") else t


_nearby_cache = {}   # (category, where, radius, cuisine, quick) -> (time, places): asking again is instant


def find_nearby(category, lat, lon, radius=2000, cuisine="", quick=False):
    """Named places of a category, nearest first: [{name, lat, lon, distance, kind, tags}]."""
    key = (category, round(lat, 3), round(lon, 3), radius, str(cuisine).lower(), quick)
    hit = _nearby_cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return [dict(p) for p in hit[1]]
    found = _find_nearby(category, lat, lon, radius, cuisine, quick)
    if found:
        _nearby_cache[key] = (time.time(), found)
    return [dict(p) for p in found]


def _find_nearby(category, lat, lon, radius, cuisine, quick):
    tags = CATEGORIES[category]
    found, seen = [], set()
    for radius_try in ((radius,) if quick else (radius, radius * 3)):   # nothing close by: look a bit further
        for el in _overpass(lat, lon, radius_try, tags, quick=quick):
            t = el.get("tags", {})
            plat = el.get("lat") or el.get("center", {}).get("lat")
            plon = el.get("lon") or el.get("center", {}).get("lon")
            name = t.get("name:en") or t.get("name")
            if not (plat and plon and name):
                continue
            if category == "mosque" and t.get("religion") not in (None, "muslim"):
                continue
            if cuisine and _needle(cuisine) not in (t.get("cuisine", "") + " " + name + " " + t.get("name", "")).lower():
                continue
            key = (name.lower(), round(plat, 3), round(plon, 3))
            if key in seen:
                continue
            seen.add(key)
            kind = t.get("cuisine") or t.get("amenity") or t.get("shop") or t.get("tourism") or t.get("leisure") or ""
            found.append({"name": name, "lat": plat, "lon": plon, "distance": distance_m((lat, lon), (plat, plon)),
                          "kind": kind.replace("_", " ").replace(";", ", "), "tags": t})
        if found:
            break
    found.sort(key=lambda p: p["distance"])
    return found


_last_places = []   # what Zen last listed, so "take me to the second one" works
_last_target = []   # the last place Zen gave directions to, so "show it on the map" works


@skill("List places near the user, nearest first: food, restaurants, cafes, shopping, malls, groceries, hotels, "
       "universities, schools, hospitals, pharmacies, ATMs, banks, petrol, mosques, parks, gyms, libraries, police, "
       "bus stops, cinemas, salons, or 'everything' for a mix.",
       {"category": {"type": "string", "description": "What kind of place, e.g. 'food', 'hotel', 'university', 'everything'."},
        "cuisine": {"type": "string", "description": "Optional food type or name filter, e.g. 'pizza', 'biryani', 'KFC'."},
        "count": {"type": "integer", "description": "How many to list (default 5)."}},
       required=["category"])
def nearby_places(category, cuisine="", count=5):
    words = re.sub(r"[^a-z ]", " ", str(category).lower()).split()
    dish = next((w for w in words if w in FOOD_KINDS), "")
    cat = category_of(category)
    if dish and not cuisine:      # "pizza places" = food, filtered to pizza
        cat, cuisine = "food", dish
    if cat is None:               # a name like "KFC" or "Hardee's": look for it among food places
        cat, cuisine = "food", (cuisine or str(category).strip())
    pos = position()
    if not pos:
        return "I couldn't work out where we are. Is Windows location turned on?"
    lat, lon = pos[0], pos[1]
    count = max(1, min(10, int(count or 5)))
    try:
        if cat == "everything":
            summary, items = [], []
            for c in EVERYTHING:
                got = find_nearby(c, lat, lon, 1500, quick=True)
                if got:
                    summary.append(f"{c}: {got[0]['name']}, {say_distance(got[0]['distance'])}")
                    items.append({**got[0], "category": c})
            _last_places[:] = items
            publish("places", {"category": "everything", "here": [lat, lon], "items": _for_ui(items)})
            return ("Nearest to you. " + "; ".join(summary) + ".") if summary else "I couldn't find places around you."
        places = find_nearby(cat, lat, lon, 2000, cuisine)
    except Exception:
        return "The map service is busy right now. Please try again in a moment."
    if not places:
        return f"I couldn't find any {cuisine + ' places' if cuisine else PLURAL.get(cat, cat)} near you."
    places = places[:count]
    _last_places[:] = [{**p, "category": cat} for p in places]
    publish("places", {"category": cuisine or cat, "here": [lat, lon], "items": _for_ui(_last_places)})
    spoken = []
    for i, p in enumerate(places, 1):
        detail = f" ({p['kind']})" if p["kind"] and p["kind"].lower() not in p["name"].lower() and cat in ("food", "shopping", "dessert") else ""
        spoken.append(f"{i}. {p['name']}{detail}, {say_distance(p['distance'])}")
    label = f"{cuisine} places" if cuisine else PLURAL.get(cat, cat)
    return f"Nearest {label}: " + "; ".join(spoken) + ". Say 'directions to number 1' to go there."


def _for_ui(items):
    return [{"name": p["name"], "kind": p.get("kind", ""), "category": p.get("category", ""),
             "distance": round(p["distance"]), "lat": p["lat"], "lon": p["lon"]} for p in items]


# ---- getting there -----------------------------------------------------------------

MODES = {"driving": "car", "car": "car", "drive": "car", "walking": "foot", "walk": "foot", "foot": "foot",
         "cycling": "bike", "bike": "bike", "bicycle": "bike"}


MAJOR = 0.55   # OpenStreetMap "importance": Lahore 0.66, Dubai 0.7; a village called Dol 0.44
SMALL = {"village", "hamlet", "suburb", "neighbourhood", "quarter", "isolated_dwelling"}
AREAS = {"city", "town", "village", "state", "province", "country", "county", "region", "municipality",
          "district", "administrative", "island"}


def _starts_nearby(text, here, radius=40000):
    """(name, lat, lon) of the place near the user whose name starts with `text`, or None.

    Uses Photon, OpenStreetMap's search-as-you-type service, which finds "Dolmen Mall" from "Dol" and
    prefers results near the given point. Several results usually share the name the user meant
    (Dolmen Mall, Dolmen Mall Tariq Road, Dolmen Parking), so the most common first word wins, then the
    place itself over its car parks, then the nearest."""
    prefix = str(text).strip()
    if len(prefix) < 3:
        return None
    url = "https://photon.komoot.io/api/?" + urllib.parse.urlencode(
        {"q": prefix, "lat": here[0], "lon": here[1], "limit": 10})
    try:
        features = _get(url, timeout=8).get("features", [])
    except Exception:
        return None
    found = []
    for f in features:
        name = f.get("properties", {}).get("name") or ""
        lon, lat = (f.get("geometry", {}).get("coordinates") or [None, None])[:2]
        if not name or lat is None or not _plain(name).startswith(_plain(prefix)):
            continue
        far = distance_m(here, (lat, lon))
        if far <= radius:
            found.append((name, float(lat), float(lon), far, f["properties"].get("osm_value", "")))
    if not found:
        return None
    first = [_plain(n).split()[0] for n, *_ in found]
    common = max(set(first), key=first.count)
    group = [p for p, w in zip(found, first) if w == common]
    side = re.compile(r"parking|car park|entrance|gate|atm|toilet", re.I)
    group.sort(key=lambda p: (bool(side.search(p[0])), p[4] not in ("mall", "retail", "shopping_centre", "marketplace"),
                              len(p[0]), p[3]))
    name, plat, plon, *_ = group[0]
    return name, plat, plon


def _resolve(destination, here):
    """Turn 'number 2', 'the nearest pharmacy' or 'Dolmen Mall Clifton' into (name, lat, lon)."""
    text = re.sub(r"^(?:(?:walk|drive|cycle|bike|go|get|travel)(?:ing)?\s+)?(?:to\s+)?", "", str(destination).strip(), flags=re.I).rstrip("?.! ")
    # "lucky one mall from my place", "the airport from here": the start is always where the user is
    text = re.sub(r"\s+(?:from|to)\s+(?:my\s+(?:place|home|house|flat|location|current location|position)|here|me|"
                  r"where i am|where i'm|my|this place)\s*$", "", text, flags=re.I).strip()
    if text.lower() in ("it", "there", "that", "that place", "this place", "the place", "here", "the route", "the way", "") and _last_target:
        return _last_target[0]
    if text.lower() in ("it", "there", "that", "that place", "this place", "the place", "") and _last_places:
        p = _last_places[0]   # right after a list, "there" is the first (nearest) place on it
        return p["name"], p["lat"], p["lon"]
    if text.lower() in ("it", "there", "that", "that place", "this place", "the place", ""):
        raise LookupError("Where to? Name the place, or ask me what's nearby first.")
    pick = re.fullmatch(r"(?:number |no\.? |the )?(\d+|first|second|third|fourth|fifth)(?: one| place)?", text.lower())
    if pick:
        words = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
        n = words.get(pick.group(1)) or int(pick.group(1))
        if 1 <= n <= len(_last_places):
            p = _last_places[n - 1]
            return p["name"], p["lat"], p["lon"]
        raise LookupError("Which place? Ask me what's nearby first, for example 'food near me', then say 'directions to number 1'.")
    nearest = re.match(r"(?:the )?(?:nearest|closest)\s+(.+)", text.lower())
    if nearest:
        cat = category_of(nearest.group(1))
        if cat and cat != "everything":
            got = find_nearby(cat, here[0], here[1], 2000)
            if got:
                return got[0]["name"], got[0]["lat"], got[0]["lon"]
    for p in _last_places:   # a place Zen just listed, by name
        if text.lower() in p["name"].lower():
            return p["name"], p["lat"], p["lon"]
    # an address or place name: prefer matches around the user
    lat, lon = here
    box = f"{lon - 0.6},{lat + 0.6},{lon + 0.6},{lat - 0.6}"
    said = _plain(text)

    def exact(rows):
        return [r for r in rows if said in (_plain(r.get("name")), _plain(str(r.get("display_name", "")).split(",")[0]))]

    local = _nominatim("search", q=text, limit=5, viewbox=box, bounded=1)
    results = exact(local)
    if not results:
        world = _nominatim("search", q=text, limit=5)
        major = [r for r in exact(world) if (r.get("addresstype") in AREAS or r.get("type") in AREAS)
                 and r.get("addresstype") not in SMALL and float(r.get("importance") or 0) >= MAJOR]
        if major:   # "how far is Lahore": the city, not "Lahore Data Hotel" down the road
            best = major[0]
            return best.get("name") or text, float(best["lat"]), float(best["lon"])
        results = local
    if not results:
        # a name cut off by the microphone ("Dol" for Dolmen Mall): a place near you that starts with it
        starts = _starts_nearby(text, here)
        if starts:
            return starts
        results = exact(world) or world
        if not results:
            return None
        if not exact(world) and distance_m(here, (float(results[0]["lat"]), float(results[0]["lon"]))) > FAR_M:
            where = str(results[0].get("display_name", "")).split(",")[-1].strip()
            raise LookupError(f"I couldn't find {text} near you. The closest match is "
                              f"{results[0].get('name') or text}{' in ' + where if where else ''}, which is very far away. "
                              f"Could you say the full name of the place?")
        if exact(world) and distance_m(here, (float(results[0]["lat"]), float(results[0]["lon"]))) > FAR_M \
                and float(results[0].get("importance") or 0) < MAJOR and len(said) <= 4:
            # a tiny village abroad whose whole name is a few letters ("Dol" in Croatia): surely not what was meant
            raise LookupError(f"I couldn't find a place called {text} near you. Could you say its full name?")
    # "lucky one" finds shops inside "Lucky One Mall" ("Reebok - Lucky One Mall"): go to the mall itself
    inside = [r.get("name", "").rsplit(" - ", 1)[-1] for r in results if " - " in (r.get("name") or "")]
    host = max(set(inside), key=inside.count) if inside else ""
    if host and text.lower() in host.lower() and host.lower() != text.lower():
        whole = _nominatim("search", q=host, limit=1, viewbox=box, bounded=1)
        if whole:
            results = whole
    best = results[0]
    return best.get("name") or text, float(best["lat"]), float(best["lon"])


def _osrm(mode, here, there):
    profile = {"car": "routed-car", "foot": "routed-foot", "bike": "routed-bike"}[mode]
    url = (f"https://routing.openstreetmap.de/{profile}/route/v1/driving/"
           f"{here[1]},{here[0]};{there[1]},{there[0]}?overview=false&steps=true&alternatives=3")
    d = _get(url, timeout=20)
    if d.get("code") != "Ok" or not d.get("routes"):
        return []
    return d["routes"]


def _tomtom(mode, here, there, route_type):
    key = os.getenv("TOMTOM_API_KEY", "").strip()
    if not key:
        return None
    travel = {"car": "car", "foot": "pedestrian", "bike": "bicycle"}[mode]
    url = (f"https://api.tomtom.com/routing/1/calculateRoute/{here[0]},{here[1]}:{there[0]},{there[1]}/json?"
           + urllib.parse.urlencode({"key": key, "traffic": "true", "routeType": route_type, "travelMode": travel,
                                     "computeTravelTimeFor": "all"}))
    try:
        return _get(url, timeout=15)["routes"][0]["summary"]
    except Exception:
        return None


def _turns(route, limit=4):
    """The first few turns in plain words."""
    out = []
    for leg in route.get("legs", []):
        for step in leg.get("steps", []):
            m = step.get("maneuver", {})
            kind, mod, road = m.get("type", ""), m.get("modifier", ""), step.get("name") or ""
            if any("؀" <= ch <= "ۿ" for ch in road):   # Urdu/Arabic script
                road = "the next road"
            if kind in ("depart", "arrive") or not road:
                continue
            if kind in ("turn", "end of road", "fork", "on ramp", "off ramp", "roundabout", "rotary") or mod in ("left", "right", "sharp left", "sharp right"):
                how = "take the roundabout onto" if kind in ("roundabout", "rotary") else (f"turn {mod} onto" if mod and "straight" not in mod else "continue onto")
                out.append(f"{how} {road}")
            if len(out) >= limit:
                return out
    return out


@skill("Directions from where the user is to a place: the shortest and fastest routes, distance and travel time, "
       "with live traffic when available. The place can be a name, an address, 'the nearest pharmacy', or "
       "'number 2' from the last list of nearby places. Can also show the route on a map.",
       {"destination": {"type": "string", "description": "Where to, e.g. 'Dolmen Mall Clifton', 'nearest hospital', 'number 1'."},
        "mode": {"type": "string", "enum": ["driving", "walking", "cycling"], "description": "How the user travels (default driving)."},
        "show_map": {"type": "boolean", "description": "Also open the route in Google Maps (only if the user asks to see it)."}},
       required=["destination"])
def directions(destination, mode="driving", show_map=False):
    pos = position()
    if not pos:
        return "I couldn't work out where we are. Is Windows location turned on?"
    here = (pos[0], pos[1])
    travel = MODES.get(str(mode).lower(), "car")
    said = re.match(r"\s*(walk|cycl|bike|driv)", str(destination), re.I)   # "walk there" passed as the place
    if said:
        travel = {"walk": "foot", "cycl": "bike", "bike": "bike", "driv": "car"}[said.group(1).lower()]
    try:
        target = _resolve(destination, here)
    except LookupError as e:
        return str(e)
    except Exception:
        return "The map service is busy right now. Please try again in a moment."
    if not target:
        return f"I couldn't find {destination} on the map."
    name, tlat, tlon = target
    _last_target[:] = [target]
    there = (tlat, tlon)
    try:
        routes = _osrm(travel, here, there)
    except Exception:
        routes = []
    if show_map in (True, "true", "True", "yes"):
        open_route_map(here, there, travel)
    if not routes:
        straight = distance_m(here, there)
        return f"{name} is {say_distance(straight)} away in a straight line, but I couldn't get a route right now."
    shortest = min(routes, key=lambda r: r["distance"])
    fastest = min(routes, key=lambda r: r["duration"])
    how = {"car": "by car", "foot": "on foot", "bike": "by bike"}[travel]
    parts = [f"{name} is {say_distance(shortest['distance'])} away by the shortest route"]
    live = _tomtom(travel, here, there, "shortest" if travel != "car" else "fastest") if travel == "car" else None
    if live:
        delay = live.get("trafficDelayInSeconds", 0)
        parts.append(f"With traffic right now it takes about {say_minutes(live['travelTimeInSeconds'])} {how}"
                     + (f", including {say_minutes(delay)} of traffic delay" if delay >= 60 else ", and the roads are clear"))
    else:
        parts.append(f"It takes about {say_minutes(shortest['duration'])} {how}")
        if fastest is not shortest and fastest["duration"] < shortest["duration"] - 60:
            parts.append(f"A slightly longer route ({say_distance(fastest['distance'])}) is quicker, about {say_minutes(fastest['duration'])}")
        if travel == "car" and not os.getenv("TOMTOM_API_KEY", "").strip():
            parts.append("That's without live traffic; say 'show it on the map' to see traffic in Google Maps")
    turns = _turns(shortest)
    if turns:
        parts.append("Set off, then " + ", then ".join(turns[:3]))
    publish("route", {"name": name, "here": list(here), "there": list(there),
                      "distance": round(shortest["distance"]), "duration": round(live["travelTimeInSeconds"] if live else shortest["duration"]),
                      "delay": round(live.get("trafficDelayInSeconds", 0)) if live else None, "mode": travel})
    return ". ".join(parts) + "."


def open_route_map(here, there, travel="car"):
    import webbrowser
    mode = {"car": "driving", "foot": "walking", "bike": "bicycling"}[travel]
    webbrowser.open("https://www.google.com/maps/dir/?" + urllib.parse.urlencode(
        {"api": 1, "origin": f"{here[0]},{here[1]}", "destination": f"{there[0]},{there[1]}", "travelmode": mode}))


@skill("Show a place or the route to it on a map in the browser (Google Maps, with live traffic drawn on the roads).",
       {"destination": {"type": "string", "description": "The place, e.g. 'Karachi University' or 'number 2'."}},
       required=["destination"])
def show_on_map(destination):
    pos = position()
    if not pos:
        return "I couldn't work out where we are. Is Windows location turned on?"
    here = (pos[0], pos[1])
    try:
        target = _resolve(destination, here)
    except LookupError as e:
        return str(e)
    except Exception:
        target = None
    if not target:
        return f"I couldn't find {destination} on the map."
    _last_target[:] = [target]
    open_route_map(here, (target[1], target[2]))
    return f"Here's the way to {target[0]} on the map, with live traffic."


@skill("Check live traffic on the way to a place right now: how long it takes and how much traffic is adding. "
       "Needs a free TomTom key for live data.",
       {"destination": {"type": "string", "description": "Where to."}}, required=["destination"])
def traffic(destination):
    if not os.getenv("TOMTOM_API_KEY", "").strip():
        return (directions(destination) + " For live traffic numbers, add a free TomTom key to the dot env file "
                "as TOMTOM_API_KEY.")
    return directions(destination, "driving")
