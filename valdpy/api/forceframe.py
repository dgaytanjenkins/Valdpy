"""ForceFrame API client for VALD Performance"""

import re
from datetime import datetime, date as date_type
from typing import Optional, Dict, Any

import numpy as np
import pandas as pd

from ..utils import get_call, format_date_to_iso8601, estimate_sampling_frequency
from ..configs import Settings


DATE_PATTERN = r"^([0-2][0-9]|3[01])/(0[1-9]|1[0-2])/([0-9]{4})$"
DATETIME_PATTERN = (
    r"^([0-2][0-9]|3[01])/(0[1-9]|1[0-2])/([0-9]{4}) ([0-1][0-9]|2[0-3]):([0-5][0-9])$"
)
ISO_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"


class ForceFrameAPI:
    """
    Client for ForceFrame (isometric strength) test data from VALD Performance.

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
            self.url = "https://prd-use-api-externalforceframe.valdperformance.com"
        elif region == "Australia":
            self.url = "https://prd-aue-api-externalforceframe.valdperformance.com"
        elif region == "Europe":
            self.url = "https://prd-euw-api-externalforceframe.valdperformance.com"
        else:
            raise ValueError(
                f"Region '{region}' not supported. Use 'USA', 'Australia', or 'Europe'."
            )

    def get_tests_info(
        self,
        date: datetime | date_type | str,
        profile_id: Optional[str] = None,
        timezone: str | None = Settings.DEFAULT_TIMEZONE,
    ) -> pd.DataFrame | str:
        """
        Get all tests modified on or after a specific date.

        Parameters
        ----------
        date : datetime, date, or str
            Modified-from date (format: 'dd/mm/yyyy', 'dd/mm/yyyy hh:mm',
            ISO 8601 'yyyy-mm-ddThh:mm:ss.fffZ', or datetime/date object)
        profile_id : str, optional
            Filter by specific profile ID
        timezone : str, optional
            IANA timezone the date is given in (default: Settings.DEFAULT_TIMEZONE).
            Ignored for ISO 8601 strings, which are already UTC.

        Returns
        -------
        pd.DataFrame or str
            Tests dataframe or error message
        """
        # Parse date
        if isinstance(date, (datetime, date_type)):
            date_str = format_date_to_iso8601(date, timezone).replace(":", "%3A")
        elif isinstance(date, str) and (
            re.match(DATE_PATTERN, date) or re.match(DATETIME_PATTERN, date)
        ):
            date_str = format_date_to_iso8601(date, timezone).replace(":", "%3A")
        elif isinstance(date, str) and re.match(ISO_PATTERN, date):
            date_str = date.replace(":", "%3A")
        else:
            return "Date does not match format - dd/mm/yyyy or dd/mm/yyyy hh:mm, ie 01/01/1900 or 01/01/1900 09:00"

        # Build parameters
        parameters = {
            "/tests/v2": "",
            "?TenantId=": self.tenant_id,
            "&ModifiedFromUtc=": date_str,
        }
        if profile_id:
            parameters["&ProfileId="] = profile_id
        response = get_call(self.url, self.header, parameters=parameters)

        if response == "" or isinstance(response, int) or response.status_code not in (200, 204):
            if "tests_df" in dir(self):
                delattr(self, "tests_df")
            return "Get request failed."
        elif response.status_code == 204:
            if "tests_df" in dir(self):
                delattr(self, "tests_df")
            return "No data found."

        frames = [pd.DataFrame(response.json()["tests"])]

        # Paginate: request again from the last modifiedDateUtc until the API returns 204
        previous_modified = parameters["&ModifiedFromUtc="]
        while True:
            next_modified = frames[-1]["modifiedDateUtc"].tolist()[-1].replace(":", "%3A")
            # Stop if modifiedDateUtc did not advance, otherwise the same page is requested forever
            if next_modified == previous_modified:
                print("modifiedDateUtc did not advance between pages; ending pagination.")
                break
            parameters["&ModifiedFromUtc="] = next_modified
            previous_modified = next_modified

            response = get_call(self.url, self.header, parameters=parameters)
            if response == "" or isinstance(response, int):
                print("Secondary request failed.")
                break
            elif response.status_code == 204:
                break
            elif response.status_code != 200:
                print(f"Secondary request failed. Status: {response.status_code}")
                break

            temp_df = pd.DataFrame(response.json()["tests"])
            if temp_df.empty:
                break
            frames.append(temp_df)

        # ModifiedFromUtc is inclusive, so the boundary test can appear on two pages
        self.tests_df = (
            pd.concat(frames, ignore_index=True)
            .drop_duplicates(subset=["testId"], keep="last")
            .reset_index(drop=True)
        )
        return self.tests_df

    def get_tests(
        self,
        modifiedDate: datetime | date_type | str,
        profileID: Optional[str] = None,
        timezone: str | None = Settings.DEFAULT_TIMEZONE,
    ) -> pd.DataFrame | str:
        """
        Alias for `get_tests_info`, kept so code written against the original
        `vald_forceFrame_api.py` module keeps working.
        """
        return self.get_tests_info(modifiedDate, profile_id=profileID, timezone=timezone)

    def get_test_results(self, test_id: str) -> Dict[str, Any] | None:
        """
        Get results for a specific test.

        Parameters
        ----------
        test_id : str
            Test ID

        Returns
        -------
        dict or None
            Test result JSON (also stored on `self.test`), or None if the request failed
        """
        parameters = {
            "/tests/": test_id,
            "?TenantId=": self.tenant_id,
        }
        response = get_call(self.url, self.header, parameters=parameters)

        if response == "" or isinstance(response, int) or response.status_code != 200:
            return None

        self.test = response.json()
        return self.test

    def get_force_trace(self, test_id: str) -> pd.DataFrame | None:
        """
        Get the raw force trace for a specific test.

        Parameters
        ----------
        test_id : str
            Test ID

        Returns
        -------
        pd.DataFrame or None
            Force trace with added `sample_number`, `time_s` and
            `sampling_frequency_hz` columns (also stored on `self.raw['forces']`),
            or None if the request failed
        """
        parameters = {
            "/tests/": test_id,
            "/forceframetrace": "",
            "?TenantId=": self.tenant_id,
        }
        response = get_call(self.url, self.header, parameters=parameters)

        if response == "" or isinstance(response, int) or response.status_code != 200:
            return None

        self.raw = response.json()
        forces = pd.DataFrame(self.raw["forces"])

        if len(forces) > 1:
            sampling_freq = estimate_sampling_frequency(forces["ticks"])
            forces["sample_number"] = np.arange(len(forces))
            forces["time_s"] = forces["sample_number"] / sampling_freq
            forces["sampling_frequency_hz"] = sampling_freq

        self.raw["forces"] = forces
        return forces
