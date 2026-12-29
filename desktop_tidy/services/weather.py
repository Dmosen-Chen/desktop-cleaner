"""Weather and location lookup services used by the Home dashboard.

Network calls are executed by the application weather executor. Tests inject a
fetch_json callable so the suite never depends on external services.
"""

from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from desktop_tidy.services.logging_setup import log_event
from desktop_tidy.version import APP_VERSION, GITHUB_REPOSITORY


class WeatherLookupError(RuntimeError):
    """Raised when a location or weather lookup cannot produce usable data."""


@dataclass(frozen=True)
class WeatherLocation:
    name: str
    latitude: float
    longitude: float
    country: str = ""
    admin1: str = ""
    provider: str = "open-meteo"

    @property
    def display_name(self) -> str:
        parts: list[str] = []
        seen: set[str] = set()
        for value in (self.name, self.admin1, self.country):
            text = str(value).strip()
            key = text.casefold()
            if text and key not in seen:
                parts.append(text)
                seen.add(key)
        return ", ".join(parts)


@dataclass(frozen=True)
class WeatherReport:
    city: str
    summary: str
    provider: str = "open-meteo"
    temperature_c: float | None = None
    condition: str = ""
    country: str = ""
    admin1: str = ""
    latitude: float | None = None
    longitude: float | None = None
    location_provider: str = ""


FetchJson = Callable[[str, float], object]


def _default_fetch_json(url: str, timeout: float) -> object:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                f"DesktopCleaner/{APP_VERSION} "
                f"(https://github.com/{GITHUB_REPOSITORY})"
            ),
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read().decode("utf-8")
    data = json.loads(payload)
    if not isinstance(data, dict | list):
        raise WeatherLookupError("weather service returned an invalid payload")
    return data


_WEATHER_CODE_LABELS = {
    0: "晴",
    1: "晴间多云",
    2: "多云",
    3: "阴",
    45: "雾",
    48: "霜雾",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "大毛毛雨",
    61: "小雨",
    63: "雨",
    65: "大雨",
    71: "小雪",
    73: "雪",
    75: "大雪",
    80: "阵雨",
    81: "阵雨",
    82: "强阵雨",
    95: "雷暴",
}


class OpenMeteoWeatherService:
    """Open-Meteo weather client with an optional Nominatim search fallback."""

    def __init__(
        self,
        *,
        fetch_json: FetchJson | None = None,
        timeout: float = 6.0,
        nominatim_endpoint: str = "https://nominatim.openstreetmap.org/search",
        monotonic: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._fetch_json = fetch_json or _default_fetch_json
        self._timeout = timeout
        self._nominatim_endpoint = str(nominatim_endpoint).strip()
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._location_cache: dict[str, tuple[WeatherLocation, ...]] = {}
        self._nominatim_lock = threading.Lock()
        self._last_nominatim_request_at: float | None = None

    def search_locations(self, query: str, limit: int = 5) -> list[WeatherLocation]:
        query_value = " ".join(str(query).split())
        if not query_value:
            raise WeatherLookupError("city is required")
        count = max(1, min(10, int(limit)))
        cache_key = query_value.casefold()
        cached = self._location_cache.get(cache_key)
        if cached is not None:
            return list(cached[:count])

        fetch_count = 10
        open_results: list[WeatherLocation] = []
        nominatim_results: list[WeatherLocation] = []
        open_error: BaseException | None = None
        nominatim_error: BaseException | None = None
        try:
            open_results = self._search_open_meteo(query_value, fetch_count)
        except Exception as exc:
            open_error = exc

        use_nominatim = not open_results or any(ord(char) > 127 for char in query_value)
        if use_nominatim and self._nominatim_endpoint:
            try:
                nominatim_results = self._search_nominatim(query_value, fetch_count)
            except Exception as exc:
                nominatim_error = exc

        merged = self._deduplicate_locations([*open_results, *nominatim_results])
        log_event(
            "weather location search: open_meteo=%s nominatim=%s final=%s",
            len(open_results),
            len(nominatim_results),
            len(merged),
        )
        if not merged and (open_error is not None or nominatim_error is not None):
            cause = nominatim_error or open_error
            raise WeatherLookupError("location search is temporarily unavailable") from cause
        self._location_cache[cache_key] = tuple(merged)
        return merged[:count]

    def fetch_current(self, city: str) -> WeatherReport:
        locations = self.search_locations(city, limit=1)
        if not locations:
            raise WeatherLookupError("city not found")
        return self.fetch_current_at(locations[0])

    def fetch_current_at(self, location: WeatherLocation) -> WeatherReport:
        latitude = self._coordinate(location.latitude, "latitude", -90.0, 90.0)
        longitude = self._coordinate(location.longitude, "longitude", -180.0, 180.0)
        forecast_url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,weather_code",
                "timezone": "auto",
            }
        )
        payload = self._fetch_json(forecast_url, self._timeout)
        if not isinstance(payload, dict):
            raise WeatherLookupError("weather API returned an invalid payload")
        current = payload.get("current")
        if not isinstance(current, dict):
            raise WeatherLookupError("weather API returned no current conditions")

        temperature = self._number_or_none(current.get("temperature_2m"))
        weather_code = self._int_or_none(current.get("weather_code"))
        condition = (
            _WEATHER_CODE_LABELS.get(weather_code, f"Weather code {weather_code}")
            if weather_code is not None
            else "Weather"
        )
        summary = condition
        if temperature is not None:
            summary = f"{condition} · {temperature:g}°C"

        return WeatherReport(
            city=location.name,
            summary=summary,
            temperature_c=temperature,
            condition=condition,
            country=location.country,
            admin1=location.admin1,
            latitude=latitude,
            longitude=longitude,
            location_provider=location.provider,
        )

    def _search_open_meteo(self, query: str, limit: int) -> list[WeatherLocation]:
        geocode_url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(
            {
                "name": query,
                "count": limit,
                "language": "en",
                "format": "json",
            }
        )
        payload = self._fetch_json(geocode_url, self._timeout)
        if not isinstance(payload, dict):
            raise WeatherLookupError("Open-Meteo returned an invalid search payload")
        results = payload.get("results")
        if not isinstance(results, list):
            return []
        locations: list[WeatherLocation] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            location = self._open_meteo_location(item)
            if location is not None:
                locations.append(location)
        return locations

    def _search_nominatim(self, query: str, limit: int) -> list[WeatherLocation]:
        url = self._nominatim_endpoint + "?" + urllib.parse.urlencode(
            {
                "q": query,
                "format": "jsonv2",
                "addressdetails": 1,
                "limit": limit,
                "accept-language": "zh,en",
            }
        )
        with self._nominatim_lock:
            now = self._monotonic()
            if self._last_nominatim_request_at is not None:
                remaining = 1.0 - (now - self._last_nominatim_request_at)
                if remaining > 0:
                    self._sleep(remaining)
            self._last_nominatim_request_at = self._monotonic()
            payload = self._fetch_json(url, self._timeout)
        if not isinstance(payload, list):
            raise WeatherLookupError("Nominatim returned an invalid search payload")
        locations: list[WeatherLocation] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            location = self._nominatim_location(item)
            if location is not None:
                locations.append(location)
        return locations

    def _open_meteo_location(self, item: dict[str, Any]) -> WeatherLocation | None:
        latitude = self._number_or_none(item.get("latitude"))
        longitude = self._number_or_none(item.get("longitude"))
        name = str(item.get("name") or "").strip()
        if not name or latitude is None or longitude is None:
            return None
        return WeatherLocation(
            name=name,
            country=str(item.get("country") or "").strip(),
            admin1=str(item.get("admin1") or "").strip(),
            latitude=latitude,
            longitude=longitude,
            provider="open-meteo",
        )

    def _nominatim_location(self, item: dict[str, Any]) -> WeatherLocation | None:
        try:
            latitude = float(item.get("lat"))
            longitude = float(item.get("lon"))
        except (TypeError, ValueError):
            return None
        address = item.get("address")
        address = address if isinstance(address, dict) else {}
        name = next(
            (
                str(address.get(key) or "").strip()
                for key in ("city", "town", "village", "municipality", "county")
                if str(address.get(key) or "").strip()
            ),
            str(item.get("name") or "").strip(),
        )
        if not name:
            display_name = str(item.get("display_name") or "").strip()
            name = display_name.split(",", 1)[0].strip()
        if not name:
            return None
        return WeatherLocation(
            name=name,
            country=str(address.get("country") or "").strip(),
            admin1=str(address.get("state") or address.get("region") or "").strip(),
            latitude=latitude,
            longitude=longitude,
            provider="nominatim",
        )

    @staticmethod
    def _deduplicate_locations(
        locations: list[WeatherLocation],
    ) -> list[WeatherLocation]:
        unique: list[WeatherLocation] = []
        seen: set[tuple[float, float]] = set()
        for location in locations:
            key = (round(location.latitude, 4), round(location.longitude, 4))
            if key in seen:
                continue
            seen.add(key)
            unique.append(location)
        return unique

    @staticmethod
    def _coordinate(value: object, name: str, minimum: float, maximum: float) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise WeatherLookupError(f"{name} is invalid") from exc
        if not math.isfinite(number) or not minimum <= number <= maximum:
            raise WeatherLookupError(f"{name} is invalid")
        return number

    @staticmethod
    def _number_or_none(value: object) -> float | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int | float):
            number = float(value)
            return number if math.isfinite(number) else None
        return None

    @staticmethod
    def _int_or_none(value: object) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        return None
