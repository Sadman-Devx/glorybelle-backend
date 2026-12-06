from django.urls import path

from .views import EnquiryCreateView, WithdrawalCreateView

urlpatterns = [
    path("enquiries/", EnquiryCreateView.as_view(), name="enquiry-create"),
    path("withdrawal/", WithdrawalCreateView.as_view(), name="withdrawal-create"),
]
