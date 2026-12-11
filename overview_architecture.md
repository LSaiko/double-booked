# Overview and architecture

Three tiers: **High** (why and what), **Medium** (layout and how to run), **Low** (file and function notes).

---

## HIGH LEVEL

### Purpose

Show a hybrid test strategy: API tests for the contract, UI tests for the user journey, and integration tests that check both layers agree, against the public restful-booker-platform demo at https://automationintesting.online.

### What is tested

- **API** (`tests/api`): booking create / get / update / delete, invalid payload validation messages, unknown ids, login with bad credentials, rejection of missing or bogus tokens on protected calls, client-supplied `bookingid` ignored
- **UI** (`tests/ui`): home page room list and navigation, booking form to confirmation, blank-name validation
- **Integration** (`tests/integration`): API-created booking shows in the admin Report calendar, API deletion removes it, UI-created booking is readable through the API

### System under test

A shared public demo (restful-booker-platform: React front end, REST API under `/api`). It resets itself and is occasionally down or flaky, which shapes several design choices below.

### Fit in a QA strategy

| Layer | Catches |
|---|---|
| API | server-side regressions, validation, status codes, auth |
| UI | form, date picker, rendering and clickability defects |
| Integration | serialisation and mapping bugs between front and back end |

API tests are fast and run first; UI tests only run if the API job passes.

### CI flow

`.github/workflows/tests.yml` (name "Tests"): push to `main`, pull requests, and a daily cron at 06:00 UTC.

```
api  (pytest -m api -v)  -- Python 3.12, uploads api-report
  `--> ui  (pytest -m "ui or integration" -v)  -- uploads ui-report + screenshots/
both --> nightly-failure (scheduled runs only): open or comment on a "Nightly run failing" bug issue
```

### Key design decisions

- **API for setup and teardown** inside UI tests (the `booking` fixture), so tests are independent and clean up on a shared site
- **Layered responsibility**: HTTP in `api/`, browser in `pages/`, assertions in `tests/`
- **Resilience to a flaky target**: re-login on 403, retry create on 409, retry page load once on Chrome's error page, polling assertions, and skip-while-upstream-down markers
- **Nightly issue automation** so an unattended failure is noticed

---

## MEDIUM LEVEL

### Module map

| Path | Role |
|---|---|
| `api/booking_client.py` | `BookingClient`: login, token cookie, CRUD calls, payload builder |
| `pages/base_page.py` | `open`, `find`, `click` (JS click), `type`, 10 s explicit wait |
| `pages/home_page.py` | room cards, "Book now" |
| `pages/booking_page.py` | room page, reservation form, confirmation |
| `pages/admin_page.py` | admin login, Report calendar navigation, event titles |
| `tests/api`, `tests/ui`, `tests/integration` | marker-scoped tests |
| `conftest.py` | fixtures, failure screenshot, upstream probes, date and booking helpers |
| `config.py` | environment-driven settings |
| `pytest.ini` | testpaths, HTML report options, marker registry |
| `.github/` | workflow, Dependabot, CODEOWNERS, PR and issue templates |

### Data and fixture flow

1. `api_client` (session): one `BookingClient`, logs in once
2. `booking` (function): `create_booking` posts a booking on random future dates (retrying 409), asserts 201, yields the payload plus `bookingid`, deletes afterwards
3. `driver` (function): Chrome with `implicitly_wait(5)`, 1400x1000; headless unless `HEADLESS=0`; on a failed test saves `screenshots/<test_name>.png`
4. `_skip_if_upstream_down` (autouse): skips tests marked `booking_by_id` / `room_by_id` while that endpoint answers 500

### Running locally

See README or `CLAUDE.md`: `pip install -r requirements.txt`, then `pytest`, optionally `-m api|ui|integration`, `HEADLESS=0` to watch. No Docker; the target is the public site (override with `BASE_URL`).

### Running in CI

Ubuntu runner with preinstalled Chrome, Python 3.12, pip cache. Jobs described above.

### Reporting

- `reports/report.html` (pytest-html, self-contained) uploaded per job (`api-report`, `ui-report`)
- `screenshots/` uploaded with the UI job
- Scheduled failures open or update a `bug` issue linking to the run

---

## LOW LEVEL

### `api/booking_client.py`

- `BookingClient(base_url=API_URL, auth=True)`: logs in on construction when `auth`; `auth=False` gives an unauthenticated client
- `login` posts to `/auth/login`, then `set_token` stores the token as a `token` cookie
- `payload(...)` static builder with default dates, email and phone
- `_send` re-logs in once on a 403 when `auth` is set; `create_booking` does not use it
- `list_bookings` normalises two observed response shapes (`{"bookings": [...]}` or a bare list)
- `update_booking`: the site returns 409 if dates are unchanged, so tests move the dates

### `conftest.py`

- `future_dates(nights)`: random check-in 60 to 700 days ahead (ISO strings)
- `create_booking(api_client, roomid, nights, firstname, lastname, tries=3)`: retries only on 409
- `endpoint_up(path)`: cached probe, true unless the endpoint returns 500
- `BROKEN_UPSTREAM`: marker name to probe path (`booking_by_id` to `/booking/1`, `room_by_id` to `/room/1`); remove along with the markers when upstream stays healthy
- `pytest_runtest_makereport` stores the call report on the item so `driver` can screenshot on failure

### Page objects and locators

- Locators are `(By, value)` class constants; ids and names where available (`BookingPage.FIRSTNAME`), CSS for the room cards, XPath for the Reserve Now button and the confirmation heading, `.rbc-*` classes for the admin calendar
- `BasePage.click` scrolls the element to the centre and clicks via JavaScript because the sticky navbar intercepts native clicks
- `BasePage.open` retries once when the body contains Chrome's "page couldn't load" text
- `AdminPage.go_to_month(label, max_clicks=36)` pages the calendar forward until the month label matches

### Waits and retries

| Where | What |
|---|---|
| `BasePage.wait` | `WebDriverWait` 10 s, visibility |
| `driver` | `implicitly_wait(5)` |
| `eventually(fn, ok, timeout=20, interval=2)` in the integration tests | polls cross-layer state |
| `BookingClient._send` | one re-login on 403 |
| `create_booking` | up to 3 tries on 409 |

### Environment variables (`config.py`)

| Variable | Default | Meaning |
|---|---|---|
| `BASE_URL` | `https://automationintesting.online` | target site; `API_URL` is `BASE_URL/api` |
| `ADMIN_USER` | `admin` | admin login |
| `ADMIN_PASS` | `password` | admin password (public demo default) |
| `HEADLESS` | `1` | `0` shows the browser |

### Extension points

- New page: subclass `BasePage`, add locators and actions, no assertions
- New API call: add a method to `BookingClient` returning the raw response
- New test: add the layer marker; clean up any booking it creates
- New upstream outage: add a marker in `pytest.ini` and an entry in `BROKEN_UPSTREAM`
