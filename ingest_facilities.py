"""Prepare the public Kenya Healthsites snapshot; no user locations involved."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CATALOGUE = "https://data.humdata.org/api/3/action/package_show?id=kenya-healthsites"


def download(url):
    with urlopen(Request(url, headers={"User-Agent": "SasaMama-local-assessment/1.0"}), timeout=30) as response:
        data = response.read(15_000_001)
    if len(data) > 15_000_000:
        raise ValueError("Facility source exceeds the download limit.")
    return data


def points(value):
    if isinstance(value, list) and len(value) >= 2 and all(isinstance(v, (int, float)) for v in value[:2]):
        yield value[:2]
    elif isinstance(value, list):
        for item in value:
            yield from points(item)


def refresh():
    metadata = json.loads(download(CATALOGUE))["result"]
    resource = next(r for r in metadata["resources"] if r["name"] == "kenya-healthsites-geojson")
    if not resource["url"].startswith("https://data.humdata.org/"):
        raise ValueError("Unexpected facility download host.")
    cached = ROOT / ".cache" / "kenya-healthsites.geojson"
    if cached.exists() and not (ROOT / "data" / "facilities.json").exists():
        raw = cached.read_bytes()
    else:
        raw = download(resource["url"])
    elements = []
    for feature in json.loads(raw)["features"]:
        tags = feature.get("properties", {})
        if tags.get("amenity") != "hospital":
            continue
        geometry = feature.get("geometry") or {}
        xy = list(points(geometry.get("coordinates", [])))
        if not xy:
            continue
        lon = (min(p[0] for p in xy) + max(p[0] for p in xy)) / 2
        lat = (min(p[1] for p in xy) + max(p[1] for p in xy)) / 2
        mapped = {key: tags.get(key, "") for key in ("name", "amenity", "healthcare", "emergency", "opening_hours", "operational_status")}
        mapped.update({"healthcare:speciality": tags.get("speciality", ""),
                       "addr:street": tags.get("addr_street", ""), "addr:city": tags.get("addr_city", "")})
        elements.append({"type": tags["osm_type"], "id": int(tags["osm_id"]),
                         "center": {"lat": lat, "lon": lon}, "tags": mapped})
    if len(elements) < 100:
        raise ValueError("The facility snapshot is unexpectedly small; the existing file was not replaced.")
    snapshot = {"source": "Kenya Healthsites / OpenStreetMap contributors via HDX",
                "source_url": "https://data.humdata.org/dataset/kenya-healthsites",
                "resource_url": resource["url"], "source_updated": resource["last_modified"],
                "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source_sha256": hashlib.sha256(raw).hexdigest(), "license": "ODbL",
                "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
                "limitations": "Partial map directory, not a verified referral or emergency-capability directory. Polygon positions use approximate bounding-box centres.",
                "elements": elements}
    target = ROOT / "data" / "facilities.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=True, indent=2), encoding="utf-8")
    temporary.replace(target)
    print(f"Prepared {len(elements)} hospital map listings; source updated {resource['last_modified']}.")


if __name__ == "__main__":
    refresh()
