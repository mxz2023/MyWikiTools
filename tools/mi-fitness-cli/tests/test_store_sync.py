import os
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from mi_fitness import parsers, store


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "health.db"
    data_dir = tmp_path / "share"
    data_dir.mkdir()
    monkeypatch.setattr(store, "DB_FILE", db)

    def _ensure() -> Path:
        return data_dir

    import mi_fitness.config as cfg

    monkeypatch.setattr(cfg, "ensure_data_dir", _ensure)
    store.init_db()
    return db


def test_upsert_steps(temp_db: Path) -> None:
    ins, upd = store.upsert_daily_activity(
        [{"day": "2026-03-01", "steps": 8000, "distance_m": 6000, "calories": 200, "raw": {}}]
    )
    assert ins == 1 and upd == 0
    ins2, upd2 = store.upsert_daily_activity(
        [{"day": "2026-03-01", "steps": 9000, "distance_m": 7000, "calories": 220, "raw": {}}]
    )
    assert ins2 == 0 and upd2 == 1
    rows = store.query_steps(date(2026, 3, 1), date(2026, 3, 1))
    assert rows[0]["steps"] == 9000


def test_weight_full(temp_db: Path) -> None:
    store.upsert_body(
        [
            {
                "id": "1710000000",
                "measured_at": "2026-03-01T08:00:00+00:00",
                "weight_kg": 70.5,
                "bmi": 22.1,
                "body_fat_pct": 18.2,
                "muscle_kg": None,
                "composition": {"visceral_fat": 5},
                "raw": {},
            }
        ]
    )
    rows = store.query_weight(date(2026, 3, 1), date(2026, 3, 1), full=True)
    assert rows[0]["body_fat_pct"] == 18.2
    assert rows[0]["composition"]["visceral_fat"] == 5


def test_queries_keep_a_china_morning_row_on_that_local_day(temp_db: Path) -> None:
    previous = os.environ.get("TZ")
    os.environ["TZ"] = "Asia/Shanghai"
    time.tzset()
    try:
        store.upsert_workouts(
            [
                {
                    "id": "night-run",
                    "sport": "run",
                    "start_at": "2026-03-01T18:00:00+00:00",
                    "end_at": "2026-03-01T18:20:00+00:00",
                    "duration_sec": 1200,
                    "raw": {},
                }
            ]
        )
        store.upsert_body(
            [
                {
                    "id": "morning-weight",
                    "measured_at": "2026-03-01T18:00:00+00:00",
                    "weight_kg": 70.2,
                    "raw": {},
                }
            ]
        )
        march_2 = date(2026, 3, 2)
        march_1 = date(2026, 3, 1)
        assert [row["id"] for row in store.query_workouts(march_2, march_2)] == ["night-run"]
        assert store.query_workouts(march_1, march_1) == []
        assert [row["id"] for row in store.query_weight(march_2, march_2)] == ["morning-weight"]
        assert store.query_weight(march_1, march_1) == []
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


@dataclass
class _Session:
    start_epoch_s: int
    end_epoch_s: int
    asleep_min: int
    deep_min: int = 0
    light_min: int = 0
    rem_min: int = 0
    awake_min: int = 0


@dataclass
class _Night:
    date: str
    sessions: list[_Session]
    asleep_min: int = 0
    deep_min: int = 0
    light_min: int = 0
    rem_min: int = 0
    awake_min: int = 0


def test_sleep_resync_does_not_count_the_same_night_twice(temp_db: Path) -> None:
    day = "2026-03-02"
    first = _Session(1_700_000_000, 1_700_003_000, 100)
    second = _Session(1_700_010_000, 1_700_013_000, 200)
    store.upsert_sleep(parsers.sleep_rows([_Night(day, [], asleep_min=480)]))
    store.upsert_sleep(parsers.sleep_rows([_Night(day, [first, second])]))
    store.upsert_sleep(parsers.sleep_rows([_Night(day, [second, first])]))
    rows = store.query_sleep(date(2026, 3, 2), date(2026, 3, 2))
    assert sum(row["total_min"] for row in rows) == 300
    assert {row["id"] for row in rows} == {f"{day}:{first.start_epoch_s}", f"{day}:{second.start_epoch_s}"}
