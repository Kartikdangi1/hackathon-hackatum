"""Persist the educator-authored registries used by VIP and Anamnesis."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from vip import prompts, roster

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "logs" / "anamnesis-authoring.sqlite3"


def built_in_case_ids() -> set[str]:
    return {path.stem.removeprefix("case_") for path in prompts.DATA.glob("case_*.json")}


def built_in_patient_ids() -> set[str]:
    patients = prompts._base_personas()["patients"]
    return {patient["id"] for patient in [*patients, *roster.entries()]}


@contextmanager
def _connection():
    path = Path(os.environ.get("ANAMNESIS_AUTHORING_DB", DEFAULT_PATH))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS authored (
                    kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (kind, id)
                )
            """)
            yield connection
    finally:
        connection.close()


def save(kind: str, item: dict) -> None:
    with _connection() as connection:
        connection.execute(
            "INSERT INTO authored VALUES (?, ?, ?) "
            "ON CONFLICT(kind, id) DO UPDATE SET data=excluded.data",
            (kind, item["id"], json.dumps(item)),
        )


def delete(kind: str, item_id: str) -> None:
    with _connection() as connection:
        connection.execute("DELETE FROM authored WHERE kind=? AND id=?", (kind, item_id))


def hydrate() -> bool:
    case_ids = built_in_case_ids()
    patient_ids = built_in_patient_ids()
    with _connection() as connection:
        rows = connection.execute(
            "SELECT kind, id, data FROM authored ORDER BY kind, id"
        ).fetchall()
    for kind, item_id, data in rows:
        if kind == "cases" and item_id not in case_ids:
            prompts.register_case(json.loads(data))
        elif kind == "patients" and item_id not in patient_ids:
            prompts.register_patient_persona(json.loads(data))
    return bool(rows)
