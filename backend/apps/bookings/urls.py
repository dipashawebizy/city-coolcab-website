from django.urls import path

from apps.bookings.views import (
    BookingCreateView,
    BookingHistoryView,
    EnquiryCreateView,
    EnquiryTermsView,
    PackagesListView,
    PlacesAutocompleteView,
    PlacesDetailsView,
)

urlpatterns = [
    path("enquiry/packages/", PackagesListView.as_view(), name="enquiry-packages"),
    path("enquiry/terms/", EnquiryTermsView.as_view(), name="enquiry-terms"),
    path("enquiry/", EnquiryCreateView.as_view(), name="enquiry-create"),
    path("booking/", BookingCreateView.as_view(), name="booking-create"),
    path("booking-history/", BookingHistoryView.as_view(), name="booking-history"),
    path("places/autocomplete/", PlacesAutocompleteView.as_view(), name="places-autocomplete"),
    path("places/details/", PlacesDetailsView.as_view(), name="places-details"),
]
