import pytest
from conftest import (
    TEST_AUTHORITY,
    TEST_AUTHORITY_PAYMENT_ACCOUNT,
    TEST_CUSTOMISATION_FIXED_FEE,
    TEST_INTERACTION,
    TEST_LICENCE,
    TEST_LICENCE_APPLICATION,
    TEST_PAYMENT,
)
from django.urls import reverse


@pytest.fixture(autouse=True)
def setup_prepayment_page(
    session_client,
    mock_get_details_return_values,
    mock_get_authority_payment_account_by_authority,
    mock_payment_service,
    mocker,
):
    mock_payment_service.create_payment.return_value = TEST_PAYMENT
    mock_get_authority_payment_account_by_authority.return_value = TEST_AUTHORITY_PAYMENT_ACCOUNT


@pytest.fixture
def test_licence_application_prepayment_page_url():
    return reverse("application_uploaded", query={"id": "ApplicationRef1"})


@pytest.fixture
def mock_get_details_return_values(mock_get_details):
    mock_get_details.return_value = (
        TEST_LICENCE_APPLICATION,
        TEST_LICENCE,
        TEST_AUTHORITY,
        TEST_INTERACTION,
        TEST_CUSTOMISATION_FIXED_FEE,
    )
    return mock_get_details


def test_page_has_correct_headings(get_dom_parser, test_licence_application_prepayment_page_url):
    dom = get_dom_parser(test_licence_application_prepayment_page_url)
    heading_text = dom.get_by_test_id("page-heading").get_text()

    assert heading_text == f"{TEST_LICENCE.name} from {TEST_AUTHORITY.full_name}"


def test_page_is_step_3_of_4(get_dom_parser, test_licence_application_prepayment_page_url):
    dom = get_dom_parser(test_licence_application_prepayment_page_url)
    steps_text = dom.get_by_test_id("steps").get_text()

    assert "Step 3 of 4" in steps_text


def test_page_has_correct_fee_amount(get_dom_parser, test_licence_application_prepayment_page_url):
    dom = get_dom_parser(test_licence_application_prepayment_page_url)
    fee_text = dom.get_by_test_id("fee-info").get_text()

    assert "£5.00" in fee_text


def test_page_references_correct_payment_provider(get_dom_parser, test_licence_application_prepayment_page_url):
    dom = get_dom_parser(test_licence_application_prepayment_page_url)
    fee_text = dom.get_by_test_id("fee-info").get_text()

    assert "WorldPay" in fee_text


def test_page_has_button_to_continue_to_provider(get_dom_parser, test_licence_application_prepayment_page_url):
    dom = get_dom_parser(test_licence_application_prepayment_page_url)
    button_text = dom.get_by_test_id("pay-button").get_text()
    assert "Continue to WorldPay website" in button_text
