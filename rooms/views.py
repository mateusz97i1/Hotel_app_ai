import logging

from django.http import HttpResponse, HttpRequest
from django_htmx.http import HttpResponseClientRedirect
from django.urls import reverse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_safe, require_GET
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Exists, OuterRef
from django_ratelimit.decorators import ratelimit
from django.core.exceptions import ValidationError
from uuid import UUID


from rooms.forms import HotelGuestForm, AvailabilityForm, ReservationForm

from rooms.models import Reservation, HotelRoom, NumberOfGuest


logger = logging.getLogger(__name__)



@require_safe
def home(request: HttpRequest) -> HttpResponse:
    """simple home page"""
    return render(request, 'home.html')


@require_GET
@ratelimit(key="ip", rate="100/h", block=True)
def check_room_availability(request: HttpRequest) -> HttpResponse:
    """check room availability in db"""

    form = AvailabilityForm(request.GET or None)
    rooms = None
    qs = ""

    if form.is_bound and form.is_valid(): #bound means that form contains data- not empty
        data = form.cleaned_data
        busy = Reservation.objects.filter(
            room=OuterRef("pk"),
            is_cancelled=False,
            check_in__lt=data["check_out"],
            check_out__gt=data["check_in"],
        )
        rooms = HotelRoom.objects.filter(
            max_guests__gte=data["number_of_guests"]
        ).filter(~Exists(busy))

        #quesrry set for passing data inside url
        check_in = data["check_in"].isoformat()
        check_out = data["check_out"].isoformat()
        guests = data["number_of_guests"]
        qs = f"check_in={check_in}&check_out={check_out}&number_of_guests={guests}"


    context = {
        "availability_form": form,
        "available_rooms": rooms,
        "qs":qs,
    }

    if request.htmx:
        return render(request, "partials/availability_result.html", context)
    return render(request, "check_availability.html", context)


@transaction.atomic
def _save_booking(guest_form, reservation_form, user):
    """Save guest and reservation together, or neither of them."""
    guest = guest_form.save(commit=False)
    if not user.is_staff:
        guest.account = user
    guest.save()

    reservation = reservation_form.save(commit=False)
    reservation.guest = guest
    reservation.booked_by = user
    reservation.save()
    return reservation


@login_required
def booking_page(request: HttpRequest, room_id) -> HttpResponse:
    """guest data + reservation on one page"""
    room = get_object_or_404(HotelRoom, pk=room_id)

    # staff books for someone else, so always a new guest
    profile = None if request.user.is_staff else getattr(request.user, "guest_profile", None)

    data = request.POST or None
    guest_form = HotelGuestForm(data, instance=profile)
    reservation_form = ReservationForm(
        data,
        initial={**request.GET.dict(), "room": room.pk},
    )

    # validate both to show all errors at once
    if request.method == "POST" and all([guest_form.is_valid(), reservation_form.is_valid()]):
        try:
            reservation = _save_booking(guest_form, reservation_form, request.user)
        except ValidationError as e:
            # room taken in the meantime, guest is rolled back too
            reservation_form.add_error(None, e.messages)
        else:
            url = reverse("rooms:booking_success", args=[reservation.pk])
            # htmx needs a header to redirect the whole page
            if request.htmx:
                return HttpResponseClientRedirect(url)
            return redirect(url)

    context = {
        "guest_form": guest_form,
        "reservation_form": reservation_form,
    }
    return render(request, "booking_page.html", context)


@login_required
def booking_success(request: HttpRequest, booking_id: UUID) -> HttpResponse:
    """redirects do succes page and shows reservation number"""

    reservation = get_object_or_404(Reservation, pk=booking_id, booked_by=request.user)

    return render(request, "booking_success.html", {"reservation": reservation})


def create_profile_guest(request):

    return render(request,'guest_profile_create.html')