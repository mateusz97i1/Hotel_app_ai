from django import forms
from django.forms import ModelForm
from django.utils import timezone
from datetime import timedelta

from rooms.models import HotelGuest, Reservation, NumberOfGuest, HotelRoom


class HotelGuestForm(ModelForm):
    def adult():
            return timezone.localdate() - timedelta(days=365*18)

    date_of_birth = forms.DateField(
        initial=adult(), 
        widget=forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d")
    )

    class Meta:
        model = HotelGuest
        fields = ['first_name', 'last_name', 'date_of_birth', 'id_passport',
                  'country', 'post_code', 'phone', 'email']
        widgets = {
            'first_name': forms.TextInput(attrs={'placeholder': 'John'}),
            'last_name': forms.TextInput(attrs={'placeholder': 'Smith'}),
            'id_passport': forms.TextInput(attrs={'placeholder': 'e.g. ABC123'}),
            'post_code': forms.TextInput(attrs={'placeholder': 'e.g. 11-111'}),
            'phone': forms.TextInput(attrs={'placeholder': '123456789'}),
            'email': forms.EmailInput(attrs={'placeholder': 'example@email.com'}),
        }


class AvailabilityForm(forms.Form):
    """Checks room avaliability"""
    def tomorrow():
        return timezone.localdate() + timedelta(days=1)

    check_in = forms.DateField(
        initial=timezone.localdate(), 
        widget=forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d")
    )
    check_out = forms.DateField(initial=tomorrow(),
        widget=forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d"))
    number_of_guests = forms.TypedChoiceField(
        choices=NumberOfGuest.choices,
        coerce=int,
        initial=NumberOfGuest.ONE
    )


    def clean_check_in(self):
        """make sure booking reservation in the past is not possible"""
        
        value=self.cleaned_data["check_in"]
        if value < timezone.localdate():
            raise forms.ValidationError("Check in can not be in the past")
        return value

    
    def clean(self):
        cleaned= super().clean()

        check_in = cleaned.get("check_in")
        check_out = cleaned.get("check_out")

        if check_in and check_out and check_out <= check_in:
            raise forms.ValidationError("Check out must be after Check in.")

        return cleaned


class ReservationForm(ModelForm):
    class Meta:
        model= Reservation
        fields = ["room","number_of_guests","check_in","check_out"]
        widgets = {
            "check_in": forms.DateInput(attrs={"type": "date"}),
            "check_out": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['room'].disabled=True

        room = self.initial["room"]
        if not isinstance(room, HotelRoom):
            room = HotelRoom.objects.get(pk=room)

        self.fields["number_of_guests"].choices = [
        c for c in NumberOfGuest.choices if c[0] <= room.max_guests
        ]