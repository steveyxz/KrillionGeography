"""Stream country and city data into documented Python data structures.

The source files are intentionally read lazily.  ``iter_country_info`` and
``iter_cities`` open their files and yield one record at a time, so callers do
not need to load either complete file into memory.

Data structures
---------------
``CountryInfo`` contains one row from ``countryInfo.txt``.  The source's
``#ISO`` column is exposed as ``iso`` and numeric fields are converted to
numbers when present.

``City`` contains one row from ``cities_all.csv``.  ``geonameid`` and
``population`` are integers, ``lat`` and ``lng`` are floats, and blank numeric
values are represented by ``None``.  ``altnames`` is parsed into a mapping from
language code to a list of alternative names when present.

Example::

    from load_geography_data import iter_cities, iter_country_info

    for country in iter_country_info("countryInfo.txt"):
        print(country.iso, country.country)

    for city in iter_cities("cities_all.csv"):
        if city.country == "AD":
            print(city.name, city.lat, city.lng)
            break
"""

from __future__ import annotations

import ast
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


PathLike = str | Path


@dataclass(frozen=True, slots=True)
class CountryInfo:
    """One country record from the GeoNames country information TSV."""

    iso: str
    iso3: str
    iso_numeric: str
    fips: str
    country: str
    capital: str
    area_sq_km: int | float | None
    population: int | None
    continent: str
    tld: str
    currency_code: str
    currency_name: str
    phone: str
    postal_code_format: str
    postal_code_regex: str
    languages: str
    geonameid: int | None
    neighbours: str
    equivalent_fips_code: str


@dataclass(frozen=True, slots=True)
class LanguageInfo:
    """One language record from ``language_from_code.json``."""

    code: str
    name: str
    native: str
    right_to_left: bool


@dataclass(frozen=True, slots=True)
class City:
    """One city/place record from ``cities_all.csv``."""

    continent: str
    country: str
    country_name: str
    state: str
    county: str
    geonameid: int | None
    name: str
    altnames: dict[str, list[str]]
    lat: float | None
    lng: float | None
    timezone: str
    population: int | None
    elevation: int | None
    capital: str
    currency_code: str
    currency_name: str
    phone: str
    languages: str
    neighbours: str


def load_language_from_code(path: PathLike) -> dict[str, LanguageInfo]:
    """Load the language metadata keyed by its two-letter language code."""

    with Path(path).open("r", encoding="utf-8") as source:
        records = json.load(source)

    if not isinstance(records, list):
        raise ValueError("language_from_code.json must contain a list")

    languages: dict[str, LanguageInfo] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each language record must be an object")
        code = record.get("code")
        name = record.get("name")
        native = record.get("native", "")
        if not all(isinstance(value, str) for value in (code, name, native)):
            raise ValueError("language records require string code, name, and native fields")
        if code in languages:
            raise ValueError(f"duplicate language code: {code}")
        languages[code] = LanguageInfo(
            code=code,
            name=name,
            native=native,
            right_to_left=bool(record.get("rtl", 0)),
        )
    return languages


def _int_or_none(value: str) -> int | None:
    value = value.strip()
    return int(value) if value else None


def _float_or_none(value: str) -> float | None:
    value = value.strip()
    return float(value) if value else None


def _number_or_none(value: str) -> int | float | None:
    value = value.strip()
    if not value:
        return None
    return int(value) if "." not in value else float(value)


def _parse_altnames(value: str) -> dict[str, list[str]]:
    if not value.strip():
        return {}

    parsed = ast.literal_eval(value)
    if not isinstance(parsed, dict):
        raise ValueError("altnames must contain a dictionary")
    return {str(language): [str(name) for name in names] for language, names in parsed.items()}


def _require_headers(actual: list[str | None], expected: list[str]) -> None:
    if actual != expected:
        raise ValueError(f"Unexpected headers. Expected {expected!r}, got {actual!r}")


def iter_country_info(path: PathLike) -> Iterator[CountryInfo]:
    """Yield country records from a tab-separated ``countryInfo.txt`` file.

    GeoNames puts explanatory comment lines before the table header; those
    lines are skipped without buffering the file.
    """

    expected_headers = [
        "#ISO",
        "ISO3",
        "ISO-Numeric",
        "fips",
        "Country",
        "Capital",
        "Area(in sq km)",
        "Population",
        "Continent",
        "tld",
        "CurrencyCode",
        "CurrencyName",
        "Phone",
        "Postal Code Format",
        "Postal Code Regex",
        "Languages",
        "geonameid",
        "neighbours",
        "EquivalentFipsCode",
    ]

    with Path(path).open("r", encoding="utf-8", newline="") as source:
        table_lines = (line for line in source if line.startswith("#ISO") or not line.startswith("#"))
        rows = csv.DictReader(table_lines, delimiter="\t")
        _require_headers(rows.fieldnames, expected_headers)
        for row in rows:
            yield CountryInfo(
                iso=row["#ISO"] or "",
                iso3=row["ISO3"] or "",
                iso_numeric=row["ISO-Numeric"] or "",
                fips=row["fips"] or "",
                country=row["Country"] or "",
                capital=row["Capital"] or "",
                area_sq_km=_number_or_none(row["Area(in sq km)"] or ""),
                population=_int_or_none(row["Population"] or ""),
                continent=row["Continent"] or "",
                tld=row["tld"] or "",
                currency_code=row["CurrencyCode"] or "",
                currency_name=row["CurrencyName"] or "",
                phone=row["Phone"] or "",
                postal_code_format=row["Postal Code Format"] or "",
                postal_code_regex=row["Postal Code Regex"] or "",
                languages=row["Languages"] or "",
                geonameid=_int_or_none(row["geonameid"] or ""),
                neighbours=row["neighbours"] or "",
                equivalent_fips_code=row["EquivalentFipsCode"] or "",
            )


def iter_cities(path: PathLike) -> Iterator[City]:
    """Yield city records from a comma-separated ``cities_all.csv`` file."""

    expected_headers = [
        "continent",
        "country",
        "country_name",
        "state",
        "county",
        "geonameid",
        "name",
        "altnames",
        "lat",
        "lng",
        "timezone",
        "population",
        "elevation",
        "capital",
        "currency_code",
        "currency_name",
        "phone",
        "languages",
        "neighbours",
    ]

    with Path(path).open("r", encoding="utf-8", newline="") as source:
        rows = csv.DictReader(source)
        _require_headers(rows.fieldnames, expected_headers)
        for row in rows:
            yield City(
                continent=row["continent"] or "",
                country=row["country"] or "",
                country_name=row["country_name"] or "",
                state=row["state"] or "",
                county=row["county"] or "",
                geonameid=_int_or_none(row["geonameid"] or ""),
                name=row["name"] or "",
                altnames=_parse_altnames(row["altnames"] or ""),
                lat=_float_or_none(row["lat"] or ""),
                lng=_float_or_none(row["lng"] or ""),
                timezone=row["timezone"] or "",
                population=_int_or_none(row["population"] or ""),
                elevation=_int_or_none(row["elevation"] or ""),
                capital=row["capital"] or "",
                currency_code=row["currency_code"] or "",
                currency_name=row["currency_name"] or "",
                phone=row["phone"] or "",
                languages=row["languages"] or "",
                neighbours=row["neighbours"] or "",
            )