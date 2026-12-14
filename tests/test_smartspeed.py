"""Tests for SmartSpeedAPI (HTTP calls are mocked)"""

from unittest import mock

import pytest

import valdpy.api.smartspeed as smartspeed_module
from valdpy import SmartSpeedAPI


def test_invalid_region_raises():
    with pytest.raises(ValueError):
        SmartSpeedAPI("T", {}, region="Mars")


@pytest.mark.parametrize(
    "region, host",
    [
        ("USA", "prd-use-api-extsmartspeed"),
        ("Australia", "prd-aue-api-extsmartspeed"),
        ("Europe", "prd-euw-api-extsmartspeed"),
    ],
)
def test_region_urls(region, host):
    assert host in SmartSpeedAPI("T", {}, region=region).url


def test_paginates_and_flattens(fake_response):
    pages = {
        1: [
            {
                "testId": "a",
                "runningSummaryFields": {"bestSplitSeconds": 1.2},
                "additionalOptionsFields": {"x": 1},
            }
        ],
        2: [
            {
                "testId": "b",
                "runningSummaryFields": {"bestSplitSeconds": 1.3},
                "additionalOptionsFields": None,
            }
        ],
    }
    calls = []

    def fake_get(url, headers, parameters):
        full = url + "".join(k + v for k, v in parameters.items())
        calls.append(full)
        page = int(full.split("Page=")[1])
        return fake_response(200, pages.get(page, []))

    with mock.patch.object(smartspeed_module, "get_call", fake_get):
        api = SmartSpeedAPI("T", {})
        df = api.get_tests_info("14/01/2025", "16/01/2025", profile_id="P")

    assert df["testId"].tolist() == ["a", "b"]
    assert df["bestSplitSeconds"].tolist() == [1.2, 1.3]
    assert "runningSummaryFields" not in df.columns
    assert len(calls) == 3  # pages 1, 2 and the empty page 3
    assert "/v1/team/T/tests?AthleteId=P&TestFromUtc=" in calls[0]
    # Date-only stop date includes the whole day (23:59:59 Pacific -> 07:59:59Z next day)
    assert "TestToUtc=2025-01-17T07%3A59%3A59.000Z" in calls[0]


def test_query_string_without_profile(fake_response):
    calls = []

    def fake_get(url, headers, parameters):
        calls.append(url + "".join(k + v for k, v in parameters.items()))
        return fake_response(204)

    with mock.patch.object(smartspeed_module, "get_call", fake_get):
        result = SmartSpeedAPI("T", {}).get_tests_info("14/01/2025", "16/01/2025")

    assert result == "No data found."
    assert "/tests?TestFromUtc=" in calls[0]


def test_failed_request_returns_message(fake_response):
    with mock.patch.object(smartspeed_module, "get_call", lambda *a, **k: fake_response(400)):
        assert (
            SmartSpeedAPI("T", {}).get_tests_info("14/01/2025", "16/01/2025")
            == "Get request failed."
        )


def test_bad_date_returns_message():
    assert "Start date" in SmartSpeedAPI("T", {}).get_tests_info("2025-01-14", "16/01/2025")


def test_date_range_limits():
    api = SmartSpeedAPI("T", {})
    with pytest.raises(ValueError):
        api.get_tests_info("01/01/2025", "01/08/2025")
    with pytest.raises(ValueError):
        api.get_tests_info("16/01/2025", "14/01/2025")


def test_get_tests_results_alias():
    assert SmartSpeedAPI.get_tests_results is SmartSpeedAPI.get_tests_info
