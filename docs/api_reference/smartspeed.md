# SmartSpeed API

`SmartSpeedAPI` retrieves test data from VALD SmartSpeed, the timing gate system used for sprint, agility and acceleration testing.

```python
from valdpy import ValdAuth, SmartSpeedAPI

auth = ValdAuth(client_id, client_secret, tenant_id=tenant_id, region='USA')
auth.get_token()

ss = SmartSpeedAPI(tenant_id=auth.tenant_id, header=auth.headers, region='USA')
tests_df = ss.get_tests_info('14/01/2025', '16/01/2025')
```

## Constructor

```python
SmartSpeedAPI(tenant_id: str, header: dict, region: str = 'USA')
```

| Parameter | Type | Description |
|---|---|---|
| `tenant_id` | `str` | VALD tenant ID (`auth.tenant_id`) |
| `header` | `dict` | Authorization header with Bearer token (`auth.headers`) |
| `region` | `str` | `'USA'`, `'Australia'` or `'Europe'`. Default `'USA'` |

Raises `ValueError` if `region` is not one of the three supported values.

| Region | Base URL |
|---|---|
| USA | `https://prd-use-api-extsmartspeed.valdperformance.com` |
| Australia | `https://prd-aue-api-extsmartspeed.valdperformance.com` |
| Europe | `https://prd-euw-api-extsmartspeed.valdperformance.com` |

## Methods

### `get_tests_info`

```python
get_tests_info(
    start_date,
    stop_date,
    profile_id=None,
    modified_date=None,
    timezone=Settings.DEFAULT_TIMEZONE,
) -> pd.DataFrame | str
```

Returns every SmartSpeed test recorded between `start_date` and `stop_date`. The method requests every page of results and combines them into one dataframe.

| Parameter | Type | Description |
|---|---|---|
| `start_date` | `datetime`, `date` or `str` | First test date. A date with no time starts at 00:00. |
| `stop_date` | `datetime`, `date` or `str` | Last test date. A date with no time runs to 23:59:59, so that day is included. |
| `profile_id` | `str`, optional | Only return tests for this athlete (sent as `AthleteId`). |
| `modified_date` | `datetime`, `date` or `str`, optional | Only return tests modified on or after this date (sent as `ModifiedFromUtc`). |
| `timezone` | `str`, optional | IANA timezone the dates are given in, such as `'America/New_York'`. Default `Settings.DEFAULT_TIMEZONE` (`'America/Los_Angeles'`). Dates are converted to UTC before the request. |

**Accepted date formats**

- `'dd/mm/yyyy'`, for example `'14/01/2025'`
- `'dd/mm/yyyy hh:mm'`, for example `'14/01/2025 09:00'`
- `datetime` or `date` objects. A `datetime` at exactly midnight is treated as a date with no time.

**Returns**

- A `pd.DataFrame` with one row per test. The result is also stored on `ss.tests_df`.
- A message string if no dataframe is produced:
  - `'Start date does not match format ...'`, `'Stop date ...'` or `'Modified date ...'` if a date can't be read
  - `'Get request failed.'` if the first request returns an error status
  - `'No data found.'` if no tests match

When a string is returned, `ss.tests_df` is removed. Check the result with `isinstance(result, str)` before using it as a dataframe.

**Raises**

- `ValueError` if `stop_date` is before `start_date`
- `ValueError` if the dates are 180 days or more apart, because the SmartSpeed API limits a query to under 180 days

**Common columns**

The nested `runningSummaryFields` and `additionalOptionsFields` objects are flattened into separate columns. Columns from `runningSummaryFields` keep their own names, without a prefix.

| Column | Description |
|---|---|
| `id`, `testResultId` | Test identifiers |
| `profileId` | Athlete profile ID |
| `testDateUtc` | When the test was recorded (UTC) |
| `testTypeName`, `testName` | Test type and name, such as a 10/20/40 sprint |
| `repCount`, `deviceCount`, `isValid` | Test metadata |
| `totalTimeSeconds`, `bestSplitSeconds`, `splitAverageSeconds` | Running summary times |
| `gateSummaryFields.splitOne` … `splitFour` | Time between consecutive gates |
| `gateSummaryFields.cumulativeOne` … `cumulativeFour` | Time from the start to each gate |
| `velocityFields.peakVelocityMetersPerSecond`, `velocityFields.meanVelocityMetersPerSecond` | Velocity |
| `velocityFields.fvpSummaryDto.*` | Force-velocity profile, such as `maxVelocity`, `maxForce`, `maxPower`, `rfMax`, `drf`, `tau` |

Which columns appear depends on the test type and how the gates are set up. Use `tests_df.columns` to see what a query returned.

### `get_tests_results`

An alias for `get_tests_info`, kept so code written against the original `vald_smartspeed_api.py` module still works.

## Examples

### One athlete over a date range

```python
df = ss.get_tests_info('01/09/2025', '30/09/2025', profile_id=profile_id)

if isinstance(df, str):
    print(df)
else:
    print(df[['testDateUtc', 'testName', 'bestSplitSeconds']])
```

### Every athlete in a group

```python
import pandas as pd

profiles_df = auth.get_group_profiles(groupName='Track and Field', categoryName='Team')
profiles_df['athlete'] = profiles_df['givenName'] + ' ' + profiles_df['familyName']

frames = []
for pid in profiles_df['profileId']:
    df = ss.get_tests_info('08/01/2026', '16/01/2026', profile_id=pid)
    if not isinstance(df, str):
        frames.append(df)

group_df = pd.concat(frames, ignore_index=True).merge(
    profiles_df[['profileId', 'athlete']], on='profileId', how='left'
)

summary = group_df.groupby(['testName', 'athlete'])['gateSummaryFields.splitOne'].mean()
```

### Using datetime objects and a different timezone

```python
from datetime import datetime

df = ss.get_tests_info(
    datetime(2025, 1, 14, 6, 0),
    datetime(2025, 1, 14, 12, 0),
    timezone='America/New_York',
)
```

### Ranges longer than 180 days

Split the range into smaller windows and combine the results:

```python
from datetime import date, timedelta

start, end = date(2025, 1, 1), date(2025, 12, 31)
frames = []
while start <= end:
    window_end = min(start + timedelta(days=150), end)
    df = ss.get_tests_info(start, window_end)
    if not isinstance(df, str):
        frames.append(df)
    start = window_end + timedelta(days=1)

year_df = pd.concat(frames, ignore_index=True)
```

## See also

- [SmartSpeed example notebook](../../examples/Vald_smartspeed_Example.ipynb)
- [ValdAuth](auth.md), for tokens, groups and profiles
