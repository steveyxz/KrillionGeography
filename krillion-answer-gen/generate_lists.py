"""Generate country and city answer lists from the GeoNames data files.

This module builds on :mod:`load_geography_data`, whose iterators keep the
source files streaming.  The generator functions below return lists of common
names because those names are the answer labels used by the Krillion website:

* country answers use ``CountryInfo.country``;
* city answers use ``City.name``.

The predicates are ordinary callables, so custom rules can be passed to
``generate_country_list`` or ``generate_city_list``.  The functions that need
city data to answer a country question consume city records one at a time and
retain only the matching country codes.

This module deliberately does not assign rarity categories or points.  That
can be applied later when a generated list is turned into a website question.

Example::

    from load_geography_data import iter_cities, iter_country_info
    from generate_lists import country_population_between, generate_country_list

    countries = iter_country_info("countryInfo.txt")
    answers = generate_country_list(
        countries,
        country_population_between(1_000_000, 10_000_000),
    )
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from load_geography_data import City, CountryInfo, LanguageInfo


CountryPredicate = Callable[[CountryInfo], bool]
CityPredicate = Callable[[City], bool]
NamePredicate = Callable[[str], bool]
PathLike = str | Path


def generate_country_list(
    countries: Iterable[CountryInfo], predicate: CountryPredicate
) -> list[str]:
    """Return common country names for countries accepted by ``predicate``."""

    return [country.country for country in countries if predicate(country)]


def generate_city_list(cities: Iterable[City], predicate: CityPredicate) -> list[str]:
    """Return city names for cities accepted by ``predicate``."""

    return [city.name for city in cities if predicate(city)]


def country_matches(predicate: CountryPredicate) -> CountryPredicate:
    """Adapt an arbitrary boolean country rule for list generation."""

    return predicate


def city_name_matches(predicate: NamePredicate) -> CityPredicate:
    """Match a city name using a caller-provided string predicate."""

    return lambda city: predicate(city.name)


def city_state_matches(predicate: NamePredicate) -> CityPredicate:
    """Match a city's state using a caller-provided string predicate."""

    return lambda city: predicate(city.state)


def city_country_matches(predicate: NamePredicate) -> CityPredicate:
    """Match a city's country name using a caller-provided string predicate."""

    return lambda city: predicate(city.country_name)


def city_timezone_matches(predicate: NamePredicate) -> CityPredicate:
    """Match a city timezone using a caller-provided string predicate."""

    return lambda city: predicate(city.timezone)


def city_population_between(minimum: int, maximum: int) -> CityPredicate:
    """Match cities whose population is inclusive of both bounds."""

    return lambda city: city.population is not None and minimum <= city.population <= maximum


def city_elevation_between(minimum: int, maximum: int) -> CityPredicate:
    """Match cities whose elevation is inclusive of both bounds."""

    return lambda city: city.elevation is not None and minimum <= city.elevation <= maximum


def country_phone_code_has_three_digits() -> CountryPredicate:
    """Match countries whose phone code contains exactly three digits.

    ``countryInfo.txt`` stores the country calling code in ``phone``.  The
    source does not contain city area codes.
    """

    return lambda country: len(re.sub(r"\D", "", country.phone)) == 3


def cities_within_km(center: City, kilometres: float) -> CityPredicate:
    """Match cities within ``kilometres`` of ``center`` using Haversine distance."""

    if center.lat is None or center.lng is None:
        raise ValueError("center must have latitude and longitude")
    if kilometres < 0:
        raise ValueError("kilometres must not be negative")

    radius = math.radians(kilometres / 6371.0088)
    center_lat = math.radians(center.lat)
    center_lng = math.radians(center.lng)

    def predicate(city: City) -> bool:
        if city.lat is None or city.lng is None:
            return False
        latitude_delta = math.radians(city.lat) - center_lat
        longitude_delta = math.radians(city.lng) - center_lng
        haversine = (
            math.sin(latitude_delta / 2) ** 2
            + math.cos(center_lat)
            * math.cos(math.radians(city.lat))
            * math.sin(longitude_delta / 2) ** 2
        )
        return 2 * math.asin(math.sqrt(haversine)) <= radius

    return predicate


def country_neighbours_between(minimum: int, maximum: int) -> CountryPredicate:
    """Match countries with an inclusive number of neighbouring countries."""

    def predicate(country: CountryInfo) -> bool:
        neighbours = {code.strip() for code in country.neighbours.split(",") if code.strip()}
        return minimum <= len(neighbours) <= maximum

    return predicate


def country_currency_matches(predicate: NamePredicate) -> CountryPredicate:
    """Match countries whose currency name satisfies ``predicate``."""

    return lambda country: predicate(country.currency_name)


def country_capital_name_matches(predicate: NamePredicate) -> CountryPredicate:
    """Match countries whose capital name satisfies ``predicate``."""

    return lambda country: predicate(country.capital)


def country_size_between(minimum: float, maximum: float) -> CountryPredicate:
    """Match countries whose area in square kilometres is in the given range."""

    return lambda country: (
        country.area_sq_km is not None and minimum <= country.area_sq_km <= maximum
    )


def country_language_matches(
    predicate: NamePredicate, languages: Mapping[str, LanguageInfo]
) -> CountryPredicate:
    """Match countries when a resolved language name satisfies ``predicate``."""

    def matches(country: CountryInfo) -> bool:
        codes = (language.strip() for language in country.languages.split(","))
        return any(
            language is not None and predicate(language.name)
            for language in (languages.get(code) for code in codes)
        )

    return matches


def country_population_between(minimum: int, maximum: int) -> CountryPredicate:
    """Match countries whose population is inclusive of both bounds."""

    return lambda country: (
        country.population is not None and minimum <= country.population <= maximum
    )


def country_iso_matches(predicate: NamePredicate) -> CountryPredicate:
    """Match countries when their two-letter ISO code satisfies ``predicate``."""

    return lambda country: predicate(country.iso)


def _country_codes_for_cities(
    cities: Iterable[City], city_predicate: CityPredicate
) -> set[str]:
    return {city.country for city in cities if city_predicate(city)}


def generate_countries_with_capital(
    countries: Iterable[CountryInfo],
    cities: Iterable[City],
    predicate: CityPredicate,
) -> list[str]:
    """Return countries whose capital ``City`` record satisfies ``predicate``.

    The city data identifies a capital when its ``name`` equals its ``capital``
    field.  Only those capital records are retained for the join.
    """

    capital_by_country: Mapping[str, City] = {
        city.country: city for city in cities if city.name == city.capital
    }
    return generate_country_list(
        countries,
        lambda country: (
            country.iso in capital_by_country
            and predicate(capital_by_country[country.iso])
        ),
    )


def generate_countries_in_timezone(
    countries: Iterable[CountryInfo],
    cities: Iterable[City],
    predicate: NamePredicate,
) -> list[str]:
    """Return countries having at least one city in a matching timezone."""

    country_codes = _country_codes_for_cities(cities, city_timezone_matches(predicate))
    return generate_country_list(countries, lambda country: country.iso in country_codes)


def generate_countries_with_city_elevation_between(
    countries: Iterable[CountryInfo],
    cities: Iterable[City],
    minimum: int,
    maximum: int,
) -> list[str]:
    """Return countries having at least one city in the elevation range."""

    country_codes = _country_codes_for_cities(cities, city_elevation_between(minimum, maximum))
    return generate_country_list(countries, lambda country: country.iso in country_codes)


def write_json_list(answers: Iterable[str], path: PathLike) -> None:
    """Write answer labels as a JSON array without retaining them first."""

    with Path(path).open("w", encoding="utf-8") as destination:
        json.dump(list(answers), destination, ensure_ascii=False, indent=2)


def _demo() -> None:
    """Generate a small example list when this file is run directly."""

    from load_geography_data import iter_country_info

    countries = iter_country_info("countryInfo.txt")
    answers = generate_country_list(countries, country_population_between(1_000_000, 10_000_000))
    print(json.dumps(answers, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _demo()