"""Import Apple Health export.xml into SQLite (no HealthKit signing required)."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from apple_health import store

# Maps export type strings -> internal kind keys
_QUANTITY_TYPES: dict[str, tuple[str, str]] = {
    "HKQuantityTypeIdentifierStepCount": ("steps", "count"),
    "HKQuantityTypeIdentifierHeartRate": ("heart_rate", "count/min"),
    "HKQuantityTypeIdentifierRestingHeartRate": ("resting_heart_rate", "count/min"),
    "HKQuantityTypeIdentifierActiveEnergyBurned": ("active_energy", "kcal"),
    "HKQuantityTypeIdentifierDistanceWalkingRunning": ("distance", "m"),
}

_CATEGORY_TYPES: dict[str, str] = {
    "HKCategoryTypeIdentifierSleepAnalysis": "sleep",
}


def _parse_apple_datetime(raw: str) -> str:
    # export uses "2024-01-01 12:00:00 +0800"
    dt = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S %z")
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _record_key(elem: ET.Element, type_name: str) -> str:
    sample_uuid = (elem.get("uuid") or "").strip()
    if sample_uuid:
        return sample_uuid
    return ":".join(
        (
            elem.get("sourceVersion") or "",
            elem.get("sourceName") or "",
            elem.get("startDate") or "",
            elem.get("endDate") or "",
            type_name,
        )
    )


def _workout_key(elem: ET.Element, start: str, end: str) -> str:
    sample_uuid = (elem.get("uuid") or "").strip()
    if sample_uuid:
        return sample_uuid
    return ":".join(
        (
            "workout",
            elem.get("sourceName") or "",
            start,
            end,
            elem.get("workoutActivityType") or "",
        )
    )


def _duration_sec(raw: str | None, unit: str | None) -> float:
    value = float(raw or 0)
    key = (unit or "min").strip().lower()
    if key in {"s", "sec", "second", "seconds"}:
        return value
    if key in {"h", "hr", "hour", "hours"}:
        return value * 3600.0
    return value * 60.0


def _distance_m(raw: str | None, unit: str | None) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    key = (unit or "km").strip().lower()
    if key in {"mi", "mile", "miles"}:
        return value * 1609.344
    if key in {"m", "meter", "meters"}:
        return value
    return value * 1000.0


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def already_imported(path: Path, digest: str) -> bool:
    store.init_db()
    with store.connect() as conn:
        row = conn.execute(
            "SELECT sha256 FROM import_log WHERE path = ?", (str(path.resolve()),)
        ).fetchone()
        return bool(row and row["sha256"] == digest)


def mark_imported(path: Path, digest: str) -> None:
    store.init_db()
    with store.connect() as conn:
        conn.execute(
            """
            INSERT INTO import_log (path, sha256, imported_at)
            VALUES (?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET sha256=excluded.sha256, imported_at=excluded.imported_at
            """,
            (str(path.resolve()), digest, store.utc_now_iso()),
        )


def import_export_xml(
    path: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    digest = file_sha256(path)
    if not force and already_imported(path, digest):
        return {"skipped": True, "reason": "unchanged", "path": str(path)}

    quantities: list[dict[str, Any]] = []
    categories: list[dict[str, Any]] = []
    workouts: list[dict[str, Any]] = []

    context = ET.iterparse(path, events=("end",))
    for _event, elem in context:
        tag = elem.tag
        if tag == "Record":
            t = elem.get("type") or ""
            if t in _QUANTITY_TYPES:
                kind, unit = _QUANTITY_TYPES[t]
                quantities.append(
                    {
                        "uuid": _record_key(elem, t),
                        "kind": kind,
                        "value": float(elem.get("value") or 0),
                        "unit": unit,
                        "start_at": _parse_apple_datetime(elem.get("startDate") or ""),
                        "end_at": _parse_apple_datetime(elem.get("endDate") or ""),
                        "source_name": elem.get("sourceName"),
                        "source_bundle": elem.get("sourceName"),
                        "metadata_json": None,
                    }
                )
            elif t in _CATEGORY_TYPES:
                categories.append(
                    {
                        "uuid": _record_key(elem, t),
                        "kind": _CATEGORY_TYPES[t],
                        "value": elem.get("value") or "",
                        "start_at": _parse_apple_datetime(elem.get("startDate") or ""),
                        "end_at": _parse_apple_datetime(elem.get("endDate") or ""),
                        "source_name": elem.get("sourceName"),
                        "source_bundle": elem.get("sourceName"),
                        "metadata_json": None,
                    }
                )
        elif tag == "Workout":
            start = _parse_apple_datetime(elem.get("startDate") or "")
            end = _parse_apple_datetime(elem.get("endDate") or "")
            workouts.append(
                {
                    "uuid": _workout_key(elem, start, end),
                    "activity_type": (elem.get("workoutActivityType") or "unknown").replace(
                        "HKWorkoutActivityType", ""
                    ),
                    "start_at": start,
                    "end_at": end,
                    "duration_sec": _duration_sec(elem.get("duration"), elem.get("durationUnit")),
                    "energy_kcal": _optional_float(elem.get("totalEnergyBurned")),
                    "distance_m": _distance_m(elem.get("totalDistance"), elem.get("totalDistanceUnit")),
                    "source_name": elem.get("sourceName"),
                    "metadata_json": None,
                }
            )
        elem.clear()

    qn = store.upsert_quantities(quantities)
    cn = store.upsert_categories(categories)
    wn = store.upsert_workouts(workouts)
    mark_imported(path, digest)
    return {
        "skipped": False,
        "path": str(path),
        "imported": {"quantities": qn, "categories": cn, "workouts": wn},
    }


def _optional_float(raw: str | None) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None
