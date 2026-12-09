# Changelog

All notable changes to VALDPY will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Support for all five VALD testing platforms
- OAuth 2.0 authentication with token management
- Multi-region API support (USA, Australia, Europe)
- Automatic pagination for large datasets
- Type hints for better IDE support
- Comprehensive documentation and examples

### Changed
- Refactored original API utilities into modular classes
- Improved error handling and status code management

### Fixed
- Fixed date formatting for API requests
- Improved credentials file handling

## [0.1.2] - 2026-12-09

### Changed
- **Minimum Python version is now 3.10** (`requires-python = ">=3.10"`). The package already needed 3.10: it uses `X | Y` type hints, which need 3.10, and `zoneinfo`, which needs 3.9. So 0.1.1 failed to import on Python 3.8 and 3.9. With this change, pip refuses to install on older versions instead of installing a package that fails on import. The supported versions listed on PyPI are now 3.10–3.12, and CI tests 3.10–3.12.
- **SmartSpeedAPI**: `get_tests_info` now calls the SmartSpeed `/v1/team/{tenantId}/tests` endpoint.
  The previous version used ForceDecks-style endpoints, which SmartSpeed does not provide.
- **SmartSpeedAPI**: `get_tests_info` now takes a date range instead of a single date:
  `get_tests_info(start_date, stop_date, profile_id=None, modified_date=None, timezone=Settings.DEFAULT_TIMEZONE)`
  - Dates can be `'dd/mm/yyyy'`, `'dd/mm/yyyy hh:mm'`, `datetime` or `date`. They are converted to UTC from `timezone`, which defaults to `America/Los_Angeles`.
  - A date-only `stop_date` includes that whole day (up to 23:59:59).
  - `profile_id` filters to one athlete. `modified_date` returns only tests modified on or after that date.
  - Every page of results is requested and combined into one dataframe.
  - The nested `runningSummaryFields` and `additionalOptionsFields` are flattened into columns, such as `bestSplitSeconds`, `gateSummaryFields.splitOne` and `velocityFields.fvpSummaryDto.maxVelocity`.
  - Returns a message string (`'Get request failed.'`, `'No data found.'`, or a date-format message) on failure, the same way `ForeDecksAPI` does.
  - Raises `ValueError` if `stop_date` is before `start_date`, or if the range is 180 days or more (the SmartSpeed API's limit).
- **NordBordAPI** and **ForceFrameAPI**: rewritten from the dev modules (`vald_nordbord_api.py`, `vald_forceFrame_api.py`) to match `ForeDecksAPI`. Both classes now behave the same way:
  - `get_tests_info(date, profile_id=None, timezone=Settings.DEFAULT_TIMEZONE)` accepts `'dd/mm/yyyy'`, `'dd/mm/yyyy hh:mm'`, ISO 8601 UTC strings, `datetime` or `date`. Dates are converted to UTC from `timezone`, replacing the fixed `hour=5` shift.
  - `get_tests_info` requests every page by repeating the request from the last `modifiedDateUtc` until the API returns 204. It stops if `modifiedDateUtc` doesn't move forward, and removes tests that appear on two pages.
  - `get_tests_info` returns a dataframe, or a message string (`'Get request failed.'`, `'No data found.'`, or a date-format message), the same way `ForeDecksAPI` does.
  - `get_test_results(test_id)` returns the test JSON as a dict (also stored on `self.test`), or `None` on failure.
  - `get_force_trace(test_id)` returns the force trace as a dataframe with `sample_number`, `time_s` and `sampling_frequency_hz` columns (also stored on `self.raw['forces']`), or `None` on failure.
- **NordBordAPI**: the `get_tests_info` argument `modifiedDate` is now `date`, matching `ForeDecksAPI`.

### Added
- **SmartSpeedAPI**: `get_tests_results` alias for `get_tests_info`, so code written against the original `vald_smartspeed_api.py` still works.
- **NordBordAPI**: `get_tests(modified_date, profileID=None)` alias for `get_tests_info`, matching the dev module.
- **ForceFrameAPI**: `get_tests_info`, now the main method. `get_tests(modifiedDate, profileID=None)` is kept as an alias.
- `utils.estimate_sampling_frequency(ticks)`: shared helper that NordBord and ForceFrame use to estimate the sampling rate of a force trace.
- SmartSpeed API reference page: `docs/api_reference/smartspeed.md`.
- SmartSpeed example notebook sections for pulling a date range, filtering to one athlete, pulling a whole group and summarizing split times.

### Removed
- **SmartSpeedAPI**: `get_test_results(test_id)`. It called a ForceDecks trials endpoint that SmartSpeed does not have. Test results are now returned by `get_tests_info`.

### Fixed
- The SmartSpeed example notebook now passes `groupName` / `categoryName` to `ValdAuth.get_group_profiles` and uses the `givenName` / `familyName` columns.
- Fixed links to the SmartSpeed example notebook in `README.md` and `examples/README.md`. They used the wrong capitalization.
- Bugs fixed while porting from the dev SmartSpeed module:
  - Pagination now moves to the next page. Before, it requested page 2 over and over.
  - The query string now starts with `?` even when no athlete filter is given.
  - The `ModifiedFromUtc` filter is now sent as a string. A trailing comma had turned it into a tuple.
  - The index is reset before flattening, so the flattened columns stay on the right rows when results span several pages.
- **ForceFrameAPI**:
  - The Europe URL is now `prd-euw-api-externalforceframe`. It was `extforceframe`.
  - `get_tests` no longer loops forever. It compared the response object to `204` instead of checking `status_code`, so the check never matched.
  - `get_tests` now returns the dataframe. It used to return `None`.
  - `get_force_trace` no longer fails with a `NameError`: `numpy` wasn't imported and `samplingFreq` was never defined.
- **NordBordAPI**: `get_tests_info` now requests every page. Before, it only returned the first page.
- **NordBordAPI** / **ForceFrameAPI**: a badly formatted date now returns a message instead of crashing with an `AttributeError` on a string.
- Docs, README and the SmartSpeed example notebook now use `auth.headers`. `ValdAuth` has no `header` attribute.
- The NordBord and ForceFrame example notebooks now check for the message strings returned on failure.

### Migration
```python
# Before (0.1.1)
tests_df = ss.get_tests_info('01/01/2025')
results_df = ss.get_test_results(test_id)

# After (0.1.2)
tests_df = ss.get_tests_info('01/01/2025', '31/01/2025', profile_id=profile_id)

# NordBord: keyword renamed
nb.get_tests_info(modifiedDate='01/01/2025')   # before
nb.get_tests_info(date='01/01/2025')           # after (or pass it positionally)

# ForceFrame: get_tests now returns the dataframe; failures return a string
ff.get_tests(modifiedDate='01/01/2025'); ff.tests_df   # before
tests_df = ff.get_tests_info('01/01/2025')            # after
if isinstance(tests_df, str):
    print(tests_df)
```

## [0.1.0] - 2025-05-25

### Added
- Initial release
- **ValdAuth**: Authentication and tenant management
- **ForeDecksAPI**: Force plate testing data access
- **DynamoAPI**: Jump and power testing data access
- **ForceFrameAPI**: Advanced force measurement data access
- **NordBordAPI**: Leg press strength testing data access
- **SmartSpeedAPI**: Timing gate system data access
- Utility functions for API interactions
- Pandas DataFrame outputs for easy data analysis
- Jupyter notebook examples for each platform
- Comprehensive documentation
- MIT License

### Known Limitations
- Currently read-only for test data retrieval
- Profile assignments require additional development
- Real-time data streaming not yet supported

---

## Version History

### v0.1.2
- SmartSpeed API rewritten to use date-range test queries; SmartSpeed docs and example updated
- NordBord and ForceFrame APIs rebuilt on the ForceDecks pattern (full pagination, timezone-aware dates, bug fixes)

### v0.1.0 (Initial Release)
- First stable release with full support for VALD APIs

---

For older versions and more details, see [GitHub Releases](https://github.com/dgaytanjenkins/Valdpy/releases)
