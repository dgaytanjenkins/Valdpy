"""SmartSpeed API client for VALD Performance"""

import re
from datetime import datetime, date, time
from typing import Optional, Dict, List

import pandas as pd

from ..utils import get_call, format_date_to_iso8601
from ..configs import Settings


# Maximum span (in days) allowed between start and stop dates by the SmartSpeed API
MAX_DATE_RANGE_DAYS = 180

# Nested JSON columns returned by the tests endpoint that are flattened into the dataframe
NESTED_COLUMNS = ["runningSummaryFields", "additionalOptionsFields"]

DATE_PATTERN = r"^([0-2][0-9]|3[01])/(0[1-9]|1[0-2])/([0-9]{4})$"
DATETIME_PATTERN = (
    r"^([0-2][0-9]|3[01])/(0[1-9]|1[0-2])/([0-9]{4}) ([0-1][0-9]|2[0-3]):([0-5][0-9])$"
)


class SmartSpeedAPI:
    """
    Client for SmartSpeed (timing gate) test data from VALD Performance.

    Parameters
    ----------
    tenant_id : str
        VALD tenant ID
    header : dict
        Authorization header with Bearer token
    region : str, optional
        API region: 'USA', 'Australia', or 'Europe' (default: 'USA')
    """

    def __init__(self, tenant_id: str, header: Dict[str, str], region: str = "USA"):
        self.tenant_id = tenant_id
        self.header = header

        if region == "USA":
            self.url = "https://prd-use-api-extsmartspeed.valdperformance.com"
        elif region == "Australia":
            self.url = "https://prd-aue-api-extsmartspeed.valdperformance.com"
        elif region == "Europe":
            self.url = "https://prd-euw-api-extsmartspeed.valdperformance.com"
        else:
            raise ValueError(
                f"Region '{region}' not supported. Use 'USA', 'Australia', or 'Europe'."
            )

    @staticmethod
    def _parse_date(value: datetime | date | str, end_of_day: bool = False) -> Optional[datetime]:
        """
        Convert a user-supplied date into a naive datetime.

        Date-only inputs ('dd/mm/yyyy', ``date`` objects, or datetimes at exactly
        midnight) are expanded to the start of the day, or to the end of the day
        when ``end_of_day`` is True, so the stop date is inclusive.

        Returns None if the value does not match an accepted format.
        """
        if isinstance(value, datetime):
            dt = value
            date_only = dt.time() == time.min
        elif isinstance(value, date):
            dt = datetime.combine(value, time.min)
            date_only = True
        elif isinstance(value, str) and re.match(DATE_PATTERN, value):
            dt = datetime.strptime(value, "%d/%m/%Y")
            date_only = True
        elif isinstance(value, str) and re.match(DATETIME_PATTERN, value):
            dt = datetime.strptime(value, "%d/%m/%Y %H:%M")
            date_only = False
        else:
            return None

        if date_only and end_of_day:
            dt = datetime.combine(dt.date(), time(23, 59, 59), tzinfo=dt.tzinfo)
        return dt

    @staticmethod
    def _flatten_nested_columns(df: pd.DataFrame) -> pd.DataFrame:
        """Expand nested JSON columns (e.g. runningSummaryFields) into flat columns."""
        df = df.reset_index(drop=True)
        for col in NESTED_COLUMNS:
            if col in df.columns:
                nested = pd.json_normalize(
                    df[col].apply(lambda x: x if isinstance(x, dict) else {})
                )
                df = pd.concat([df.drop(columns=col), nested], axis=1)
        return df

    def get_tests_info(
        self,
        start_date: datetime | date | str,
        stop_date: datetime | date | str,
        profile_id: Optional[str] = None,
        modified_date: Optional[datetime | date | str] = None,
        timezone: str | None = Settings.DEFAULT_TIMEZONE,
    ) -> pd.DataFrame | str:
        """
        Get SmartSpeed test results recorded between two dates.

        Parameters
        ----------
        start_date : datetime, date, or str
            First test date (format: 'dd/mm/yyyy', 'dd/mm/yyyy hh:mm', or datetime object).
            Date-only values start at 00:00.
        stop_date : datetime, date, or str
            Last test date (same formats as ``start_date``). Date-only values are
            inclusive and run to 23:59:59. Must be fewer than 180 days after ``start_date``.
        profile_id : str, optional
            Filter by specific profile (athlete) ID
        modified_date : datetime, date, or str, optional
            Only return tests modified on or after this date
        timezone : str, optional
            IANA timezone the dates are given in (default: Settings.DEFAULT_TIMEZONE)

        Returns
        -------
        pd.DataFrame or str
            Tests dataframe (with running summary and additional option fields
            flattened into columns) or error message
        """
        # Parse dates
        start_dt = self._parse_date(start_date)
        if start_dt is None:
            return "Start date does not match format - dd/mm/yyyy or dd/mm/yyyy hh:mm, ie 01/01/1900 or 01/01/1900 09:00"
        stop_dt = self._parse_date(stop_date, end_of_day=True)
        if stop_dt is None:
            return "Stop date does not match format - dd/mm/yyyy or dd/mm/yyyy hh:mm, ie 01/01/1900 or 01/01/1900 09:00"

        if stop_dt < start_dt:
            raise ValueError("Stop date must be on or after start date.")
        if (stop_dt - start_dt).days >= MAX_DATE_RANGE_DAYS:
            raise ValueError(
                f"Start and stop dates must be fewer than {MAX_DATE_RANGE_DAYS} days apart."
            )

        # Build query string
        query: List[str] = []
        if profile_id:
            query.append(f"AthleteId={profile_id}")
        if modified_date is not None:
            modified_dt = self._parse_date(modified_date)
            if modified_dt is None:
                return "Modified date does not match format - dd/mm/yyyy or dd/mm/yyyy hh:mm, ie 01/01/1900 or 01/01/1900 09:00"
            query.append(
                "ModifiedFromUtc="
                + format_date_to_iso8601(modified_dt, timezone).replace(":", "%3A")
            )
        query.append(
            "TestFromUtc=" + format_date_to_iso8601(start_dt, timezone).replace(":", "%3A")
        )
        query.append("TestToUtc=" + format_date_to_iso8601(stop_dt, timezone).replace(":", "%3A"))
        base_query = "?" + "&".join(query)

        def fetch_page(page: int):
            parameters = {
                "/v1/team/": self.tenant_id,
                "/tests": f"{base_query}&Page={page}",
            }
            return get_call(self.url, self.header, parameters=parameters)

        # First page
        response = fetch_page(1)

        if response == "" or isinstance(response, int) or response.status_code not in (200, 204):
            if "tests_df" in dir(self):
                delattr(self, "tests_df")
            return "Get request failed."
        elif response.status_code == 204 or len(response.json()) == 0:
            if "tests_df" in dir(self):
                delattr(self, "tests_df")
            return "No data found."

        frames = [pd.DataFrame(response.json())]

        # Paginate through remaining results
        page = 2
        while True:
            response = fetch_page(page)
            if response == "" or isinstance(response, int):
                print("Secondary request failed.")
                break
            if response.status_code == 204:
                break
            if response.status_code != 200:
                print(f"Secondary request failed. Status: {response.status_code}")
                break
            data = response.json()
            if len(data) == 0:
                break
            frames.append(pd.DataFrame(data))
            page += 1

        self.tests_df = self._flatten_nested_columns(pd.concat(frames, ignore_index=True))
        return self.tests_df

    # Alias matching the method name used in the dev module (vald_smartspeed_api.py)
    get_tests_results = get_tests_info
