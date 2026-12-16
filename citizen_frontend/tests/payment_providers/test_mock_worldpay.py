from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
from django.urls import reverse

from citizen_frontend.payment_providers.mock_providers.mock_worldpay import (
    FAILED_PAYMENT_REQUEST,
    SUCCESSFUL_PAYMENT_REQUEST,
)
from citizen_frontend.payment_providers.worldpay.forms.worldpay_response import WorldPayResponseForm


@pytest.fixture
def mock_post(mocker):
    yield mocker.patch.object(requests, "post")


def test_mock_worldpay_handles_successful_payment_request(client, mock_post):
    expect_return_form = WorldPayResponseForm(
        {
            "cartId": SUCCESSFUL_PAYMENT_REQUEST["cartId"],
            "instId": SUCCESSFUL_PAYMENT_REQUEST["instId"],
            "amount": SUCCESSFUL_PAYMENT_REQUEST["amount"],
            "transStatus": "Y",
            "transId": "UUID",
            "callBackPW": SUCCESSFUL_PAYMENT_REQUEST["callBackPW"],
        }
    )

    response = client.post(reverse("worldpay"), data=SUCCESSFUL_PAYMENT_REQUEST)
    parsed_response = urlsplit(response.url)

    assert response.status_code == 307
    assert parsed_response.path == reverse("worldpayCallback")

    if expect_return_form.is_valid():
        data = expect_return_form.cleaned_data

    assert dict(parse_qsl(parsed_response.query)) == data


def test_mock_worldpay_handles_failed_payment_request(client, mock_post):
    expect_return_form = WorldPayResponseForm(
        {
            "cartId": FAILED_PAYMENT_REQUEST["cartId"],
            "instId": FAILED_PAYMENT_REQUEST["instId"],
            "amount": FAILED_PAYMENT_REQUEST["amount"],
            "transStatus": "C",
            "callBackPW": FAILED_PAYMENT_REQUEST["callBackPW"],
        }
    )

    response = client.post(reverse("worldpay"), data=FAILED_PAYMENT_REQUEST)
    parsed_response = urlsplit(response.url)

    assert response.status_code == 307
    assert parsed_response.path == reverse("worldpayCallback")

    if expect_return_form.is_valid():
        data = expect_return_form.cleaned_data

    assert dict(parse_qsl(parsed_response.query, keep_blank_values=True)) == data


def test_mock_worldpay_returns_400_invalid_request(client, mock_post):
    response = client.post(reverse("worldpay"), data={"invalid": "form format"})

    assert response.status_code == 400
