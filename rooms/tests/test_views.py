import pytest

from datetime import date, timedelta
from django.urls import reverse
from django_htmx.http import HttpResponseClientRedirect
from pytest_django.asserts import assertTemplateUsed, assertRedirects
from django.core.exceptions import ValidationError
from django.conf import settings

from django.test import Client
from unittest.mock import patch
from model_bakery import baker


from rooms.models import HotelGuest, HotelRoom, Reservation
from rooms.forms import HotelGuestForm, AvailabilityForm, ReservationForm

# ------------------ FIXTURES---------------

#------------------TEST_CASES--------------

class TestBaseView:
    """"Test base views that only render templates"""

    url_name = 'rooms:home'
    template_name = 'home.html'

    def test_template_renders_correctly(self, client: Client)-> None:

        url = reverse(self.url_name)

        response = client.get(url)

        assert response.status_code == 200
        assert self.template_name in [t.name for t in response.templates]


@pytest.mark.django_db
class TestRoomAvailabilityView:
    """form checks room availability in db"""


    url_name ="rooms:room_availability"
    template_name = "check_availability.html"
    partial_name = "partials/availability_result.html"

    @pytest.fixture
    def params(self) -> dict:
        """quick reservation paremetrs"""

        check_in = date.today() + timedelta(days=1)
        return{
            "check_in" : check_in,
            "check_out" : check_in + timedelta(days=3),
            "number_of_guest" : 2
        }

    

    def test_template_renders_correctly(self, client: Client) -> None:

        url = reverse(self.url_name)

        response = client.get(url)

        assert response.status_code == 200
        assert self.template_name in [t.name for t in response.templates]

    
    def test_form_is_valid_render_results(self, client: Client, params :dict) -> None:
        """uses baker for: Automatically generates test data for Django models"""

        hotel_room = baker.make('HotelRoom', max_guests=2)

        url = reverse(self.url_name)

        response = client.get(url,params)

        assert response.status_code == 200
        assert self.partial_name in [t.name for t in response.templates]
        assert list(response.context["available_rooms"]) == [hotel_room]


    def test_busy_room_is_excluded(self, client: Client, params: dict) -> None:

        free = baker.make('HotelRoom', max_guests = 2)
        busy = baker.make('HotelRoom', max_guests = 2)
        guest = baker.make('Reservation',
                        room = busy,
                        check_in = params["check_in"],
                        check_out = params["check_out"],
                        is_cancelled = False,
                        number_of_guests = 2)

        url = reverse(self.url_name)

        response = client.get(url,params)

        assert response.status_code == 200
        assert list(response.context["available_rooms"]) == [free]


    def test_cancelled_resrvation_does_not_block_room(self, client: Client, params: dict) -> None:

        cancelled = baker.make('HotelRoom', max_guests = 2)
        guest = baker.make('Reservation',
                        room = cancelled,
                        check_in = params["check_in"],
                        check_out = params["check_out"],
                        is_cancelled = True,
                        number_of_guests =2 )

        url = reverse(self.url_name)

        response = client.get(url,params)

        assert response.status_code == 200
        assert list(response.context["available_rooms"]) == [cancelled]


    def test_room_is_too_small_excluded(self, client : Client, params : dict) -> None:

        params["number_of_guest"] = 3

        small = baker.make('HotelRoom', max_guests = 2)

        url = reverse(self.url_name)

        response = client.get(url, params)

        assert response.status_code == 200
        assert list(response.context["available_rooms"]) == []


    def test_invalid_form_returns_no_rooms(self, client: Client) -> None:

        url= reverse(self.url_name)

        response = client.get(url,{"check_in": "no-date"})

        assert response.status_code == 200
        assert response.context["available_rooms"] is None
        assert response.context["availability_form"].errors


    def test_htmx_request_renders_partial(self, client: Client, params: dict) -> None:

        url = reverse(self.url_name)
        response = client.get(url,params,headers={"HX-Request":"true"})

        assert self.partial_name in [t.name for t in response.templates]
        assert self.template_name not in [t.name for t in response.templates]


@pytest.mark.django_db
class TestBookingPageView:
    """guest data + reservation on one page"""

    url_name="rooms:booking"
    template_name="booking_page.html"
    url_name_success="rooms:booking_success"
    template_name_success="booking_success.html"


    @pytest.fixture
    def user(self, django_user_model):
        return django_user_model.objects.create_user(
            username="test_user", password="test_pass", email="test_email@test.com"
        )


    @pytest.fixture
    def room(self):
        return baker.make(HotelRoom)

    @pytest.fixture
    def valid_data(self, room):

        return{
            # HotelGuestForm
            "first_name": "Jan",
            "last_name": "Kowalski",
            "date_of_birth": "1990-05-20",
            "id_passport": "ABC123456",
            "country": "Poland",
            "post_code": "00-001",
            "phone": "+48123456789",
            "email": "jan@test.com",
            # ReservationForm
            "room": room.pk,
            "number_of_guests": 2,
            "check_in": "2026-12-10",
            "check_out": "2026-12-12",
        }


    def test_template_renders_correctly(self, user, room, client:Client) -> None:

        client.force_login(user)
        url= reverse(self.url_name,args=[room.pk])
        print(room.pk)
        response= client.get(url) 

        assert response.status_code == 200
        assertTemplateUsed(response, self.template_name)


    def test_user_can_book_room(self,user,room,valid_data,client:Client)-> None:

        client.force_login(user)
        url=reverse(self.url_name, args=[room.pk])

        response = client.post(url, data=valid_data)

        reservation=Reservation.objects.get()

        assert response.status_code == 302
        assert reservation.booked_by == user
        assert HotelGuest.objects.count() == 1 
        assert response.url == reverse(self.url_name_success,args=[reservation.pk])


    def test_invalid_data_does_not_create_reservation(self,user,room,client:Client)-> None:

        client.force_login(user)
        url=reverse(self.url_name, args=[room.pk])

        invalid_data = {
            # HotelGuestForm
            "first_name": "Jan",
            "last_name": "Kowalsdki",
            "date_of_birth": "1990-05-20",
            "id_passport": "ABC123456",
            "country": "Poland",
            "post_code": "00-001",
            "phone": "+48123456789",
            "email": "jan@test.com",
            # ReservationForm
            "room": room.pk,
            "number_of_guests": 2,
            "check_in": "2026-12-12",
            "check_out": "2026-12-10",
            }

        response = client.post(url, data=invalid_data)

        assertTemplateUsed(response, self.template_name)
        assert Reservation.objects.count() == 0
        assert HotelGuest.objects.count() == 0
        assert response.status_code == 200


    def test_staff_booking_creates_new_guest_without_account(self,room,valid_data,django_user_model,client:Client)-> None:

        staff = django_user_model.objects.create_user(
              username="staff_user", password="staff_pass", email="staff_email@test.com", is_staff=True
        )

        client.force_login(staff)

        url = reverse(self.url_name, args=[room.pk])
        response = client.post(url,data= valid_data)

        assert response.status_code == 302
        reservation = Reservation.objects.get()
        assert reservation.guest.account is None
        assert reservation.booked_by == staff

    
    def test_taken_room_is_rejected(self, room, user,  valid_data, client: Client)-> None:

        client.force_login(user)

        url=reverse(self.url_name,args=[room.pk])

        baker.make(Reservation,
                    room= room,
                    check_in= "2026-12-10",
                    check_out="2026-12-12",
                    number_of_guests= 2,
                    )

        response = client.post(url, data=valid_data)

        assert response.status_code == 200
        assert Reservation.objects.count() == 1
        assert HotelGuest.objects.count() == 1


    @patch.object(Reservation, "save", side_effect=ValidationError("taken"))
    def test_taken_room_rolls_back_guest(self, mock_save, room, user, valid_data, client: Client) -> None:

        client.force_login(user)
        url = reverse(self.url_name, args=[room.pk])

        response = client.post(url, data=valid_data)

        assert response.status_code == 200
        assert HotelGuest.objects.count() == 0
        assert Reservation.objects.count() == 0
        mock_save.assert_called_once()


    def test_anonymous_user_redirected_to_login(self, room, valid_data, client:Client)-> None:

        url = reverse(self.url_name, args=[room.pk])
        response = client.post(url,data=valid_data)

        assert response.url.startswith(reverse("account_login"))
        assert Reservation.objects.count() == 0


    def test_other_users_reservation_returns_404():
        pass