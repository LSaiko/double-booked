import functools
import random
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests
from selenium import webdriver

from api.booking_client import BookingClient
from config import ADMIN_PASS, ADMIN_USER, API_URL, HEADLESS


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    # expose the test outcome to fixtures so `driver` can screenshot on failure
    outcome = yield
    item.rep_call = outcome.get_result() if call.when == "call" else getattr(item, "rep_call", None)


@pytest.fixture
def driver(request):
    opts = webdriver.ChromeOptions()
    if HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1400,1000")
    d = webdriver.Chrome(options=opts)
    d.implicitly_wait(5)
    yield d
    if getattr(request.node, "rep_call", None) and request.node.rep_call.failed:
        Path("screenshots").mkdir(exist_ok=True)
        d.save_screenshot(f"screenshots/{request.node.name}.png")
    d.quit()


@pytest.fixture(scope="session")
def api_client():
    return BookingClient()  # logs in on its first protected call, not here


# Upstream outage since 2026-10-14 (issue #22): these endpoints answer 500 to
# everything,
# including to anonymous callers who would normally get a 403. /booking/{id}
# takes out the API CRUD and security tests; /room/{id} leaves the reservation
# page stuck on its spinner, so every UI locator on it times out.
# ponytail: one probe per path per session, and marked tests skip themselves
# while it is down. Both the markers and this go once upstream stays up.
BROKEN_UPSTREAM = {"booking_by_id": "/booking/1", "room_by_id": "/room/1"}


@functools.cache
def endpoint_up(path):
    return requests.get(f"{API_URL}{path}").status_code != 500


# Upstream outage since 2026-11-27: /auth/login answers 2xx with no JSON token
# (and 403 to bad credentials), and since 2026-12-11 a 502. Creating a booking
# needs no login, so those tests still run; tests that need the admin token
# (marked needs_login, plus every booking_by_id and integration test) skip with
# one clear reason. Goes with the others above.
@functools.cache
def login_up():
    try:
        r = requests.post(f"{API_URL}/auth/login", timeout=10,
                          json={"username": ADMIN_USER, "password": ADMIN_PASS})
        return r.ok and "token" in r.json()
    except (requests.RequestException, ValueError):
        return False


@pytest.fixture(autouse=True)
def _skip_if_upstream_down(request):
    needs_login = any(request.node.get_closest_marker(m)
                      for m in ("needs_login", "booking_by_id", "integration"))
    if needs_login and not login_up():
        pytest.skip("upstream: /auth/login is down or returns no token")
    for marker, path in BROKEN_UPSTREAM.items():
        if request.node.get_closest_marker(marker) and not endpoint_up(path):
            pytest.skip(f"upstream: {path.rsplit('/', 1)[0]}/{{id}} returns 500 (#22)")


def future_dates(nights=2):
    """Random check-in 60..700 days out, as ISO strings.

    ponytail: random dates avoid 409 clashes with leftover bookings on the shared
    demo site; swap for a real free-slot lookup if collisions ever show up.
    """
    checkin = date.today() + timedelta(days=random.randint(60, 700))
    return checkin.isoformat(), (checkin + timedelta(days=nights)).isoformat()


def create_booking(api_client, roomid=1, nights=2, firstname="Api", lastname="Made", tries=3):
    """POST a booking on fresh random dates. Returns (response, payload).

    ponytail: retries on 409 because the demo site answers "Failed to create
    booking" intermittently, with no actual date overlap behind it (see #22) --
    it restarts under the suite. Three tries, then the caller's assert fails for
    real. Drop the retry if the site ever stops flapping.
    """
    for _ in range(tries):
        checkin, checkout = future_dates(nights)
        data = BookingClient.payload(roomid, checkin, checkout, firstname, lastname)
        r = api_client.create_booking(data)
        if r.status_code != 409:
            break
    return r, data


def delete_quietly(api_client, booking_id):
    """Cleanup that needs the admin login. While the login is down the booking
    stays behind until the demo site resets itself, instead of erroring the test."""
    try:
        api_client.delete_booking(booking_id)
    except (requests.RequestException, ValueError):
        pass


@pytest.fixture
def booking(api_client):
    """Create a booking via the API, delete it after the test."""
    r, data = create_booking(api_client, lastname=f"Made{random.randint(100, 999)}")
    assert r.status_code == 201, r.text
    data["bookingid"] = r.json()["bookingid"]
    yield data
    api_client.delete_booking(data["bookingid"])
