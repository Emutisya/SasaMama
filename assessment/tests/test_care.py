"""Synthetic directory records; no network or patient locations."""

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from unittest.mock import patch

from care import CareUnavailable, coordinates, find_care, hospital_cards
from web_server import create_server


def hospital(identifier, name, latitude, longitude, **tags):
    return {"id": identifier, "type": "node", "lat": latitude, "lon": longitude,
            "tags": {"amenity": "hospital", "name": name, **tags}}


class CareTests(unittest.TestCase):
    def test_explicit_consent_is_required_before_any_external_request(self):
        with patch("care.read_json") as request:
            with self.assertRaises(ValueError):
                find_care({"latitude": -1.28, "longitude": 36.82})
            request.assert_not_called()

    def test_invalid_or_outside_locations_do_not_reach_provider(self):
        for lat, lon in ((True, 36), (float("nan"), 36), (50, 36), (-1, float("inf")), (None, None)):
            with self.subTest(lat=lat, lon=lon), patch("care.read_json") as request:
                with self.assertRaises(ValueError):
                    find_care({"latitude": lat, "longitude": lon, "consent": True})
                request.assert_not_called()

    def test_nearest_three_are_sorted_deduplicated_and_never_marked_verified(self):
        rows = [hospital(i, f"Synthetic Hospital {i}", -1.28 + i * .01, 36.82) for i in (4, 1, 3, 2)]
        rows.append(hospital(10, "Synthetic Hospital 1", -1.27, 36.82))
        rows.append(hospital(11, "Synthetic Proposed Hospital", -1.28, 36.82))
        rows.append(hospital(12, "Synthetic Clinic", -1.28, 36.82, healthcare="clinic"))
        rows.append(hospital(13, "Synthetic No Emergency Hospital", -1.28, 36.82, emergency="no"))
        rows.append(hospital(14, "Synthetic Children's Hospital", -1.28, 36.82))
        cards = hospital_cards(rows, -1.28, 36.82)
        self.assertEqual([c["name"] for c in cards], [f"Synthetic Hospital {i}" for i in (1, 2, 3)])
        self.assertTrue(all(c["service_status"] == "Services need confirmation" for c in cards))
        self.assertTrue(all(c["phone"] == "" and c["call_url"] == "" for c in cards))

    def test_way_centres_and_only_listed_contact_details_are_used(self):
        row = {"type": "way", "id": 9, "center": {"lat": -1.28, "lon": 36.82},
               "tags": {"amenity": "hospital", "name": "Synthetic Hospital", "phone": "+254 700 000 000",
                        "emergency": "yes", "healthcare:speciality": "gynaecology"}}
        card = hospital_cards([row], -1.28, 36.82)[0]
        self.assertEqual(card["call_url"], "tel:+254700000000")
        self.assertIn("Maternity care listed on map", card["services"])
        self.assertIn("Emergency care listed on map", card["services"])
        self.assertEqual(card["service_status"], "Services need confirmation")
        self.assertNotIn("origin=", card["directions_url"])

    def test_ambiguous_place_requires_selection_before_hospital_search(self):
        places = [{"label": "Synthetic town", "latitude": -1.2, "longitude": 36.8},
                  {"label": "Synthetic town, other county", "latitude": -1.3, "longitude": 36.9}]
        with patch("care.geocode", return_value=places), patch("care.read_json") as request:
            result = find_care({"place": "Synthetic town", "consent": True})
        self.assertTrue(result["choose_location"])
        self.assertEqual(result["places"], places)
        request.assert_not_called()

    def test_gps_is_matched_locally_and_refresh_failure_keeps_unconfirmed_listing(self):
        snapshot = {"elements": [hospital(1, "Synthetic Hospital", -1.28, 36.82)], "source_updated": "2026-09-29"}
        with patch("care.load_directory", return_value=snapshot), patch("care.geocode") as geocode, \
             patch("care.current_map_record", side_effect=CareUnavailable("temporary failure")) as refresh:
            result = find_care({"latitude": -1.28, "longitude": 36.82, "consent": True})
        self.assertEqual(len(result["facilities"]), 1)
        self.assertEqual(result["facilities"][0]["service_status"], "Services need confirmation")
        self.assertEqual(refresh.call_args.args[:2], ("node", "1"))
        self.assertNotIn(-1.28, refresh.call_args.args)
        geocode.assert_not_called()

    def test_missing_directory_is_not_misreported_as_no_hospitals_nearby(self):
        with patch("care.load_directory", side_effect=CareUnavailable("Missing directory")):
            with self.assertRaises(CareUnavailable):
                find_care({"latitude": -1.28, "longitude": 36.82, "consent": True})


class CareApiTests(unittest.TestCase):
    def test_results_are_transient_and_provider_failure_leaves_emergency_available(self):
        server = create_server(0)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        client = build_opener()

        def post(path, body):
            request = Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            return client.open(request, timeout=5)

        try:
            with patch("web_server.find_care") as find:
                with self.assertRaises(HTTPError) as error:
                    post("/api/care", {"latitude": -1.28, "longitude": 36.82})
                self.assertEqual(error.exception.code, 400)
                error.exception.close()
                find.assert_not_called()
            with patch("web_server.find_care", side_effect=CareUnavailable("Search unavailable")):
                with self.assertRaises(HTTPError) as error:
                    post("/api/care", {"latitude": -1.28, "longitude": 36.82, "consent": True})
                self.assertEqual(error.exception.code, 503)
                error.exception.close()
            with post("/api/chat", {"message": "I am bleeding"}) as response:
                self.assertEqual(json.load(response)["route"], "urgent")
        finally:
            server.shutdown()
            server.server_close()
            worker.join()


if __name__ == "__main__":
    unittest.main()
