import uuid

from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.conf import settings

from django.db import models, transaction
from django_countries.fields import CountryField


class Building(models.TextChoices):
    A = "A", "Building A"
    B = "B", "Building B"


class RoomCapacity(models.IntegerChoices):
    TWO = 2, "Up to 2 guests"
    FOUR = 4, "Up to 4 guests"


class NumberOfGuest(models.IntegerChoices):
    ONE = 1, "1"
    TWO = 2, "2"
    THREE = 3, "3"
    FOUR = 4, "4"
    FIVE = 5, "5"
    SIX = 6, "6"


class HotelRoom(models.Model):
    """DB of all existing rooms."""

    room_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    building = models.CharField(max_length=1, choices=Building.choices)
    room_number = models.CharField(max_length=10)
    description = models.TextField(blank=True)
    price_per_night = models.DecimalField(max_digits=8, decimal_places=2)
    max_guests = models.PositiveSmallIntegerField(choices=RoomCapacity.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["building", "room_number"], name="unique_room_per_building"
            )
        ]

    def __str__(self):
        return f"Building {self.building} - Room {self.room_number}"


class HotelGuest(models.Model):
    """Lead guest data needed for making a reservation."""

    phone_validator = RegexValidator(
        regex=r"^\+?\d{7,15}$", message="Enter a valid phone number."
    )

    guest_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    id_passport = models.CharField(max_length=50)
    country = CountryField(blank_label="(select country)")
    post_code = models.CharField(max_length=20)
    phone = models.CharField(max_length=20, validators=[phone_validator])
    email = models.EmailField()
    #account related to "my reservation panel"
    account = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null= True,
        blank= True,
        on_delete= models.SET_NULL,
        related_name="guest_profile"
    )

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Reservation(models.Model):
    """A booking linking a guest to a room for a given date range.

    booked_by: reffers to a person who made a reservation fe: online user or staff account
    """

    booking_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booked_by = models.ForeignKey(
    settings.AUTH_USER_MODEL,
    on_delete=models.PROTECT,
    related_name="reservations",
    )
    room = models.ForeignKey(
        HotelRoom, on_delete=models.PROTECT, related_name="reservations"
    )
    guest = models.ForeignKey(
        HotelGuest, on_delete=models.PROTECT, related_name="reservations"
    )
    number_of_guests = models.PositiveSmallIntegerField(choices=NumberOfGuest.choices ,validators=[MinValueValidator(1), MaxValueValidator(6)])
    check_in = models.DateField()
    check_out = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_cancelled = models.BooleanField(default=False)



    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(check_out__gt=models.F("check_in")),
                name="check_out_after_check_in",
            )
        ]

    def clean(self):

        if not (self.check_in and self.check_out and self.room_id):
            return
        
        if self.check_out <= self.check_in:
            raise ValidationError("Check out must be after Check in.")

        if self.number_of_guests> self.room.max_guests:
            raise ValidationError(
                f"This room allow max number of guests: {self.room.max_guests}"
            )

        overlapping = Reservation.objects.filter(
            room = self.room,
            is_cancelled = False,
            check_in__lt=self.check_out,
            check_out__gt=self.check_in

        ).exclude(pk=self.pk)

        if overlapping.exists():
            raise ValidationError("This room is already booked for the selected dates.")


    def save(self, *args, **kwargs):
        with transaction.atomic():
            HotelRoom.objects.select_for_update().get(pk=self.room_id)
            self.full_clean()
            super().save(*args, **kwargs)
        
    def __str__(self):
        return f"Booking {self.booking_id}: {self.room} for {self.guest} ({self.check_in} -> {self.check_out})"