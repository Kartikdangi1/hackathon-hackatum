"""Validate and cache the three small V0 configuration catalogs."""

from functools import lru_cache
from pathlib import Path
from typing import Generic, TypeVar

from .schemas import DoctorPersona, MedicalCase, PatientPersona, Versioned

T = TypeVar("T", DoctorPersona, MedicalCase, PatientPersona)
DATA = Path(__file__).with_name("data")


class Catalog(Versioned, Generic[T]):
    items: tuple[T, ...]

    def get(self, item_id: str) -> T:
        for item in self.items:
            if item.id == item_id:
                return item
        raise KeyError(item_id)


@lru_cache(maxsize=3)
def _load(filename: str, model: type[T]) -> Catalog[T]:
    catalog = Catalog[model].model_validate_json((DATA / filename).read_text(encoding="utf-8"))
    if not catalog.items or len({item.id for item in catalog.items}) != len(catalog.items):
        raise ValueError(f"{filename} must have unique IDs and at least one item")
    return catalog


def patients() -> Catalog[PatientPersona]:
    return _load("patients.json", PatientPersona)


def doctors() -> Catalog[DoctorPersona]:
    return _load("doctors.json", DoctorPersona)


def cases() -> Catalog[MedicalCase]:
    return _load("cases.json", MedicalCase)
