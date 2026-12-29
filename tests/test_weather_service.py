from __future__ import annotations

import unittest

from desktop_tidy.services.weather import (
    OpenMeteoWeatherService,
    WeatherLocation,
    WeatherLookupError,
)


class WeatherServiceTests(unittest.TestCase):
    def test_open_meteo_fetches_geocoding_and_current_weather(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, timeout: float) -> object:
            calls.append(url)
            if "geocoding-api.open-meteo.com" in url:
                return {
                    "results": [
                        {
                            "name": "London",
                            "country": "United Kingdom",
                            "admin1": "England",
                            "latitude": 51.5,
                            "longitude": -0.12,
                        }
                    ]
                }
            if "api.open-meteo.com" in url:
                return {
                    "current": {
                        "temperature_2m": 18.4,
                        "weather_code": 3,
                    }
                }
            raise AssertionError(f"unexpected URL {url}")

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        report = service.fetch_current("London")

        self.assertEqual(report.city, "London")
        self.assertEqual(report.country, "United Kingdom")
        self.assertEqual(report.admin1, "England")
        self.assertEqual(report.temperature_c, 18.4)
        self.assertEqual(report.summary, "阴 · 18.4°C")
        self.assertEqual(report.provider, "open-meteo")
        self.assertEqual(len(calls), 2)
        self.assertIn("London", calls[0])
        self.assertIn("latitude=51.5", calls[1])
        self.assertIn("longitude=-0.12", calls[1])

    def test_search_locations_returns_same_name_candidates_with_regions(self) -> None:
        def fake_fetch(url: str, _timeout: float) -> object:
            self.assertIn("geocoding-api.open-meteo.com", url)
            return {
                "results": [
                    {
                        "name": "London",
                        "country": "United Kingdom",
                        "admin1": "England",
                        "latitude": 51.5,
                        "longitude": -0.12,
                    },
                    {
                        "name": "London",
                        "country": "Canada",
                        "admin1": "Ontario",
                        "latitude": 42.98,
                        "longitude": -81.25,
                    },
                ]
            }

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        locations = service.search_locations("London", limit=5)

        self.assertEqual(len(locations), 2)
        self.assertEqual(locations[0].display_name, "London, England, United Kingdom")
        self.assertEqual(locations[1].display_name, "London, Ontario, Canada")

    def test_search_locations_falls_back_to_nominatim_for_chinese_query(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, _timeout: float) -> object:
            calls.append(url)
            if "geocoding-api.open-meteo.com" in url:
                return {"results": []}
            if "nominatim.openstreetmap.org" in url:
                return [
                    {
                        "name": "伦敦",
                        "lat": "51.5074",
                        "lon": "-0.1278",
                        "address": {
                            "city": "伦敦",
                            "state": "英格兰",
                            "country": "英国",
                        },
                    }
                ]
            raise AssertionError(f"unexpected URL {url}")

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        locations = service.search_locations("伦敦", limit=5)

        self.assertEqual(
            locations,
            [
                WeatherLocation(
                    name="伦敦",
                    country="英国",
                    admin1="英格兰",
                    latitude=51.5074,
                    longitude=-0.1278,
                    provider="nominatim",
                )
            ],
        )
        self.assertEqual(len(calls), 2)

    def test_search_locations_caches_results_by_normalized_query(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, _timeout: float) -> object:
            calls.append(url)
            return {
                "results": [
                    {
                        "name": "Bristol",
                        "country": "United Kingdom",
                        "admin1": "England",
                        "latitude": 51.45,
                        "longitude": -2.59,
                    }
                ]
            }

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        first = service.search_locations(" Bristol ")
        second = service.search_locations("bristol")

        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)

    def test_failed_location_search_is_not_cached_and_can_retry(self) -> None:
        attempts = 0

        def fake_fetch(url: str, _timeout: float) -> object:
            nonlocal attempts
            if "geocoding-api.open-meteo.com" in url:
                attempts += 1
                if attempts == 1:
                    raise OSError("temporary network failure")
                return {
                    "results": [
                        {
                            "name": "London",
                            "country": "United Kingdom",
                            "latitude": 51.5,
                            "longitude": -0.12,
                        }
                    ]
                }
            raise OSError("fallback unavailable")

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        with self.assertRaises(WeatherLookupError):
            service.search_locations("London")
        locations = service.search_locations("London")

        self.assertEqual(attempts, 2)
        self.assertEqual(locations[0].name, "London")

    def test_nominatim_requests_are_rate_limited(self) -> None:
        sleeps: list[float] = []

        def fake_fetch(url: str, _timeout: float) -> object:
            if "geocoding-api.open-meteo.com" in url:
                return {"results": []}
            return []

        service = OpenMeteoWeatherService(
            fetch_json=fake_fetch,
            monotonic=lambda: 10.0,
            sleep=sleeps.append,
        )

        service.search_locations("missing-one")
        service.search_locations("missing-two")

        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 1.0)

    def test_fetch_current_at_uses_selected_coordinates_without_geocoding(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, _timeout: float) -> object:
            calls.append(url)
            self.assertIn("api.open-meteo.com", url)
            self.assertNotIn("geocoding-api.open-meteo.com", url)
            return {
                "current": {
                    "temperature_2m": 12,
                    "weather_code": 2,
                }
            }

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)
        location = WeatherLocation(
            name="Bristol",
            country="United Kingdom",
            admin1="England",
            latitude=51.45,
            longitude=-2.59,
            provider="nominatim",
        )

        report = service.fetch_current_at(location)

        self.assertEqual(report.city, "Bristol")
        self.assertEqual(report.location_provider, "nominatim")
        self.assertEqual(report.summary, "多云 · 12°C")
        self.assertEqual(len(calls), 1)

    def test_location_search_logs_counts_without_query_or_coordinates(self) -> None:
        def fake_fetch(_url: str, _timeout: float) -> object:
            return {
                "results": [
                    {
                        "name": "Private Place",
                        "country": "Test",
                        "latitude": 12.3456,
                        "longitude": 65.4321,
                    }
                ]
            }

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        with self.assertLogs("desktop_cleaner", level="INFO") as captured:
            service.search_locations("Private Place")

        output = "\n".join(captured.output)
        self.assertIn("open_meteo=1", output)
        self.assertNotIn("Private Place", output)
        self.assertNotIn("12.3456", output)
        self.assertNotIn("65.4321", output)

    def test_open_meteo_reports_missing_city(self) -> None:
        def fake_fetch(_url: str, _timeout: float) -> object:
            return {"results": []}

        service = OpenMeteoWeatherService(fetch_json=fake_fetch)

        with self.assertRaises(WeatherLookupError):
            service.fetch_current("Missing City")


if __name__ == "__main__":
    unittest.main()
