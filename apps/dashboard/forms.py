from django import forms

from apps.fleet.models import Driver, Helper, StaffStatus
from apps.operations.models import Trip, TripStatus


class DriverHelperAssignmentForm(forms.Form):
    trip = forms.ModelChoiceField(
        queryset=Trip.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    driver = forms.ModelChoiceField(
        queryset=Driver.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    helper = forms.ModelChoiceField(
        queryset=Helper.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Optional assignment notes",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["trip"].queryset = Trip.objects.select_related("route", "bus").filter(
            status__in=[TripStatus.OPEN, TripStatus.SCHEDULED, TripStatus.FULL]
        ).order_by("travel_date", "departure_datetime")
        self.fields["driver"].queryset = Driver.objects.filter(status=StaffStatus.ACTIVE).order_by("full_name")
        self.fields["helper"].queryset = Helper.objects.filter(status=StaffStatus.ACTIVE).order_by("full_name")
