# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading the files of GPS tracks (D-329): GPX, TCX, KML, GeoJSON and the exports of Google
Timeline (the one of the phone since 2024, the iPhone one, and the older Takeout ones). Only the
standard library: XML through `xml.etree` (the expat of Python 3.12 stops the entity bombs; a
file that declares entities is refused anyway), JSON through `json`.

What a file says of the device that recorded it is seldom more than the name of the app
(`creator` of GPX): it gives a sign, by which the next file of the same goes to the same device;
the user names the device and joins two into one. Every time is turned into UTC; where the file
gave the local offset with it (Google), the offset is kept: it tells the zone of the day.
"""

import io
import json
import math
import re
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from xml.etree import ElementTree

# The largest file read (a Timeline of years is some hundred MB), and in a ZIP all its files.
MOST_BYTES = 300 * 1024 * 1024
MOST_ZIP_BYTES = 1024 * 1024 * 1024
MOST_ZIP_FILES = 2000
# A point is not kept when it is this near the one kept before it, in space and in time both:
# years of a Timeline are millions of points, most of them of someone sitting still.
THIN_M = 5.0
THIN_S = 60
# GPX gives how good a point is as hdop; this many metres for each unit of it.
HDOP_M = 5.0

EXTENSIONS = (".gpx", ".tcx", ".kml", ".geojson", ".json")


class TrackFileError(Exception):
    """A file that gives no track: `code` says why (for the user, in their language)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Point:
    at: datetime
    latitude: float
    longitude: float
    altitude: float | None = None
    accuracy: float | None = None
    utc_offset_min: int | None = None


@dataclass
class Part:
    """The points of one device in a file (an old Takeout has several devices in one)."""

    # What the file says of the device; None: nothing.
    sign: str | None
    # A name to give a new device.
    label: str
    points: list[Point] = field(default_factory=list)


@dataclass
class Parsed:
    name: str
    format: str
    parts: list[Part]
    # The bytes it was read from (one file of a ZIP), for its sha256.
    data: bytes = b""


# --- Common -------------------------------------------------------------------------------------


def parse(name: str, data: bytes) -> list[Parsed]:
    """The tracks of a file (several for a ZIP), each thinned (`thin`) and in order of time."""
    if len(data) > MOST_BYTES:
        raise TrackFileError("track_file_too_big")
    if data[:4] == b"PK\x03\x04":
        return list(_zip(data))
    found = _one(name, data)
    return [found]


def _zip(data: bytes) -> Iterator[Parsed]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise TrackFileError("track_file_broken") from error
    entries = [
        e
        for e in archive.infolist()
        if not e.is_dir()
        and e.filename.lower().endswith(EXTENSIONS)
        and not e.filename.split("/")[-1].startswith(".")
    ]
    if len(entries) > MOST_ZIP_FILES:
        raise TrackFileError("track_file_too_big")
    if sum(e.file_size for e in entries) > MOST_ZIP_BYTES:
        raise TrackFileError("track_file_too_big")
    any_read = False
    for entry in entries:
        if entry.file_size > MOST_BYTES:
            raise TrackFileError("track_file_too_big")
        raw = archive.read(entry)
        try:
            found = _one(entry.filename, raw)
        except TrackFileError:
            # A JSON of a Takeout that is no track (settings, places) is left out.
            continue
        any_read = True
        yield found
    if not any_read:
        raise TrackFileError("track_file_empty")


def _one(name: str, data: bytes) -> Parsed:
    head = data[:512].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"<"):
        parsed = _xml(name, data)
    elif head.startswith((b"{", b"[")):
        parsed = _json(name, data)
    else:
        raise TrackFileError("track_file_unknown")
    parsed.data = data
    for part in parsed.parts:
        part.points = thin(part.points)
    parsed.parts = [p for p in parsed.parts if p.points]
    if not parsed.parts:
        raise TrackFileError("track_file_empty")
    return parsed


def thin(points: Iterable[Point]) -> list[Point]:
    """In order of time, one a second (the first), and without those that add nothing: nearer
    than `THIN_M` and `THIN_S` both to the point kept before."""
    kept: list[Point] = []
    for point in sorted(points, key=lambda p: p.at):
        if kept:
            last = kept[-1]
            apart_s = (point.at - last.at).total_seconds()
            if apart_s < 1:
                continue
            near = _distance_m(last.latitude, last.longitude, point.latitude, point.longitude)
            if near < THIN_M and apart_s < THIN_S:
                continue
        kept.append(point)
    return kept


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(h)))


def _point(
    at: datetime | None,
    latitude: float | None,
    longitude: float | None,
    altitude: float | None = None,
    accuracy: float | None = None,
    offset_min: int | None = None,
) -> Point | None:
    if at is None or latitude is None or longitude is None:
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    # "Null Island": what a broken fix writes.
    if latitude == 0 and longitude == 0:
        return None
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        return None
    return Point(
        at=at,
        latitude=latitude,
        longitude=longitude,
        altitude=altitude if altitude is not None and math.isfinite(altitude) else None,
        accuracy=accuracy if accuracy is not None and math.isfinite(accuracy) else None,
        utc_offset_min=offset_min,
    )


def _float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def when(value: Any) -> tuple[datetime | None, int | None]:
    """A time as files write it: ISO 8601 (with Z, an offset, or none: UTC), or seconds or
    milliseconds since 1970. In UTC to the whole second, with the offset it was given in
    (minutes), where it was given one other than Z."""
    if value is None or isinstance(value, bool):
        return None, None
    if isinstance(value, int | float) or (isinstance(value, str) and value.strip().isdigit()):
        number = float(value)
        if number > 1e12:
            number /= 1000
        try:
            at = datetime.fromtimestamp(number, UTC)
        except (OverflowError, OSError, ValueError):
            return None, None
        return at.replace(microsecond=0), None
    text = str(value).strip()
    try:
        at = datetime.fromisoformat(text)
    except ValueError:
        return None, None
    offset: int | None = None
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    elif not text.endswith(("Z", "z")):
        delta = at.utcoffset()
        offset = round(delta.total_seconds() / 60) if delta is not None else None
    if not 1900 <= at.year <= 2200:
        return None, None
    return at.astimezone(UTC).replace(microsecond=0), offset


def _clean_creator(creator: str) -> str:
    """The name of an app without its version and its web address: "OsmAnd~ 4.8.6" -> "OsmAnd~",
    so that its next version gives the same sign."""
    text = re.sub(r"https?://\S+", " ", creator)
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\bv?\d+(?:\.\d+)+\w*", " ", text)
    text = re.sub(r"\s+-\s*$", " ", text.strip())
    return re.sub(r"\s+", " ", text).strip(" -,;")


def _sign(kind: str, *said: str | None) -> str | None:
    words = [re.sub(r"\s+", " ", s).strip().lower() for s in said if s and s.strip()]
    return f"{kind}:{':'.join(words)}" if words else None


# --- XML: GPX, TCX, KML -------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(element: ElementTree.Element, name: str) -> Iterator[ElementTree.Element]:
    for child in element:
        if _local(child.tag) == name:
            yield child


def _child(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    return next(_children(element, name), None)


def _text(element: ElementTree.Element | None, *path: str) -> str | None:
    for name in path:
        if element is None:
            return None
        element = _child(element, name)
    if element is None or element.text is None:
        return None
    return element.text.strip() or None


def _xml(name: str, data: bytes) -> Parsed:
    if b"<!ENTITY" in data[:65536]:
        raise TrackFileError("track_file_broken")
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise TrackFileError("track_file_broken") from error
    kind = _local(root.tag).lower()
    if kind == "gpx":
        return _gpx(name, root)
    if kind == "trainingcenterdatabase":
        return _tcx(name, root)
    if kind == "kml":
        return _kml(name, root)
    raise TrackFileError("track_file_unknown")


def _gpx(name: str, root: ElementTree.Element) -> Parsed:
    creator = _clean_creator(root.get("creator") or "")
    metadata = _child(root, "metadata")
    # The proposed `<src><device>` of GPX 1.1.1, where a device writes it.
    device = None
    if metadata is not None:
        src = _child(metadata, "src")
        if src is not None:
            device = _child(src, "device")
    device_name = " ".join(
        t for t in (_text(device, n) for n in ("manufacturer", "product", "model")) if t
    )
    serial = _text(device, "serial")
    points: list[Point] = []
    for element in root.iter():
        if _local(element.tag) not in ("trkpt", "wpt", "rtept"):
            continue
        at, offset = when(_text(element, "time"))
        hdop = _float(_text(element, "hdop"))
        found = _point(
            at,
            _float(element.get("lat")),
            _float(element.get("lon")),
            _float(_text(element, "ele")),
            hdop * HDOP_M if hdop is not None else None,
            offset,
        )
        if found is not None:
            points.append(found)
    if device_name:
        sign = _sign("gpx", device_name, serial)
        label = device_name
    else:
        sign = _sign("gpx", creator)
        label = creator or _base(name)
    return Parsed(name, "gpx", [Part(sign, label, points)])


def _tcx(name: str, root: ElementTree.Element) -> Parsed:
    points: list[Point] = []
    sign: str | None = None
    label = _base(name)
    for element in root.iter():
        tag = _local(element.tag)
        if tag == "Creator" and sign is None:
            device = _text(element, "Name")
            if device:
                sign = _sign("tcx", device, _text(element, "UnitId"))
                label = device
        elif tag == "Trackpoint":
            at, offset = when(_text(element, "Time"))
            position = _child(element, "Position")
            found = _point(
                at,
                _float(_text(position, "LatitudeDegrees")),
                _float(_text(position, "LongitudeDegrees")),
                _float(_text(element, "AltitudeMeters")),
                None,
                offset,
            )
            if found is not None:
                points.append(found)
    return Parsed(name, "tcx", [Part(sign, label, points)])


def _kml(name: str, root: ElementTree.Element) -> Parsed:
    points: list[Point] = []
    for element in root.iter():
        tag = _local(element.tag)
        if tag == "Track":
            # gx:Track: <when> and <gx:coord> one after another, pair by pair.
            times = [when(e.text)[0] for e in element if _local(e.tag) == "when"]
            coords = [e.text or "" for e in element if _local(e.tag) == "coord"]
            for at, coord in zip(times, coords, strict=False):
                parts = coord.split()
                if len(parts) >= 2:
                    found = _point(
                        at,
                        _float(parts[1]),
                        _float(parts[0]),
                        _float(parts[2]) if len(parts) > 2 else None,
                    )
                    if found is not None:
                        points.append(found)
        elif tag == "Placemark":
            stamp = next((e for e in element.iter() if _local(e.tag) == "TimeStamp"), None)
            spot = next((e for e in element.iter() if _local(e.tag) == "Point"), None)
            if stamp is None or spot is None:
                continue
            at, offset = when(_text(stamp, "when"))
            parts = (_text(spot, "coordinates") or "").split(",")
            if len(parts) >= 2:
                found = _point(at, _float(parts[1]), _float(parts[0]), None, None, offset)
                if found is not None:
                    points.append(found)
    return Parsed(name, "kml", [Part(None, _base(name), points)])


def _base(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0][:128] or "Track"


# --- JSON: Google Timeline, GeoJSON -------------------------------------------------------------

GOOGLE = "google-timeline"
GOOGLE_LABEL = "Google Timeline"


def _json(name: str, data: bytes) -> Parsed:
    try:
        doc = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise TrackFileError("track_file_broken") from error
    if isinstance(doc, dict):
        if "semanticSegments" in doc or "rawSignals" in doc:
            return Parsed(name, "google_timeline", [Part(GOOGLE, GOOGLE_LABEL, _timeline(doc))])
        if isinstance(doc.get("locations"), list):
            return Parsed(name, "google_records", _records(doc["locations"]))
        if isinstance(doc.get("timelineObjects"), list):
            return Parsed(name, "google_semantic", [Part(GOOGLE, GOOGLE_LABEL, _semantic(doc))])
        if doc.get("type") in ("FeatureCollection", "Feature"):
            return _geojson(name, doc)
    if isinstance(doc, list) and any(
        isinstance(i, dict) and ("startTime" in i or "timelinePath" in i) for i in doc[:50]
    ):
        return Parsed(name, "google_timeline", [Part(GOOGLE, GOOGLE_LABEL, _timeline_list(doc))])
    raise TrackFileError("track_file_unknown")


def latlng(value: Any) -> tuple[float | None, float | None]:
    """A place as Google writes it: "50.0506312°, 14.3439906°", "geo:50.05,14.34", or E7."""
    if isinstance(value, dict):
        for lat_key, lon_key in (("latitudeE7", "longitudeE7"), ("latE7", "lngE7")):
            lat, lon = _float(value.get(lat_key)), _float(value.get(lon_key))
            if lat is not None and lon is not None:
                return lat / 1e7, lon / 1e7
        for key in ("latLng", "LatLng", "point", "placeLocation"):
            if key in value:
                return latlng(value[key])
        return None, None
    if not isinstance(value, str):
        return None, None
    text = value.strip().removeprefix("geo:").replace("°", "")
    parts = text.split(",")
    if len(parts) != 2:
        return None, None
    return _float(parts[0]), _float(parts[1])


def _at(value: Any, utc_offset_min: Any = None) -> tuple[datetime | None, int | None]:
    at, offset = when(value)
    given = _float(utc_offset_min)
    return at, int(given) if given is not None else offset


def _timeline(doc: dict[str, Any]) -> list[Point]:
    """The export of the phone (Android, since 2024): the paths and the places of the segments
    and the raw positions; the same moment in two of them is one point (`thin`)."""
    points: list[Point] = []
    for segment in doc.get("semanticSegments") or []:
        if not isinstance(segment, dict):
            continue
        offset = segment.get("startTimeTimezoneUtcOffsetMinutes")
        for step in segment.get("timelinePath") or []:
            if isinstance(step, dict):
                at, off = _at(step.get("time"), offset)
                _add(points, at, latlng(step.get("point")), off)
        _ends(points, segment, offset)
    for signal in doc.get("rawSignals") or []:
        position = signal.get("position") if isinstance(signal, dict) else None
        if isinstance(position, dict):
            at, off = _at(position.get("timestamp"))
            lat, lon = latlng(position.get("LatLng") or position.get("latLng"))
            found = _point(
                at,
                lat,
                lon,
                _float(position.get("altitudeMeters")),
                _float(position.get("accuracyMeters")),
                off,
            )
            if found is not None:
                points.append(found)
    return points


def _ends(points: list[Point], segment: dict[str, Any], offset: Any) -> None:
    """A visit is a place from its start to its end; a trip, its start and its end."""
    start, start_off = _at(segment.get("startTime"), offset)
    end, end_off = _at(segment.get("endTime"), segment.get("endTimeTimezoneUtcOffsetMinutes"))
    visit = segment.get("visit")
    if isinstance(visit, dict):
        place = latlng((visit.get("topCandidate") or {}).get("placeLocation"))
        _add(points, start, place, start_off)
        _add(points, end, place, end_off)
    activity = segment.get("activity")
    if isinstance(activity, dict):
        _add(points, start, latlng(activity.get("start")), start_off)
        _add(points, end, latlng(activity.get("end")), end_off)


def _add(
    points: list[Point],
    at: datetime | None,
    place: tuple[float | None, float | None],
    offset: int | None,
) -> None:
    found = _point(at, place[0], place[1], None, None, offset)
    if found is not None:
        points.append(found)


def _timeline_list(doc: list[Any]) -> list[Point]:
    """The export of the iPhone: a list of visits and trips; the points of a path are minutes
    from the start of its entry."""
    points: list[Point] = []
    for entry in doc:
        if not isinstance(entry, dict):
            continue
        start, offset = _at(entry.get("startTime"))
        path = entry.get("timelinePath")
        if isinstance(path, list) and start is not None:
            for step in path:
                if not isinstance(step, dict):
                    continue
                minutes = _float(step.get("durationMinutesOffsetFromStartTime"))
                at = start + timedelta(minutes=minutes) if minutes is not None else None
                if at is None:
                    at, _ = _at(step.get("time"))
                _add(points, at, latlng(step.get("point")), offset)
        _ends(points, entry, None)
    return points


def _records(locations: list[Any]) -> list[Part]:
    """`Records.json` of the old Takeout: every position, of every device (`deviceTag`)."""
    parts: dict[str, Part] = {}
    for item in locations:
        if not isinstance(item, dict):
            continue
        at, offset = _at(item.get("timestamp") or item.get("timestampMs"))
        lat, lon = latlng(item)
        found = _point(
            at, lat, lon, _float(item.get("altitude")), _float(item.get("accuracy")), offset
        )
        if found is None:
            continue
        tag = str(item.get("deviceTag") or "")
        platform = str(item.get("platformType") or "").strip()
        part = parts.get(tag)
        if part is None:
            label = f"{GOOGLE_LABEL} ({platform.title()})" if platform else GOOGLE_LABEL
            part = parts[tag] = Part(f"google-records:{tag}" if tag else GOOGLE, label)
        part.points.append(found)
    return list(parts.values())


def _semantic(doc: dict[str, Any]) -> list[Point]:
    """A month of the Semantic Location History of the old Takeout: visits and trips."""
    points: list[Point] = []
    for item in doc.get("timelineObjects") or []:
        if not isinstance(item, dict):
            continue
        visit = item.get("placeVisit")
        if isinstance(visit, dict):
            duration = visit.get("duration") or {}
            place = latlng(visit.get("location") or {})
            for key in ("startTimestamp", "endTimestamp"):
                at, offset = _at(duration.get(key) or duration.get(key + "Ms"))
                _add(points, at, place, offset)
        trip = item.get("activitySegment")
        if isinstance(trip, dict):
            duration = trip.get("duration") or {}
            for key, spot in (("startTimestamp", "startLocation"), ("endTimestamp", "endLocation")):
                at, offset = _at(duration.get(key) or duration.get(key + "Ms"))
                _add(points, at, latlng(trip.get(spot) or {}), offset)
    return points


TIME_KEYS = ("timestamp", "time", "datetime", "date", "recorded_at", "created_at", "tst")
ACCURACY_KEYS = ("accuracy", "acc", "horizontal_accuracy")
DEVICE_KEYS = ("device", "device_id", "deviceId", "tid", "source_device")


def _geojson(name: str, doc: dict[str, Any]) -> Parsed:
    """Points with a time in their properties (Dawarich, OwnTracks and the like), and lines
    with the times of their points (`coordinateProperties.times`)."""
    features = doc.get("features") if doc.get("type") == "FeatureCollection" else [doc]
    parts: dict[str, Part] = {}
    for feature in features or []:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry") or {}
        props = feature.get("properties") or {}
        if not isinstance(geometry, dict) or not isinstance(props, dict):
            continue
        device = next((str(props[k]) for k in DEVICE_KEYS if props.get(k)), "")
        part = parts.get(device)
        if part is None:
            part = parts[device] = Part(
                _sign("geojson", device) if device else None, device or _base(name)
            )
        coordinates = geometry.get("coordinates")
        if geometry.get("type") == "Point" and isinstance(coordinates, list):
            at, offset = _at(next((props[k] for k in TIME_KEYS if props.get(k)), None))
            accuracy = next((_float(props[k]) for k in ACCURACY_KEYS if k in props), None)
            found = _coordinate(at, coordinates, accuracy, offset, props.get("altitude"))
            if found is not None:
                part.points.append(found)
        elif geometry.get("type") == "LineString" and isinstance(coordinates, list):
            times = (props.get("coordinateProperties") or {}).get("times") or props.get("times")
            if isinstance(times, list):
                for value, coordinate in zip(times, coordinates, strict=False):
                    at, offset = _at(value)
                    found = _coordinate(at, coordinate, None, offset, None)
                    if found is not None:
                        part.points.append(found)
    return Parsed(name, "geojson", list(parts.values()))


def _coordinate(
    at: datetime | None, coordinate: Any, accuracy: float | None, offset: int | None, alt: Any
) -> Point | None:
    if not isinstance(coordinate, list) or len(coordinate) < 2:
        return None
    altitude = _float(coordinate[2]) if len(coordinate) > 2 else _float(alt)
    return _point(at, _float(coordinate[1]), _float(coordinate[0]), altitude, accuracy, offset)
