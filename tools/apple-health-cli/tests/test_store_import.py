"""Tests for SQLite store and export.xml import (no HealthKit)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from typer.testing import CliRunner

from apple_health import import_xml, store
from apple_health.cli import app


@pytest.fixture()
def tmp_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db = tmp_path / "health.db"
    data = tmp_path / "data"
    monkeypatch.setattr(store, "DB_FILE", db)
    monkeypatch.setattr(store, "DATA_DIR", data)
    return db


def test_upsert_and_query_steps(tmp_db: Path) -> None:
    store.upsert_quantities(
        [
            {
                "uuid": "a1",
                "kind": "steps",
                "value": 100.0,
                "unit": "count",
                "start_at": "2024-06-01T00:00:00+00:00",
                "end_at": "2024-06-01T01:00:00+00:00",
                "source_name": "Watch",
                "source_bundle": "com.apple.health",
                "metadata_json": None,
            }
        ]
    )
    rows = store.query_quantities("steps", "2024-05-31T00:00:00+00:00", "2024-06-02T00:00:00+00:00")
    assert len(rows) == 1
    assert rows[0]["value"] == 100.0


def test_import_xml_minimal(tmp_db: Path, tmp_path: Path) -> None:
    xml_path = tmp_path / "export.xml"
    root = ET.Element(
        "HealthData",
        locale="en_US",
    )
    rec = ET.SubElement(
        root,
        "Record",
        type="HKQuantityTypeIdentifierStepCount",
        value="42",
        startDate="2024-06-01 08:00:00 +0000",
        endDate="2024-06-01 09:00:00 +0000",
        sourceName="iPhone",
    )
    tree = ET.ElementTree(root)
    tree.write(xml_path, encoding="UTF-8", xml_declaration=True)

    result = import_xml.import_export_xml(xml_path)
    assert result["skipped"] is False
    assert result["imported"]["quantities"] == 1
    rows = store.query_quantities("steps", "2024-05-31T00:00:00+00:00", "2024-06-02T00:00:00+00:00")
    assert rows[0]["value"] == 42.0

    again = import_xml.import_export_xml(xml_path)
    assert again["skipped"] is True


def _write_health_xml(path: Path, root: ET.Element) -> None:
    ET.ElementTree(root).write(path, encoding="UTF-8", xml_declaration=True)


def test_import_keeps_samples_that_start_on_the_same_second(tmp_db: Path, tmp_path: Path) -> None:
    xml_path = tmp_path / "export.xml"
    root = ET.Element("HealthData")
    start = "2024-06-01 08:00:00 +0000"
    ET.SubElement(
        root,
        "Record",
        type="HKQuantityTypeIdentifierStepCount",
        value="10",
        unit="count",
        startDate=start,
        endDate="2024-06-01 08:01:00 +0000",
        sourceName="iPhone",
        sourceVersion="17.0",
        uuid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1",
    )
    ET.SubElement(
        root,
        "Record",
        type="HKQuantityTypeIdentifierStepCount",
        value="25",
        unit="count",
        startDate=start,
        endDate="2024-06-01 08:01:00 +0000",
        sourceName="iPhone",
        sourceVersion="17.0",
        uuid="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa2",
    )
    ET.SubElement(
        root,
        "Record",
        type="HKQuantityTypeIdentifierStepCount",
        value="4",
        unit="count",
        startDate=start,
        endDate="2024-06-01 08:05:00 +0000",
        sourceName="Watch",
        sourceVersion="10.0",
    )
    ET.SubElement(
        root,
        "Record",
        type="HKQuantityTypeIdentifierStepCount",
        value="6",
        unit="count",
        startDate=start,
        endDate="2024-06-01 08:09:00 +0000",
        sourceName="iPhone",
        sourceVersion="10.0",
    )
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeRunning",
        duration="30",
        durationUnit="min",
        totalDistance="5",
        totalDistanceUnit="km",
        sourceName="Watch",
        startDate=start,
        endDate="2024-06-01 08:30:00 +0000",
    )
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeRunning",
        duration="12",
        durationUnit="min",
        totalDistance="1",
        totalDistanceUnit="mi",
        sourceName="iPhone",
        startDate=start,
        endDate="2024-06-01 08:12:00 +0000",
    )
    _write_health_xml(xml_path, root)

    import_xml.import_export_xml(xml_path)
    steps = store.query_quantities("steps", "2024-06-01T00:00:00+00:00", "2024-06-02T00:00:00+00:00")
    assert sorted(row["value"] for row in steps) == [4.0, 6.0, 10.0, 25.0]
    workouts = store.query_workouts("2024-06-01T00:00:00+00:00", "2024-06-02T00:00:00+00:00")
    assert len(workouts) == 2


def test_import_converts_workout_duration_and_distance(tmp_db: Path, tmp_path: Path) -> None:
    xml_path = tmp_path / "export.xml"
    root = ET.Element("HealthData")
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeRunning",
        duration="30",
        durationUnit="min",
        totalDistance="5",
        totalDistanceUnit="km",
        sourceName="Watch",
        startDate="2024-06-01 08:00:00 +0000",
        endDate="2024-06-01 08:30:00 +0000",
    )
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeWalking",
        duration="90",
        durationUnit="sec",
        totalDistance="100",
        totalDistanceUnit="m",
        sourceName="Watch",
        startDate="2024-06-01 09:00:00 +0000",
        endDate="2024-06-01 09:01:30 +0000",
    )
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeCycling",
        duration="1",
        totalDistance="2",
        sourceName="Watch",
        startDate="2024-06-01 10:00:00 +0000",
        endDate="2024-06-01 11:00:00 +0000",
    )
    ET.SubElement(
        root,
        "Workout",
        workoutActivityType="HKWorkoutActivityTypeRunning",
        duration="10",
        durationUnit="min",
        totalDistance="1",
        totalDistanceUnit="mi",
        sourceName="iPhone",
        startDate="2024-06-01 12:00:00 +0000",
        endDate="2024-06-01 12:10:00 +0000",
    )
    _write_health_xml(xml_path, root)

    import_xml.import_export_xml(xml_path)
    workouts = {
        (row["activity_type"], row["source_name"]): row
        for row in store.query_workouts("2024-06-01T00:00:00+00:00", "2024-06-02T00:00:00+00:00")
    }
    running = workouts[("Running", "Watch")]
    assert running["duration_sec"] == 1800
    assert running["distance_m"] == 5000
    walking = workouts[("Walking", "Watch")]
    assert walking["duration_sec"] == 90
    assert walking["distance_m"] == 100
    cycling = workouts[("Cycling", "Watch")]
    assert cycling["duration_sec"] == 60
    assert cycling["distance_m"] == 2000
    mile = workouts[("Running", "iPhone")]
    assert mile["duration_sec"] == 600
    assert mile["distance_m"] == pytest.approx(1609.344)


def test_query_quantities_returns_rows_past_one_page(tmp_db: Path) -> None:
    start = "2024-06-01T00:00:00+00:00"
    rows = [
        {
            "uuid": f"hr-{index}",
            "kind": "heart_rate",
            "value": 60.0 + (index % 40),
            "unit": "count/min",
            "start_at": f"2024-06-01T00:00:{index % 60:02d}+00:00",
            "end_at": f"2024-06-01T00:01:{index % 60:02d}+00:00",
            "source_name": "Watch",
            "source_bundle": "com.apple.health",
            "metadata_json": None,
        }
        for index in range(5001)
    ]
    store.upsert_quantities(rows)
    found = store.query_quantities("heart_rate", start, "2024-06-02T00:00:00+00:00")
    assert len(found) == 5001


def test_steps_total_is_the_largest_source(tmp_db: Path) -> None:
    store.upsert_quantities(
        [
            {
                "uuid": "phone-1",
                "kind": "steps",
                "value": 100.0,
                "unit": "count",
                "start_at": "2024-06-01T01:00:00+00:00",
                "end_at": "2024-06-01T02:00:00+00:00",
                "source_name": "iPhone",
                "source_bundle": "com.apple.health",
                "metadata_json": None,
            },
            {
                "uuid": "phone-2",
                "kind": "steps",
                "value": 250.0,
                "unit": "count",
                "start_at": "2024-06-01T02:00:00+00:00",
                "end_at": "2024-06-01T03:00:00+00:00",
                "source_name": "iPhone",
                "source_bundle": "com.apple.health",
                "metadata_json": None,
            },
            {
                "uuid": "watch-1",
                "kind": "steps",
                "value": 300.0,
                "unit": "count",
                "start_at": "2024-06-01T01:00:00+00:00",
                "end_at": "2024-06-01T03:00:00+00:00",
                "source_name": "Watch",
                "source_bundle": "com.apple.health",
                "metadata_json": None,
            },
        ]
    )
    result = CliRunner().invoke(
        app,
        [
            "steps",
            "--start",
            "2024-06-01T00:00:00+00:00",
            "--end",
            "2024-06-02T00:00:00+00:00",
            "--json-output",
        ],
    )
    assert result.exit_code == 0
    body = json.loads(result.stdout)["body"]
    assert len(body["samples"]) == 3
    assert body["total_steps"] == 350.0
