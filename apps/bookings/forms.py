from django import forms
from django.forms import formset_factory
from django.utils import timezone

from apps.fleet.models import BusType
from apps.operations.models import Route


class TripSearchForm(forms.Form):
    source = forms.ChoiceField(required=False, choices=(), widget=forms.Select(attrs={"class": "form-select"}))
    destination = forms.ChoiceField(required=False, choices=(), widget=forms.Select(attrs={"class": "form-select"}))
    travel_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    bus_type = forms.ModelChoiceField(
        required=False,
        queryset=BusType.objects.filter(is_active=True).order_by("name"),
        empty_label="All Premium Types",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    departure_window = forms.ChoiceField(
        required=False,
        choices=(
            ("", "Any Time"),
            ("morning", "Morning"),
            ("afternoon", "Afternoon"),
            ("evening", "Evening"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cities = sorted(
            {
                city
                for route in Route.objects.filter(status="active").values_list("source_city", "destination_city")
                for city in route
                if city
            }
        )
        choices = [("", "Any City")] + [(city, city) for city in cities]
        self.fields["source"].choices = choices
        self.fields["destination"].choices = choices

    def clean(self):
        cleaned_data = super().clean()
        source = cleaned_data.get("source")
        destination = cleaned_data.get("destination")
        travel_date = cleaned_data.get("travel_date")

        if source and destination and source == destination:
            raise forms.ValidationError("Source and destination must be different.")
        if travel_date and travel_date < timezone.localdate():
            raise forms.ValidationError("Travel date cannot be in the past.")
        return cleaned_data


class BookingContactForm(forms.Form):
    contact_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Primary contact name"}))
    contact_phone = forms.CharField(max_length=20, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+977-98XXXXXXXX"}))
    contact_email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email address"}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Optional information for the operator"}))


class PassengerForm(forms.Form):
    full_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Passenger full name"}))
    phone = forms.CharField(max_length=20, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+977-98XXXXXXXX"}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Passenger email"}))
    gender = forms.ChoiceField(
        required=False,
        choices=(("", "Select gender"), ("male", "Male"), ("female", "Female"), ("other", "Other")),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    id_type = forms.ChoiceField(
        required=False,
        choices=(
            ("", "Select ID type"),
            ("citizenship", "Citizenship"),
            ("license", "License"),
            ("passport", "Passport"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    id_number = forms.CharField(required=False, max_length=100, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "ID number"}))


PassengerFormSet = formset_factory(PassengerForm, extra=0)
