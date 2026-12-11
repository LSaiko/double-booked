# CLAUDE.md

Guidance for AI assistants working in this repo. See also `README.md`, `overview_architecture.md`, `.github/pull_request_template.md`.

## What this is

Hybrid API + UI test automation (pytest, `requests`, Selenium) for https://automationintesting.online (restful-booker-platform), a shared public demo site.

## Commands

```bash
pip install -r requirements.txt
pytest                    # everything; HTML report in reports/report.html
pytest -m api             # no browser
pytest -m ui
pytest -m integration
HEADLESS=0 pytest -m ui   # watch the browser
```

Chrome must be installed; Selenium Manager fetches the driver.

## Layout

- `api/booking_client.py`: `BookingClient`, thin `requests.Session` wrapper returning raw responses
- `pages/`: Page Objects (`BasePage`, `HomePage`, `BookingPage`, `AdminPage`); locators and browser actions only, no assertions
- `tests/api`, `tests/ui`, `tests/integration`: assertions live here only
- `conftest.py`: `driver` (function), `api_client` (session), `booking` (create then delete), upstream-outage skip logic
- `config.py`: `BASE_URL`, `ADMIN_USER`, `ADMIN_PASS`, `HEADLESS` from env

## Conventions

- Keep layers honest: browser in `pages/`, HTTP in `api/`, assertions in `tests/`
- Every test carries a marker: `api`, `ui` or `integration` (CI selects by marker). Use `booking_by_id` / `room_by_id` when a test needs an endpoint that has been failing upstream
- The site is shared: any booking a test creates must be deleted by the test or its fixture; use `future_dates()` random dates
- Cross-layer assertions poll (`eventually`) rather than read immediately after a write
- Do not hardcode secrets; credentials default to the public demo `admin` / `password` and are env-overridable
- Add an entry under Unreleased in `Changelog.md` (exact casing); update the README for behaviour or site-quirk changes
- Do not claim test results you did not run: the target site is flaky and has had outages (see Changelog 0.3.0)
