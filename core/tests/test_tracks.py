# SPDX-License-Identifier: AGPL-3.0-or-later
"""GPS tracks (D-329): reading the files, the devices and their duplicates, the Day on them."""

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from test_day import CANON_ID, FAST_S, Library, day, library, shift  # noqa: F401
from test_worker_api import db_call

from steward import track_files, tracks
from steward.models import Account
from steward.track_files import TrackFileError, parse, thin, when

DAY = datetime(2024, 5, 14, tzinfo=UTC)


def gpx(
    start: datetime = DAY,
    minutes: int = 241,
    creator: str = "OsmAnd~ 4.8.6",
    every: int = 1,
) -> bytes:
    """A walk from A (35.00) at 00:00 UTC to C (35.02) at 04:00 UTC, a point a minute: at 09:00
    to 13:00 of the time of the place (UTC+9, as the longitude says)."""
    points = []
    for m in range(0, minutes, every):
        at = start + timedelta(minutes=m)
        lat = 35.0 + 0.02 * (at - DAY).total_seconds() / (240 * 60)
        points.append(
            f'<trkpt lat="{lat:.7f}" lon="139.0"><ele>12.5</ele>'
            f"<time>{at.strftime('%Y-%m-%dT%H:%M:%SZ')}</time><hdop>2</hdop></trkpt>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<gpx version="1.1" creator="{creator}" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Walk</name><trkseg>{''.join(points)}</trkseg></trk></gpx>"
    ).encode()


# --- Reading files -------------------------------------------------------------------------------


def test_a_gpx_gives_its_points_in_utc_and_its_app_without_the_version() -> None:
    [found] = parse("walk.gpx", gpx(minutes=3))
    [part] = found.parts
    assert found.format == "gpx"
    assert part.sign == "gpx:osmand~"
    assert part.label == "OsmAnd~"
    assert [p.at for p in part.points] == [
        DAY,
        DAY + timedelta(minutes=1),
        DAY + timedelta(minutes=2),
    ]
    assert part.points[0].altitude == 12.5
    # hdop 2: some 10 m.
    assert part.points[0].accuracy == 10.0
    assert part.points[0].utc_offset_min is None
    # The next version of the app gives the same sign.
    [newer] = parse("walk.gpx", gpx(minutes=3, creator="OsmAnd~ 5.0.1"))
    assert newer.parts[0].sign == part.sign


def test_the_device_a_gpx_names_is_its_sign() -> None:
    data = (
        b'<gpx xmlns="http://www.topografix.com/GPX/1/1" creator="Garmin Connect"><metadata><src>'
        b"<device><manufacturer>Garmin</manufacturer><product>eTrex 32x</product>"
        b"<serial>3301</serial></device></src></metadata><trk><trkseg>"
        b'<trkpt lat="1.5" lon="2.5"><time>2024-05-14T10:00:00Z</time></trkpt>'
        b"</trkseg></trk></gpx>"
    )
    [part] = parse("a.gpx", data)[0].parts
    assert (part.sign, part.label) == ("gpx:garmin etrex 32x:3301", "Garmin eTrex 32x")


def test_tcx_kml_and_geojson() -> None:
    tcx = (
        b'<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/'
        b'TrainingCenterDatabase/v2"><Activities><Activity><Lap><Track><Trackpoint>'
        b"<Time>2024-05-14T10:00:00.000Z</Time><Position><LatitudeDegrees>45.1</LatitudeDegrees>"
        b"<LongitudeDegrees>7.2</LongitudeDegrees></Position><AltitudeMeters>300</AltitudeMeters>"
        b"</Trackpoint></Track></Lap><Creator><Name>Forerunner 255</Name><UnitId>77</UnitId>"
        b"</Creator></Activity></Activities></TrainingCenterDatabase>"
    )
    [part] = parse("run.tcx", tcx)[0].parts
    assert (part.sign, part.label) == ("tcx:forerunner 255:77", "Forerunner 255")
    assert (part.points[0].latitude, part.points[0].altitude) == (45.1, 300.0)

    kml = (
        b'<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">'
        b"<Document><Placemark><gx:Track><when>2024-05-14T10:00:00Z</when>"
        b"<when>2024-05-14T10:05:00Z</when><gx:coord>7.2 45.1 300</gx:coord>"
        b"<gx:coord>7.3 45.2 310</gx:coord></gx:Track></Placemark></Document></kml>"
    )
    [found] = parse("history.kml", kml)
    assert found.format == "kml"
    assert found.parts[0].sign is None
    assert [(p.latitude, p.longitude) for p in found.parts[0].points] == [(45.1, 7.2), (45.2, 7.3)]

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [7.2, 45.1, 300]},
                "properties": {"timestamp": 1715680800, "accuracy": 8, "tid": "ph"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [7.3, 45.2]},
                "properties": {"timestamp": 1715681100000, "tid": "ph"},
            },
        ],
    }
    [found] = parse("export.geojson", json.dumps(geojson).encode())
    [part] = found.parts
    assert part.sign == "geojson:ph"
    assert [p.at for p in part.points] == [
        datetime(2024, 5, 14, 10, 0, tzinfo=UTC),
        datetime(2024, 5, 14, 10, 5, tzinfo=UTC),
    ]
    assert part.points[0].accuracy == 8


def test_the_timeline_of_an_android_phone() -> None:
    doc = {
        "semanticSegments": [
            {
                "startTime": "2024-05-14T09:00:00.000+02:00",
                "endTime": "2024-05-14T10:00:00.000+02:00",
                "startTimeTimezoneUtcOffsetMinutes": 120,
                "endTimeTimezoneUtcOffsetMinutes": 120,
                "visit": {"topCandidate": {"placeLocation": {"latLng": "50.05°, 14.34°"}}},
            },
            {
                "startTime": "2024-05-14T10:00:00.000+02:00",
                "endTime": "2024-05-14T11:00:00.000+02:00",
                "timelinePath": [
                    {"point": "50.0600000°, 14.3500000°", "time": "2024-05-14T10:20:00.000+02:00"},
                    {"point": "50.0700000°, 14.3600000°", "time": "2024-05-14T10:40:00.000+02:00"},
                ],
            },
        ],
        "rawSignals": [
            {
                "position": {
                    "LatLng": "50.0650000°, 14.3550000°",
                    "accuracyMeters": 13,
                    "altitudeMeters": 250.5,
                    "source": "GPS",
                    "timestamp": "2024-05-14T10:30:00.000+02:00",
                }
            },
            {"wifiScan": {"deliveryTime": "2024-05-14T10:31:00.000+02:00"}},
        ],
        "userLocationProfile": {},
    }
    [found] = parse("Timeline.json", json.dumps(doc).encode())
    assert found.format == "google_timeline"
    [part] = found.parts
    assert (part.sign, part.label) == ("google-timeline", "Google Timeline")
    hours = [p.at.strftime("%H:%M") for p in part.points]
    # The visit from 07:00 to 08:00 UTC, the path at 08:20 and 08:40, the raw position at 08:30.
    assert hours == ["07:00", "08:00", "08:20", "08:30", "08:40"]
    assert all(p.utc_offset_min == 120 for p in part.points)
    raw = part.points[3]
    assert (raw.latitude, raw.accuracy, raw.altitude) == (50.065, 13.0, 250.5)


def test_the_timeline_of_an_iphone() -> None:
    doc = [
        {
            "startTime": "2024-05-14T10:00:00.000+02:00",
            "endTime": "2024-05-14T11:00:00.000+02:00",
            "timelinePath": [
                {"point": "geo:50.060000,14.350000", "durationMinutesOffsetFromStartTime": "20"},
                {"point": "geo:50.070000,14.360000", "durationMinutesOffsetFromStartTime": "40"},
            ],
        },
        {
            "startTime": "2024-05-14T11:00:00.000+02:00",
            "endTime": "2024-05-14T12:00:00.000+02:00",
            "visit": {"topCandidate": {"placeLocation": "geo:50.080000,14.370000"}},
        },
    ]
    [found] = parse("location-history.json", json.dumps(doc).encode())
    [part] = found.parts
    assert [p.at.strftime("%H:%M") for p in part.points] == ["08:20", "08:40", "09:00", "10:00"]
    assert part.points[0].utc_offset_min == 120


def test_the_old_takeout_keeps_its_devices_apart() -> None:
    records = {
        "locations": [
            {
                "latitudeE7": 501000000,
                "longitudeE7": 143000000,
                "accuracy": 20,
                "timestamp": "2019-06-01T10:00:00.000Z",
                "deviceTag": 11,
                "platformType": "ANDROID",
            },
            {
                "latitudeE7": 502000000,
                "longitudeE7": 144000000,
                "timestampMs": "1559386800000",
                "deviceTag": 22,
            },
        ]
    }
    [found] = parse("Records.json", json.dumps(records).encode())
    assert found.format == "google_records"
    assert [(p.sign, p.label, len(p.points)) for p in found.parts] == [
        ("google-records:11", "Google Timeline (Android)", 1),
        ("google-records:22", "Google Timeline", 1),
    ]
    assert found.parts[0].points[0].latitude == pytest.approx(50.1)

    semantic = {
        "timelineObjects": [
            {
                "placeVisit": {
                    "location": {"latitudeE7": 501000000, "longitudeE7": 143000000},
                    "duration": {
                        "startTimestamp": "2019-06-01T10:00:00Z",
                        "endTimestamp": "2019-06-01T11:00:00Z",
                    },
                }
            }
        ]
    }
    [found] = parse("2019_JUNE.json", json.dumps(semantic).encode())
    assert (found.format, len(found.parts[0].points)) == ("google_semantic", 2)


def test_thinning_and_times() -> None:
    p = track_files.Point
    # One a second; a point near the one before (in space and in time) adds nothing.
    kept = thin(
        [
            p(DAY, 35.0, 139.0),
            p(DAY, 35.1, 139.0),
            p(DAY + timedelta(seconds=10), 35.00001, 139.0),
            p(DAY + timedelta(seconds=70), 35.00001, 139.0),
            p(DAY + timedelta(seconds=80), 35.001, 139.0),
        ]
    )
    assert [(k.at - DAY).seconds for k in kept] == [0, 70, 80]
    assert when("2024-05-14T10:00:00.123+02:00") == (datetime(2024, 5, 14, 8, tzinfo=UTC), 120)
    assert when("2024-05-14T10:00:00Z") == (datetime(2024, 5, 14, 10, tzinfo=UTC), None)
    # Without a zone: UTC, as GPX says.
    assert when("2024-05-14T10:00:00")[0] == datetime(2024, 5, 14, 10, tzinfo=UTC)
    assert when("garbage") == (None, None)


def test_files_that_give_no_track() -> None:
    with pytest.raises(TrackFileError, match="track_file_unknown"):
        parse("a.txt", b"hello")
    with pytest.raises(TrackFileError, match="track_file_broken"):
        parse("a.gpx", b"<gpx><trk>")
    with pytest.raises(TrackFileError, match="track_file_empty"):
        parse("a.gpx", b"<gpx></gpx>")
    with pytest.raises(TrackFileError, match="track_file_unknown"):
        parse("a.json", b'{"settings": 1}')
    bomb = b'<?xml version="1.0"?><!DOCTYPE g [<!ENTITY a "aaaa">]><gpx>&a;</gpx>'
    with pytest.raises(TrackFileError, match="track_file_broken"):
        parse("a.gpx", bomb)


def test_a_zip_gives_its_tracks_and_leaves_out_the_rest() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Takeout/one.gpx", gpx(minutes=2))
        archive.writestr("Takeout/settings.json", b'{"settings": 1}')
        archive.writestr("Takeout/readme.html", b"<html></html>")
    found = parse("takeout.zip", buffer.getvalue())
    assert [f.name for f in found] == ["Takeout/one.gpx"]


# --- Loading into the account --------------------------------------------------------------------


def load(client: TestClient, data: bytes, name: str = "walk.gpx", **params: Any) -> list[Any]:
    response = client.post("/api/tracks/files", params={"name": name} | params, content=data)
    assert response.status_code == 200, response.text
    files: list[Any] = response.json()["files"]
    return files


def join(client: TestClient, device: str, on: str = "2024-05-14") -> None:
    """The Canon went with the device that day."""
    response = client.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": on}
    )
    assert response.is_success, response.text


def devices(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/tracks")
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()["devices"]
    return found


def test_a_file_twice_and_a_newer_export_add_no_point_twice(signed_in: TestClient) -> None:
    [first] = load(signed_in, gpx(minutes=60))
    assert first["status"] == "added"
    assert (first["points"], first["added"], first["device_new"]) == (60, 60, True)
    assert first["device_name"] == "OsmAnd~"

    # The same file again: refused, said where it is.
    [again] = load(signed_in, gpx(minutes=60), name="copy.gpx")
    assert (again["status"], again["same_as"]) == ("same_file", "walk.gpx")

    # The same points in another file (a newer export of the history): nothing new.
    [same] = load(signed_in, gpx(minutes=60, every=2), name="sparse.gpx")
    assert (same["status"], same["added"], same["file_id"]) == ("nothing_new", 0, None)

    # The next export: the old hour again and one more; of the same app, so the same device.
    [more] = load(signed_in, gpx(minutes=120), name="later.gpx")
    assert (more["status"], more["points"], more["added"]) == ("added", 120, 60)
    assert (more["device_id"], more["device_new"]) == (first["device_id"], False)

    [device] = devices(signed_in)
    assert device["points"] == 120
    assert [f["name"] for f in device["files"]] == ["later.gpx", "walk.gpx"]
    assert device["confirmed"] is False

    # The file of the first hour goes: its points with it, those of the second stay.
    assert signed_in.delete(f"/api/tracks/files/{first['file_id']}").status_code == 204
    [device] = devices(signed_in)
    assert device["points"] == 60
    # The last file goes: the device with it.
    assert signed_in.delete(f"/api/tracks/files/{more['file_id']}").status_code == 204
    assert devices(signed_in) == []


def test_a_device_is_named_joined_and_given_cameras(signed_in: TestClient) -> None:
    [phone] = load(signed_in, gpx(minutes=30), name="phone.gpx")
    [logger] = load(
        signed_in,
        gpx(start=DAY + timedelta(minutes=20), minutes=30, creator="GPSLogger"),
        name="logger.gpx",
    )
    assert phone["device_id"] != logger["device_id"]
    # Into a device chosen, or a new one named, whatever the file says.
    [chosen] = load(
        signed_in,
        gpx(start=DAY + timedelta(hours=5), minutes=3, creator="Other"),
        name="other.gpx",
        device_id=phone["device_id"],
    )
    assert chosen["device_id"] == phone["device_id"]
    [named] = load(
        signed_in,
        gpx(start=DAY + timedelta(hours=6), minutes=3, creator="Other"),
        name="named.gpx",
        device_name="Car",
    )
    assert named["device_name"] == "Car"

    device = phone["device_id"]
    assert signed_in.patch(f"/api/tracks/devices/{device}", json={"name": "My phone"}).is_success
    assert signed_in.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": "2024-05-14"}
    ).is_success
    # Twice is once.
    assert signed_in.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": "2024-05-14"}
    ).is_success
    found = {d["name"]: d for d in devices(signed_in)}
    assert found["My phone"]["cameras"] == [CANON_ID]
    assert found["My phone"]["confirmed"] is True

    # The logger was the same phone: joined, the minutes both had are one point a second.
    assert signed_in.post(
        f"/api/tracks/devices/{logger['device_id']}/join", json={"into_id": device}
    ).is_success
    found = {d["name"]: d for d in devices(signed_in)}
    assert "GPSLogger" not in found
    assert found["My phone"]["points"] == 50 + 3
    assert len(found["My phone"]["files"]) == 3
    # The sign of the logger goes with it: its next file comes to the phone.
    [next_one] = load(
        signed_in,
        gpx(start=DAY + timedelta(hours=8), minutes=3, creator="GPSLogger 3.1.4"),
        name="next.gpx",
    )
    assert next_one["device_id"] == device

    # A file goes back to a device of its own; the camera can be taken off.
    moved = signed_in.post(f"/api/tracks/files/{next_one['file_id']}/move", json={"name": "Logger"})
    assert moved.is_success, moved.text
    assert signed_in.delete(
        f"/api/tracks/devices/{device}/cameras",
        params={"camera": CANON_ID, "day": "2024-05-14"},
    ).is_success
    found = {d["name"]: d for d in devices(signed_in)}
    assert found["Logger"]["points"] == 3
    assert found["My phone"]["cameras"] == []

    assert signed_in.delete(f"/api/tracks/devices/{found['Car']['id']}").status_code == 204
    assert "Car" not in {d["name"] for d in devices(signed_in)}
    # Not of the account.
    assert signed_in.delete(f"/api/tracks/devices/{uuid.uuid4()}").status_code == 404


def test_the_days_of_a_device_with_their_photos_and_cameras(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    # 09:00 to 13:00 of the place on May 14, and 23:30 that night to 00:29 on May 15.
    [loaded] = load(signed_in, gpx())
    load(signed_in, gpx(start=DAY + timedelta(hours=14, minutes=30), minutes=60), name="late.gpx")
    device = loaded["device_id"]
    assert signed_in.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": "2024-05-14"}
    ).is_success
    response = signed_in.get(f"/api/tracks/devices/{device}/days")
    assert response.status_code == 200, response.text
    later, first = response.json()["days"]
    assert (later["day"], later["points"], later["cameras"]) == ("2024-05-15", 30, [])
    assert (first["day"], first["points"], first["cameras"]) == ("2024-05-14", 241 + 30, [CANON_ID])
    # The photos of the library lie on May 14: of the Canon among others, the most first.
    assert first["photos"] > 0
    shot = {c["camera"]: c["photos"] for c in first["shot"]}
    assert shot[CANON_ID] > 0
    assert sum(shot.values()) == first["photos"]
    assert [c["photos"] for c in first["shot"]] == sorted(shot.values(), reverse=True)
    assert first["unlocated"] > 0
    assert signed_in.get(f"/api/tracks/devices/{uuid.uuid4()}/days").status_code == 404
    files = {f["name"]: f for f in devices(signed_in)[0]["files"]}
    assert (files["late.gpx"]["first_day"], files["late.gpx"]["last_day"]) == (
        "2024-05-14",
        "2024-05-15",
    )
    assert (files["late.gpx"]["days"], files["walk.gpx"]["days"]) == (2, 1)


def test_a_file_that_is_no_track_says_why(signed_in: TestClient) -> None:
    response = signed_in.post(
        "/api/tracks/files", params={"name": "notes.txt"}, content=b"nothing here"
    )
    assert response.status_code == 422
    assert response.json()["code"] == "track_file_unknown"


# --- The Day -------------------------------------------------------------------------------------


def test_the_day_shows_the_track_and_sets_photos_on_it(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    [loaded] = load(signed_in, gpx())
    join(signed_in, loaded["device_id"])
    found = day(signed_in)
    # No photo of the day tells its zone: the longitude does, roughly (139 degrees: UTC+9).
    assert (found["track_offset_s"], found["track_offset_rough"]) == (9 * 3600, True)
    [track] = found["tracks"]
    assert track["device_id"] == loaded["device_id"]
    assert track["points"][0]["time"] == "2024-05-14T09:00:00"
    assert track["runs"] == [["2024-05-14T09:00:00", "2024-05-14T13:00:00"]]

    # By its clock (11:07, the Canon is 67 minutes fast), on the track at 02:07 UTC.
    photo = library["IMG_0050.JPG"]
    offered = next(s for s in found["suggestions"] if s["asset_id"] == photo)
    assert offered["track_id"] == loaded["device_id"]
    assert offered["latitude"] == pytest.approx(35.0 + 0.02 * 127 / 240, abs=1e-6)
    assert offered["radius_m"] == pytest.approx(15.0)
    # After the track ends (13:00), nothing of it: as before, on the way of the photos.
    late = next(s for s in found["suggestions"] if s["asset_id"] == library["IMG_0201.JPG"])
    assert late["track_id"] is None

    # Set on the track; the clock of the Canon set right: offered again, where the track was.
    point = {"latitude": offered["latitude"], "longitude": offered["longitude"]}
    assert signed_in.put(
        f"/api/assets/{photo}/location", json=point | {"via": "day_track"}
    ).is_success
    assert day(signed_in)["moved"] == []
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    [moved] = day(signed_in)["moved"]
    assert moved["asset_id"] == photo
    assert moved["latitude"] == pytest.approx(35.005, abs=1e-6)
    assert moved["track_id"] == loaded["device_id"]


def test_a_track_is_only_for_the_cameras_joined_to_it_on_the_day(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    [loaded] = load(signed_in, gpx(), device_name="Car")
    device = loaded["device_id"]
    photo = library["IMG_0050.JPG"]
    offered = next(s for s in day(signed_in)["suggestions"] if s["asset_id"] == photo)
    assert offered["track_id"] is None
    # Gone with it another day: not this one.
    assert signed_in.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": "2024-05-15"}
    ).is_success
    found = day(signed_in)
    assert found["tracks"][0]["cameras"] == []
    offered = next(s for s in found["suggestions"] if s["asset_id"] == photo)
    assert offered["track_id"] is None
    assert signed_in.post(
        f"/api/tracks/devices/{device}/cameras", json={"camera": CANON_ID, "day": "2024-05-14"}
    ).is_success
    found = day(signed_in)
    offered = next(s for s in found["suggestions"] if s["asset_id"] == photo)
    assert offered["track_id"] == device
    assert found["tracks"][0]["cameras"] == [CANON_ID]


def test_the_shift_of_a_camera_is_found_by_the_track(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    # Another photo of the Canon with a location, set by hand: at 10:00 by the time of the
    # place (11:07 by its clock), a quarter of the way.
    photo = library["IMG_0050.JPG"]
    assert signed_in.put(
        f"/api/assets/{photo}/location", json={"latitude": 35.005, "longitude": 139.0}
    ).is_success
    owner = day(signed_in)["cameras"][0]["owner_id"]
    params = {"camera": CANON_ID, "owner_id": owner}
    # Without a track: nothing.
    assert signed_in.get("/api/day/2024-05-14/fit", params=params).json() == {"fit": None}

    [loaded] = load(signed_in, gpx())
    response = signed_in.get("/api/day/2024-05-14/fit", params=params)
    assert response.status_code == 200, response.text
    fit = response.json()["fit"]
    assert fit["device_id"] == loaded["device_id"]
    assert fit["shift_s"] == -FAST_S
    assert fit["anchors"] == 2
    assert fit["median_m"] < 5
    # An hour off, the photos lie hundreds of metres from it.
    assert fit["next_m"] is None or fit["next_m"] > 300

    # With the clock set, the photos of the Canon with a location lie on the track: it seems to
    # have gone with it, until joined.
    # (The phone's photos lie on it from the first.)
    assert CANON_ID not in day(signed_in)["tracks"][0]["likely"]
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    [track] = day(signed_in)["tracks"]
    assert track["cameras"] == []
    assert CANON_ID in track["likely"]
    join(signed_in, loaded["device_id"])
    [track] = day(signed_in)["tracks"]
    assert track["cameras"] == [CANON_ID]
    assert CANON_ID not in track["likely"]


def test_fit_finds_the_shift_among_photos_off_the_track() -> None:
    points = [
        tracks.WayPoint(DAY + timedelta(minutes=m), 35.0 + 0.02 * m / 240, 139.0, 5.0)
        for m in range(241)
    ]
    base = datetime(2024, 5, 14, 9, 0)
    anchors = [
        # True local times 09:30, 10:30, 11:30; the clock 7 minutes slow.
        tracks.Anchor(
            uuid.uuid4(),
            base + timedelta(minutes=23 + 60 * i),
            35.0 + 0.02 * (30 + 60 * i) / 240,
            139.0,
        )
        for i in range(3)
    ]
    # One placed wrong by hand: the middle distance leaves it out.
    anchors.append(tracks.Anchor(uuid.uuid4(), base + timedelta(minutes=200), 36.0, 139.0))
    found = tracks.fit(anchors, points, 9 * 3600)
    assert found is not None
    assert found.shift_s == 7 * 60
    assert found.anchors == 4
    assert found.median_m < 5
    # Too few on the track.
    assert tracks.fit(anchors[:1], points, 9 * 3600) is None


def test_a_spot_between_the_points_and_where_the_track_breaks_off() -> None:
    p = tracks.WayPoint
    points = [
        p(DAY, 35.0, 139.0, None),
        p(DAY + timedelta(minutes=2), 35.002, 139.0, 30.0),
        # Ten minutes without a point: broken off.
        p(DAY + timedelta(minutes=12), 35.1, 139.0, None),
    ]
    half = tracks.spot(points, DAY + timedelta(minutes=1))
    assert half is not None
    assert half.latitude == pytest.approx(35.001)
    # The rougher of the two, and a walk of a minute.
    assert half.radius_m == pytest.approx(30.0 + 1.5 * 60)
    assert tracks.spot(points, DAY + timedelta(minutes=7)) is None
    # Just after the end of a run: at it.
    edge = tracks.spot(points, DAY + timedelta(minutes=12, seconds=30))
    assert edge is not None and edge.latitude == 35.1
    assert tracks.spot(points, DAY + timedelta(minutes=20)) is None


def test_a_break_at_one_place_is_a_stay() -> None:
    def way(minutes: int, north: float) -> tracks.Way:
        later = DAY + timedelta(minutes=minutes)
        points = [
            tracks.WayPoint(DAY, 35.0, 139.0, None),
            tracks.WayPoint(later, 35.0 + north, 139.0, None),
        ]
        return tracks.Way(uuid.uuid4(), "Logger", {}, points)

    at = DAY + timedelta(minutes=10)
    # Some 33 m apart after 40 minutes: it stayed there, the circle by the time to the nearer point.
    stay = way(40, 0.0003)
    spot = tracks.spot(stay.points, at)
    assert spot is not None
    assert spot.latitude == pytest.approx(35.000075)
    assert spot.radius_m == pytest.approx(15.0 + 1.5 * 600)
    assert stay.runs() == [(DAY, DAY + timedelta(minutes=40))]
    # Farther on, or longer than an hour: where it was is not known.
    for broken in (way(40, 0.001), way(61, 0.0)):
        assert tracks.spot(broken.points, at) is None
        assert len(broken.runs()) == 2


def test_the_time_of_a_file_is_shifted(signed_in: TestClient) -> None:
    [first] = load(signed_in, gpx(minutes=60), name="first.gpx")
    [second] = load(signed_in, gpx(start=DAY + timedelta(hours=1), minutes=60), name="second.gpx")
    url = f"/api/tracks/files/{first['file_id']}/shift"

    # Half an hour later: its last half hour lands on the seconds of the second file (kept there).
    response = signed_in.put(url, json={"shift_s": 1800})
    assert response.status_code == 200, response.text
    assert response.json() == {"added": 30}
    [device] = devices(signed_in)
    assert device["points"] == 90
    shifted = next(f for f in device["files"] if f["id"] == first["file_id"])
    assert (shifted["shift_s"], shifted["added"]) == (1800, 30)
    assert shifted["start_at"].startswith("2024-05-14T00:30:00")

    # Back: the points it kept go back; those dropped stay dropped.
    assert signed_in.put(url, json={"shift_s": 0}).json() == {"added": 30}
    [device] = devices(signed_in)
    back = next(f for f in device["files"] if f["id"] == first["file_id"])
    assert (back["shift_s"], back["start_at"][:19]) == (0, "2024-05-14T00:00:00")
    assert device["points"] == 90

    assert signed_in.put(url, json={"shift_s": 10**10}).status_code == 422
    gone = f"/api/tracks/files/{uuid.uuid4()}/shift"
    assert signed_in.put(gone, json={"shift_s": 60}).status_code == 404
    assert second["added"] == 60


def test_the_day_shows_the_files_of_a_track_with_their_shift(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    [loaded] = load(signed_in, gpx())
    assert signed_in.put(
        f"/api/tracks/files/{loaded['file_id']}/shift", json={"shift_s": 3600}
    ).is_success
    [track] = day(signed_in)["tracks"]
    assert track["files"] == [{"id": loaded["file_id"], "name": "walk.gpx", "shift_s": 3600}]
    assert track["points"][0]["time"] == "2024-05-14T10:00:00"


def test_tracks_go_into_a_backup_and_back(signed_in: TestClient) -> None:
    [loaded] = load(signed_in, gpx(minutes=10))
    # Shifted: its points are saved so, and the shift with them.
    assert signed_in.put(
        f"/api/tracks/files/{loaded['file_id']}/shift", json={"shift_s": 60}
    ).is_success
    assert signed_in.post(
        f"/api/tracks/devices/{loaded['device_id']}/cameras",
        json={"camera": CANON_ID, "day": "2024-05-14"},
    ).is_success

    async def export(db: Any) -> Any:
        account = (await db.scalars(select(Account))).first()
        return account.id, await tracks.export(db, account.id)

    account_id, saved = db_call(signed_in, export)
    [device] = saved
    assert device["cameras"] == [{"camera": CANON_ID, "day": "2024-05-14"}]
    assert len(device["files"][0]["rows"]) == 10
    assert device["files"][0]["shift_s"] == 60

    signed_in.delete(f"/api/tracks/devices/{loaded['device_id']}")
    counted: dict[str, int] = {}

    async def restore(db: Any) -> None:
        await tracks.restore(
            db,
            account_id,
            saved,
            lambda kind, what: counted.update({what: counted.get(what, 0) + 1}),
        )
        await db.commit()

    db_call(signed_in, restore)
    db_call(signed_in, restore)
    assert counted == {"added": 1, "present": 1}
    [back] = devices(signed_in)
    assert (back["points"], back["cameras"]) == (10, [CANON_ID])
    assert (back["files"][0]["shift_s"], back["start_at"][:19]) == (60, "2024-05-14T00:01:00")


def test_the_card_suggests_the_point_of_a_track_at_the_time_of_the_photo(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    photo = library["IMG_0050.JPG"]

    def track_block() -> dict[str, Any] | None:
        response = signed_in.get(f"/api/assets/{photo}/suggestions")
        assert response.status_code == 200, response.text
        return next((b for b in response.json() if b["module"] == "track"), None)

    # No track loaded: no block.
    assert track_block() is None
    [loaded] = load(signed_in, gpx())
    # A track then, the Canon not joined to it that day: said so.
    block = track_block()
    assert block is not None
    assert (block["candidates"], block["note"]) == ([], "track_not_joined")
    join(signed_in, loaded["device_id"])
    block = track_block()
    assert block is not None
    [candidate] = block["candidates"]
    # At 11:07 by its clock: 02:07 UTC by the zone the longitude tells.
    assert candidate["kind"] == "track"
    assert candidate["latitude"] == pytest.approx(35.0 + 0.02 * 127 / 240, abs=1e-6)
    assert candidate["evidence"]["device"] == loaded["device_name"]
    # With the clock of the Canon set: where the track was at 10:00.
    shift(signed_in, "2024-05-14T00:00:00", "2024-05-15T00:00:00", -FAST_S)
    block = track_block()
    assert block is not None
    assert block["shift_s"] == -FAST_S
    assert block["candidates"][0]["latitude"] == pytest.approx(35.005, abs=1e-6)

    # A photo after the track: said so.
    late = signed_in.get(f"/api/assets/{library['IMG_0201.JPG']}/suggestions").json()
    late_block = next(b for b in late if b["module"] == "track")
    assert (late_block["candidates"], late_block["note"]) == ([], "no_track_then")


def test_a_track_in_a_group_of_the_day(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    # D-337: a track goes into a group as a camera does; out of it, the link to it is gone.
    [loaded] = load(signed_in, gpx())
    load(signed_in, gpx(start=DAY + timedelta(hours=14, minutes=30), minutes=60), name="late.gpx")
    device = loaded["device_id"]
    owner = day(signed_in)["cameras"][0]["owner_id"]
    canon = {"owner_id": owner, "camera": CANON_ID}

    def group(action: str, *members: dict[str, Any], expect: int = 204) -> None:
        response = signed_in.put(
            "/api/day/2024-05-14/groups", json={"action": action, "members": members}
        )
        assert response.status_code == expect, response.text

    group("join", {"device_id": str(uuid.uuid4())}, canon, expect=404)
    group("join", {"device_id": device}, expect=422)
    group("join", {"device_id": device}, canon)
    found = day(signed_in)
    assert found["tracks"][0]["cameras"] == [CANON_ID]
    assert found["groups"] == [
        [canon | {"device_id": None}, {"owner_id": None, "camera": None, "device_id": device}]
    ]
    photo = library["IMG_0050.JPG"]
    assert next(s for s in found["suggestions"] if s["asset_id"] == photo)["track_id"] == device

    group("leave", {"device_id": device})
    found = day(signed_in)
    assert found["tracks"][0]["cameras"] == []
    assert found["groups"] == []
    # The link of another day stays.
    join(signed_in, device, on="2024-05-15")
    group("join", {"device_id": device}, canon)
    group("leave", canon)
    days = signed_in.get(f"/api/tracks/devices/{device}/days").json()["days"]
    assert [(d["day"], d["cameras"]) for d in days] == [
        ("2024-05-15", [CANON_ID]),
        ("2024-05-14", []),
    ]


def test_the_track_has_the_photos_with_a_location_too(
    signed_in: TestClient,
    library: Library,  # noqa: F811
) -> None:
    [loaded] = load(signed_in, gpx())
    # Not joined to the camera: nothing is said of its photos.
    assert day(signed_in)["over"] == []
    join(signed_in, loaded["device_id"])
    found = day(signed_in)
    # 12:07 by its clock: the track is north of the place the camera recorded.
    [over] = found["over"]
    assert over["asset_id"] == library["IMG_0100.JPG"]
    assert over["track_id"] == loaded["device_id"]
    assert over["latitude"] == pytest.approx(35.0 + 0.02 * 187 / 240, abs=1e-6)
    assert over["distance_m"] > 500
    # Only told apart: not among the points offered to the photos to place.
    assert over["asset_id"] not in {s["asset_id"] for s in found["suggestions"]}
    # Set on the track: there already, nothing more to say.
    point = {"latitude": over["latitude"], "longitude": over["longitude"], "via": "day_track"}
    assert signed_in.put(f"/api/assets/{over['asset_id']}/location", json=point).is_success
    assert day(signed_in)["over"] == []
