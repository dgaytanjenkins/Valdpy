"""Tests for valdpy.utils"""

from datetime import date, datetime

import pytest

from valdpy.utils import estimate_sampling_frequency, format_date_to_iso8601


@pytest.mark.parametrize(
    "value, tz, expected",
    [
        ("01/01/2025", "UTC", "2025-01-01T00:00:00.000Z"),
        ("01/01/2025 09:30", "UTC", "2025-01-01T09:30:00.000Z"),
        ("01/01/2025", "America/Los_Angeles", "2025-01-01T08:00:00.000Z"),
        (date(2025, 7, 1), "America/Los_Angeles", "2025-07-01T07:00:00.000Z"),
        (datetime(2025, 1, 1, 12, 0), "UTC", "2025-01-01T12:00:00.000Z"),
    ],
)
def test_format_date_to_iso8601(value, tz, expected):
    assert format_date_to_iso8601(value, tz) == expected


def test_format_date_rejects_bad_input():
    with pytest.raises(ValueError):
        format_date_to_iso8601("2025-01-01")
    with pytest.raises(ValueError):
        format_date_to_iso8601("01/01/2025", "Not/AZone")
    with pytest.raises(TypeError):
        format_date_to_iso8601(20250101)


@pytest.mark.parametrize(
    "spacing, expected",
    # Rates: 50, 100, 200, ~333 and 400 Hz. Buckets are floor-based: [300, 400) -> 300
    [(200_000, 50), (100_000, 100), (50_000, 200), (30_000, 300), (25_000, 400)],
)
def test_estimate_sampling_frequency(spacing, expected):
    ticks = [i * spacing for i in range(10)]
    assert estimate_sampling_frequency(ticks) == expected
