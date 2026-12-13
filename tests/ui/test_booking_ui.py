import pytest

import requests

from conftest import delete_quietly, future_dates
from pages.booking_page import BookingPage
from pages.home_page import HomePage

# every UI test walks the reservation page, which /room/{id} 500s have broken
pytestmark = [pytest.mark.ui, pytest.mark.room_by_id]


def test_home_lists_rooms_and_navigates_to_booking(driver):
    home = HomePage(driver).open()
    assert home.room_types() == ["Single", "Double", "Suite"]
    home.book_room(0)
    assert "/reservation/1" in driver.current_url
    assert BookingPage(driver).room_title() == "Single Room"


@pytest.mark.parametrize("roomid, nights, title", [
    (1, 2, "Single Room"),
    (2, 3, "Double Room"),
    (3, 1, "Suite Room"),
])
def test_booking_form_to_confirmation(driver, api_client, roomid, nights, title):
    checkin, checkout = future_dates(nights)
    page = BookingPage(driver).open_room(roomid, checkin, checkout)
    assert page.room_title() == title
    page.book("Selenium", "Tester")
    assert page.confirmation_title() == "Booking Confirmed"
    assert page.confirmed_dates() == f"{checkin} - {checkout}"
    # cleanup: find it through the API so the next run has a clean room
    # (needs the admin login; skipped while it is down, the demo site resets itself)
    try:
        mine = [b for b in api_client.list_bookings(roomid)
                if b["bookingdates"]["checkin"] == checkin and b["lastname"] == "Tester"]
    except (requests.RequestException, ValueError):
        mine = []
    for b in mine:
        delete_quietly(api_client, b["bookingid"])


def test_booking_form_rejects_blank_names(driver):
    checkin, checkout = future_dates()
    page = BookingPage(driver).open_room(1, checkin, checkout)
    page.start_reservation().fill_guest_details("", "", "x@example.com", "01234567890").submit()
    errors = " ".join(page.error_messages())
    assert "Firstname should not be blank" in errors
    assert "Lastname should not be blank" in errors
