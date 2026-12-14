"""Tests for NordBordAPI and ForceFrameAPI (HTTP calls are mocked)"""

from datetime import date, datetime
from unittest import mock

import pytest

import valdpy.api.forceframe as forceframe_module
import valdpy.api.nordbord as nordbord_module
from valdpy import ForceFrameAPI, NordBordAPI

CLIENTS = [
    pytest.param(NordBordAPI, nordbord_module, "nordbord", id="nordbord"),
    pytest.param(ForceFrameAPI, forceframe_module, "forceframe", id="forceframe"),
]


def _test(i, modified):
    return {"testId": f"t{i}", "profileId": "p", "modifiedDateUtc": modified}


def _fake_get(fake_response, scenario, calls):
    def fake_get(url, headers, parameters):
        full = url + "".join(k + v for k, v in parameters.items())
        calls.append(full)
        if "trace" in full:
            forces = [{"ticks": i * 25000, "leftForce": i} for i in range(5)]
            return fake_response(200, {"testId": "t1", "forces": forces})
        if "/tests/v2" not in full:
            return fake_response(200, {"testId": "t1"})
        return scenario(parameters["&ModifiedFromUtc="])

    return fake_get


@pytest.mark.parametrize("cls, module, device", CLIENTS)
@pytest.mark.parametrize(
    "region, prefix", [("USA", "use"), ("Australia", "aue"), ("Europe", "euw")]
)
def test_region_urls(cls, module, device, region, prefix):
    assert cls("T", {}, region=region).url == (
        f"https://prd-{prefix}-api-external{device}.valdperformance.com"
    )


@pytest.mark.parametrize("cls, module, device", CLIENTS)
def test_paginates_and_dedupes(cls, module, device, fake_response):
    # The boundary test (t2) appears on both pages because ModifiedFromUtc is inclusive
    pages = {
        "2025-01-01T08%3A00%3A00.000Z": [
            _test(1, "2025-01-02T00:00:00.000Z"),
            _test(2, "2025-01-03T00:00:00.000Z"),
        ],
        "2025-01-03T00%3A00%3A00.000Z": [
            _test(2, "2025-01-03T00:00:00.000Z"),
            _test(3, "2025-01-04T00:00:00.000Z"),
        ],
    }

    def scenario(modified_from):
        if modified_from in pages:
            return fake_response(200, {"tests": pages[modified_from]})
        return fake_response(204)

    calls = []
    with mock.patch.object(module, "get_call", _fake_get(fake_response, scenario, calls)):
        df = cls("T", {}).get_tests_info("01/01/2025", profile_id="P")

    assert df["testId"].tolist() == ["t1", "t2", "t3"]
    assert len(calls) == 3
    assert calls[0].endswith(
        "/tests/v2?TenantId=T&ModifiedFromUtc=2025-01-01T08%3A00%3A00.000Z&ProfileId=P"
    )


@pytest.mark.parametrize("cls, module, device", CLIENTS)
def test_stops_when_modified_date_does_not_advance(cls, module, device, fake_response):
    def scenario(modified_from):
        return fake_response(200, {"tests": [_test(1, "2025-01-02T00:00:00.000Z")]})

    calls = []
    with mock.patch.object(module, "get_call", _fake_get(fake_response, scenario, calls)):
        df = cls("T", {}).get_tests_info("01/01/2025")

    assert df["testId"].tolist() == ["t1"]
    assert len(calls) == 2


@pytest.mark.parametrize("cls, module, device", CLIENTS)
@pytest.mark.parametrize("status, message", [(204, "No data found."), (400, "Get request failed.")])
def test_empty_and_failed_requests(cls, module, device, status, message, fake_response):
    scenario = lambda modified_from: fake_response(status)  # noqa: E731
    with mock.patch.object(module, "get_call", _fake_get(fake_response, scenario, [])):
        assert cls("T", {}).get_tests_info("01/01/2025") == message


@pytest.mark.parametrize("cls, module, device", CLIENTS)
@pytest.mark.parametrize(
    "value",
    [datetime(2025, 1, 1), date(2025, 1, 1), "01/01/2025 09:00", "2025-01-01T08:00:00.000Z"],
)
def test_accepted_date_formats(cls, module, device, value, fake_response):
    scenario = lambda modified_from: fake_response(204)  # noqa: E731
    with mock.patch.object(module, "get_call", _fake_get(fake_response, scenario, [])):
        assert cls("T", {}).get_tests_info(value) == "No data found."


@pytest.mark.parametrize("cls, module, device", CLIENTS)
def test_bad_date_returns_message(cls, module, device):
    assert "does not match format" in cls("T", {}).get_tests_info("2025-01-01")


@pytest.mark.parametrize("cls, module, device", CLIENTS)
def test_results_and_force_trace(cls, module, device, fake_response):
    calls = []
    scenario = lambda modified_from: fake_response(204)  # noqa: E731
    with mock.patch.object(module, "get_call", _fake_get(fake_response, scenario, calls)):
        api = cls("T", {})
        assert api.get_test_results("t1") == {"testId": "t1"}
        trace = api.get_force_trace("t1")

    assert calls[-1].endswith(f"/tests/t1/{device}trace?TenantId=T")
    assert trace["sampling_frequency_hz"].iloc[0] == 400
    assert trace["time_s"].tolist() == [0.0, 0.0025, 0.005, 0.0075, 0.01]
    assert api.raw["forces"] is trace


def test_legacy_get_tests_aliases(fake_response):
    scenario = lambda modified_from: fake_response(204)  # noqa: E731
    with mock.patch.object(nordbord_module, "get_call", _fake_get(fake_response, scenario, [])):
        assert NordBordAPI("T", {}).get_tests("01/01/2025", profileID="P") == "No data found."
    with mock.patch.object(forceframe_module, "get_call", _fake_get(fake_response, scenario, [])):
        assert (
            ForceFrameAPI("T", {}).get_tests(modifiedDate="01/01/2025", profileID="P")
            == "No data found."
        )
