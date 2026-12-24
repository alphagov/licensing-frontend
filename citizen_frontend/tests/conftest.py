import os
from copy import deepcopy
from datetime import timedelta
from uuid import UUID

import boto3
import bson
import pytest
from bs4 import BeautifulSoup
from bson import ObjectId
from common.enums.countries import Countries
from common.enums.interaction_id_codes import InteractionIdCodes
from common.enums.payment_providers import PaymentProviders
from common.enums.payment_status import PaymentStatuses
from common.enums.virus_check_status import VirusCheckStatus
from common.models.authority import Authority, ContactInformation, LicenceDetail
from common.models.authority_payment_account import AuthorityPaymentAccount
from common.models.department import Department
from common.models.interaction_customisation import Customisation, InteractionCustomisation
from common.models.licence import AdministrativeArea, Licence, LicenceForm, LicenceInteraction
from common.models.licence_application import ApplicationStatus, LicenceApplication, Service, SupportingDocument
from common.models.payment import Payment, PaymentStatus
from common.models.shared_models import PaymentAccount, PaymentAmount, SupportingDocumentDefinition
from common.services.virus_scanner import VirusScanner
from django.urls import reverse
from django.utils import timezone
from django.utils.timezone import now
from moto import mock_aws

import citizen_frontend.repository.interaction_customisation_repository as interaction_customisation_repository
import citizen_frontend.services.licence_lookup_service as licence_lookup_service
from citizen_frontend.api.models.api_responses import (
    AuthorityContactInformation,
    AuthorityInteraction,
    IssuingAuthority,
    LicenceAuthoritiesAndInteractionsResponse,
)
from citizen_frontend.enums.licence_interactions import LicenceInteractions
from citizen_frontend.enums.payment_type import PaymentType
from citizen_frontend.repository.licence_application_repository import CounterRepository, LicenceApplicationRepository
from citizen_frontend.services.document_storage import S3Service

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")
SERVICE_SLUG = "apply-for-a-licence"
TEMP_EVENT_SLUG = "temporary-event-notice"
FOOD_PREMISES_APPLICATION_SLUG = "food-premises-approval-6"
TEST_AUTH_SLUG = "winchester"
TEST_INTERACTION = LicenceInteractions.APPLY
TEST_INTERACTION_SUB_ID = "1"
TEST_INTERACTION_SUB_ID_INT = 2
TEST_INTERACTION_ID = 14
TEST_LICENCE_CODE = "1234-5-6"
TEST_SNAC_CODE = "SNAC"
TEST_UUID = UUID("f47ac10b-58cc-4372-a567-0e02b2c3d479")
TEST_OBJECT_ID = ObjectId("50c8520393867870cb0d775f")
MOCK_PDF_CONTENT = b"%PDF-1.4 fake pdf content"


TEST_TEMP_EVENT_APPLY_URL = (
    f"{SERVICE_SLUG}/{TEMP_EVENT_SLUG}/{TEST_AUTH_SLUG}/{TEST_INTERACTION}-{TEST_INTERACTION_SUB_ID}"
)

TEST_FOOD_PREMISES_APPLY_URL = (
    f"/{SERVICE_SLUG}/{FOOD_PREMISES_APPLICATION_SLUG}/{TEST_AUTH_SLUG}/{TEST_INTERACTION}-{TEST_INTERACTION_SUB_ID}"
)

TEST_TEMP_EVENT_APPLY_FORM_URL = (
    f"/{SERVICE_SLUG}/{TEMP_EVENT_SLUG}/{TEST_AUTH_SLUG}/{TEST_INTERACTION}-{TEST_INTERACTION_SUB_ID}/form"
)

TEST_FOOD_PREMISES_APPLY_FORM_URL = (
    f"/{SERVICE_SLUG}/{FOOD_PREMISES_APPLICATION_SLUG}/"
    f"{TEST_AUTH_SLUG}/{TEST_INTERACTION}-{TEST_INTERACTION_SUB_ID}/form"
)


@pytest.fixture
def mock_uuid(mocker):
    mocker.patch("uuid.uuid4", return_value=TEST_UUID)
    yield TEST_UUID


@pytest.fixture(scope="session", autouse=True)
def django_db_setup():
    pass


@pytest.fixture
def get_dom_parser(client):
    def _get(url=None, html_content=None):
        content = None
        if url:
            res = client.get(url)
            content = res.content
        elif html_content:
            content = html_content
        if not content:
            raise ValueError("No HTML to parse")
        soup = BeautifulSoup(content, "html.parser")
        soup.get_by_test_id = lambda tid: soup.find(attrs={"data-testid": tid})
        return soup

    return _get


@pytest.fixture
def mock_s3_client():
    with mock_aws():
        yield boto3.client("s3", region_name="us-east-1")


@pytest.fixture
def mock_s3(mock_s3_client):
    test_bucket = mock_s3_client.create_bucket(Bucket="test-bucket")
    yield test_bucket


@pytest.fixture
def mock_s3_service(mock_s3_client):
    service = S3Service()
    yield service


@pytest.fixture
def mock_licence_application_repo(mocker):
    mocker.patch.object(CounterRepository, "get_next_count", return_value=1)
    repo = LicenceApplicationRepository()
    mocker.patch.object(repo.model.objects, "get")
    mocker.patch.object(repo.model, "save")
    mocker.patch.object(repo.model, "full_clean")
    mocker.patch.object(repo, "counter_repo")
    yield repo


@pytest.fixture
def test_introduction_page_url():
    def _url(**overrides) -> str:
        defaults = {
            "licence_slug": TEST_LICENCE.url_slug,
            "authority_slug": TEST_AUTHORITY.url_slug,
            "interaction_id": "apply",
            "interaction_sub_id": TEST_LICENCE.licence_interactions[0].interaction_sub_id,
        }

        merged_kwargs = {**defaults, **overrides}
        return reverse("begin_application_steps", kwargs=merged_kwargs)

    return _url


@pytest.fixture
def mock_interaction_customisation_get(mocker):
    mock_get = mocker.patch.object(InteractionCustomisation.objects, "get")
    yield mock_get


@pytest.fixture
def mock_find_interaction_customisation(mocker):
    mock_find_interaction_customisation = mocker.patch.object(
        interaction_customisation_repository, "find_interaction_customisation"
    )
    yield mock_find_interaction_customisation


@pytest.fixture
def mock_get_licence(mocker):
    mock_get = mocker.patch.object(Licence.objects, "get")
    yield mock_get


@pytest.fixture
def mock_authority_repository(mocker):
    return mocker.patch.object(licence_lookup_service, "authority_repository", autospec=True)


@pytest.fixture
def mock_licence_repository(mocker):
    return mocker.patch.object(licence_lookup_service, "licence_repository", autospec=True)


TEST_LICENCE_DETAIL = LicenceDetail(
    licence_code=TEST_LICENCE_CODE,
    offered_by_authority=True,
    using_gov_uk=True,
    authority_url="https://test-authority.com",
)


TEST_AUTHORITY = Authority(
    _id=TEST_OBJECT_ID,
    name="Test Authority",
    url_slug="test-authority",
    full_name="Test Authority Full Name",
    agency_id=1,
    countries=[Countries.ENGLAND, Countries.WALES],
    licence_details=[TEST_LICENCE_DETAIL],
    authority_url="https://test-authority.com",
    contact_details=ContactInformation(
        line_one="A building",
        line_two="A street",
        line_three="A line three",
        city="London",
        phone_number="01234 567 890",
        post_code="a12 21a",
        email="anauthorityemail@gov.uk",
    ),
)

TEST_LICENCE_INTERACTION = LicenceInteraction(
    interaction_id=0,
    interaction_sub_id=1,
    licence_interaction_name="Application for a Test Licence",
    form=LicenceForm(
        name="Test Licence Form",
        sub_form=1,
        form_ref_number="123000000",
        file_name="EAF_123000000_LA_TEST",
        file_size=185000,
        form_version=2,
    ),
    sub_forms=[],
    supporting_documents=[SupportingDocumentDefinition(name="test_supportingDocument", is_mandatory=True)],
    fee=PaymentAmount(pence=2100),
    fee_calculation_instructions=[],
    tacit_consent="required",
)

TEST_LICENCE = Licence(
    _id=TEST_OBJECT_ID,
    name="Test Licence",
    licence_code=TEST_LICENCE_CODE,
    legislation_name=["Licensing Act 2003"],
    url_slug="test-licence",
    local_government_service_list_id=1234,
    administrative_area=AdministrativeArea(
        code="5", name=f"{Countries.ENGLAND},{Countries.WALES}", countries=[Countries.ENGLAND, Countries.WALES]
    ),
    is_offered_by_county=False,
    licence_interactions=[
        LicenceInteraction(
            interaction_id=InteractionIdCodes.APPLY.value,
            interaction_sub_id=1,
            licence_interaction_name="Application for a Test Licence",
            form=LicenceForm(
                name="Test Licence Form 1",
                sub_form=1,
                form_ref_number="123000000",
                file_name="EAF_123000000_LA_TEST_1",
                file_size=185000,
                form_version=2,
            ),
            sub_forms=[],
            supporting_documents=[],
            fee=PaymentAmount(pence=2100),
            fee_calculation_instructions=[],
            tacit_consent="required",
        ),
        LicenceInteraction(
            interaction_id=InteractionIdCodes.APPLY.value,
            interaction_sub_id=2,
            licence_interaction_name="Application for a Test Licence",
            form=LicenceForm(
                name="Test Licence Form 2",
                sub_form=1,
                form_ref_number="123400000",
                file_name="EAF_123000000_LA_TEST_2",
                file_size=185000,
                form_version=2,
            ),
            sub_forms=[],
            supporting_documents=[],
            fee=PaymentAmount(pence=2100),
            fee_calculation_instructions=[],
            tacit_consent="required",
        ),
        LicenceInteraction(
            interaction_id=InteractionIdCodes.RENEW.value,
            interaction_sub_id=1,
            licence_interaction_name="Renewal for a Test Licence",
            form=LicenceForm(
                name="Test Licence Form 3",
                sub_form=1,
                form_ref_number="123450000",
                file_name="EAF_123000000_LR_TEST",
                file_size=185000,
                form_version=2,
            ),
            sub_forms=[],
            supporting_documents=[],
            fee=PaymentAmount(pence=2100),
            fee_calculation_instructions=[],
            tacit_consent="required",
        ),
    ],
)

TEST_PAYMENT_ACCOUNT = PaymentAccount(
    name="Test Payment Account",
    provider_specific_code_A="CODE_A",
    provider_specific_code_B="CODE_B",
    provider_specific_code_C="CODE_C",
    provider_specific_code_D="CODE_D",
    account_id=TEST_OBJECT_ID,
)

TEST_CUSTOMISATION_VARIABLE_FEE = Customisation(
    is_postal_allowed=False,
    number_of_days_to_process=30,
    is_processing_days_working_days=True,
    has_tacit_consent=False,
    created_at=timezone.now(),
    is_fee_required=True,
    fee_calculation_instructions=["fee calculation 1", "fee calculation 2"],
    legislation_name="test-legislation",
    introduction_text="test-introduction",
    declarations=["test-declaration1", "test-declaration2"],
    department=bson.ObjectId(),
    supporting_document_definitions=[SupportingDocumentDefinition(name="test", is_mandatory=True)],
)

TEST_CUSTOMISATION_FIXED_FEE = Customisation(
    is_postal_allowed=False,
    number_of_days_to_process=30,
    is_processing_days_working_days=True,
    has_tacit_consent=False,
    created_at=timezone.now(),
    is_fee_required=True,
    fixed_fee_amount=PaymentAmount(pence=500),
    payment_account=TEST_PAYMENT_ACCOUNT.name,
    legislation_name="test-legislation",
    introduction_text="test-introduction",
    declarations=["test-declaration1", "test-declaration2"],
    department=TEST_OBJECT_ID,
    information_url="https://test-information.com",
    guidance_url="https://test-guidance.com",
    supporting_document_definitions=[
        SupportingDocumentDefinition(name="test", is_mandatory=True),
        SupportingDocumentDefinition(name="test2", is_mandatory=False),
        SupportingDocumentDefinition(name="test3", is_mandatory=False),
    ],
)


TEST_CUSTOMISATION_NO_FEE = Customisation(
    is_postal_allowed=False,
    number_of_days_to_process=30,
    is_processing_days_working_days=True,
    has_tacit_consent=False,
    created_at=timezone.now(),
    is_fee_required=False,
    legislation_name="test-legislation",
    introduction_text="test-introduction",
    declarations=["test-declaration1", "test-declaration2"],
    department=bson.ObjectId(),
    information_url="https://test-information.com",
    guidance_url="https://test-guidance.com",
    supporting_document_definitions=[
        SupportingDocumentDefinition(name="test", description="test-def", is_mandatory=True),
        SupportingDocumentDefinition(name="test2", description="test-def2", is_mandatory=False),
        SupportingDocumentDefinition(name="test3", description="test-def3", is_mandatory=False),
    ],
    fixed_fee_amount=PaymentAmount(pence=0),
)


TEST_AUTHORITY_INTERACTION = AuthorityInteraction(
    url="http://127.0.0.1:8000/apply-for-a-licence/test-licence/test-authority/apply-1",
    uses_licensify=TEST_AUTHORITY.licence_details[0].using_gov_uk,
    uses_authority_url=False,
    description=TEST_LICENCE.licence_interactions[0].licence_interaction_name,
    payment=PaymentType.FIXED_FEE.value,
    payment_amount=TEST_CUSTOMISATION_FIXED_FEE.fixed_fee_amount.format_to_string_in_pounds,
    introduction_text=TEST_CUSTOMISATION_FIXED_FEE.introduction_text,
)


TEST_ISSUING_AUTHORITY = IssuingAuthority(
    authority_name=TEST_AUTHORITY.full_name,
    authority_slug=TEST_AUTHORITY.url_slug,
    authority_contact=AuthorityContactInformation(
        website=TEST_AUTHORITY.authority_url,
        email=TEST_AUTHORITY.contact_details.email,
        phone=TEST_AUTHORITY.contact_details.phone_number,
        address="A building\nA street\nA line three\nLondon\na12 21a",
    ),
    authority_interactions={LicenceInteractions.APPLY: [TEST_AUTHORITY_INTERACTION]},
)


TEST_LICENCE_AUTH_AND_INTERACTION_RESPONSE = LicenceAuthoritiesAndInteractionsResponse(
    is_offered_by_county=True,
    is_location_specific=True,
    geographical_availability=[Countries.ENGLAND],
    issuing_authorities=[
        IssuingAuthority(
            authority_name="Test Authority",
            authority_slug="test-authority",
            authority_contact=AuthorityContactInformation(
                website="https://test-authority.com",
                email="test@test-authority.com",
                phone="12345667801",
                address="Test Address",
            ),
            authority_interactions={
                "apply": [
                    AuthorityInteraction(
                        url="https://test-authority.com",
                        uses_authority_url=True,
                        uses_licensify=True,
                        description="Test description",
                        payment="Test payment",
                        introduction_text="Test introduction text",
                        payment_amount="optional",
                    )
                ]
            },
        )
    ],
)

TEST_DEPARTMENT = Department(
    authority_slug=TEST_AUTHORITY.url_slug,
    name="Test Department",
    helpline_phone_number=TEST_AUTHORITY.contact_details.phone_number,
    helpline_email_address=TEST_AUTHORITY.contact_details.email,
    address_line_1=TEST_AUTHORITY.contact_details.line_one,
    address_line_2=TEST_AUTHORITY.contact_details.line_two,
    address_line_3=TEST_AUTHORITY.contact_details.line_three,
    address_line_4=TEST_AUTHORITY.contact_details.city,
    postcode=TEST_AUTHORITY.contact_details.post_code,
    notification_email_address="notify@email.com",
    default_privacy_notice_url="test-privacy-notice-url",
)

TEST_LICENCE_APPLICATION = LicenceApplication(
    _id=TEST_OBJECT_ID,
    applicant_email="test@email.com",
    authority=TEST_AUTHORITY.url_slug,
    licence=TEST_LICENCE.url_slug,
    has_supporting_documents_online=True,
    application_pdf=SupportingDocument(
        definition=SupportingDocumentDefinition(), _id=ObjectId(), virus_check_status=VirusCheckStatus.CLEAN.value
    ),
    service=Service(
        licence_code=TEST_LICENCE.licence_code,
        interaction_id=InteractionIdCodes.APPLY.value,
        interaction_sub_id=0,
    ),
    application_date=now(),
    application_status=ApplicationStatus(
        is_data_available=False, is_being_processed=False, collected_by_authority=False
    ),
    extracted_application_data="test data",
    application_reference_number="test application reference number",
    authority_application_reference="test application reference",
    expected_processing_date=now() + timedelta(days=7),
    has_tacit_consent=True,
    required_payment_amount=PaymentAmount(pence=500),
    is_fee_required=False,
    has_variable_fee=False,
    payment_reference_id="test payment reference id",
    application_form_metadata="test form metadata",
    collected_by="test@authority.com",
    under_process_by="test@authority.com",
)

TEST_PAYMENT = Payment(
    payment_account_id="test account id",
    payment_provider="WorldPay",
    application_reference="test application reference",
    amount=PaymentAmount(pence=500),
    payment_status=PaymentStatus(status=PaymentStatuses.COMPLETED),
    transaction_id="test transaction id",
    callback_url="https://example.com",
    request_url="https://example.com",
)


TEST_AUTHORITY_PAYMENT_ACCOUNT = AuthorityPaymentAccount(
    authority_url_slug_id=TEST_AUTHORITY.url_slug,
    payment_provider=PaymentProviders.WORLDPAY.value,
    accounts=[TEST_PAYMENT_ACCOUNT],
)


@pytest.fixture
def mock_lookup_service(mocker):
    mock_look_up_service = mocker.patch("citizen_frontend.api.find_a_licence_integration.licence_lookup_service")
    yield mock_look_up_service


@pytest.fixture
def mock_get_licence_interaction_context(mocker):
    mock_get_context = mocker.patch.object(
        licence_lookup_service,
        "get_licence_interaction_context",
        autospec=True,
    )
    mock_get_context.return_value = (
        deepcopy(TEST_LICENCE),
        deepcopy(TEST_AUTHORITY),
        deepcopy(TEST_LICENCE_INTERACTION),
        deepcopy(TEST_LICENCE_DETAIL),
    )
    return mock_get_context


@pytest.fixture
def mock_find_published_customisation_with_fixed_fee(mocker):
    mock_find_published_customisation_with_fixed_fee = mocker.patch.object(
        interaction_customisation_repository,
        "find_published_customisation",
        autospec=True,
    )
    mock_find_published_customisation_with_fixed_fee.return_value = deepcopy(TEST_CUSTOMISATION_FIXED_FEE)
    return mock_find_published_customisation_with_fixed_fee


@pytest.fixture
def mock_find_published_customisation_with_no_fee(mocker):
    mock_find_published_customisation_with_no_fee = mocker.patch.object(
        interaction_customisation_repository,
        "find_published_customisation",
        autospec=True,
    )
    mock_find_published_customisation_with_no_fee.return_value = deepcopy(TEST_CUSTOMISATION_NO_FEE)
    return mock_find_published_customisation_with_no_fee


@pytest.fixture
def mock_find_published_customisation_returns_none(mocker):
    mock_find_published_customisation = mocker.patch.object(
        interaction_customisation_repository,
        "find_published_customisation",
        autospec=True,
    )
    mock_find_published_customisation.return_value = None


@pytest.fixture
def mock_get_details(mocker):
    yield mocker.patch("citizen_frontend.controllers.application_uploaded.get_details")


@pytest.fixture
def mock_create_payment(mocker):
    yield mocker.patch(
        "citizen_frontend.controllers.application_uploaded.PaymentService.create_payment", return_value=TEST_PAYMENT
    )


@pytest.fixture
def session_client(client, settings):
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    session = client.session
    session["applicationReferenceNumbers"] = ["ApplicationRef1", "ApplicationRef2", "ApplicationRef3"]
    session.save()
    return client


@pytest.fixture
def mock_virus_scanner(mocker):
    mock_connection = mocker.patch("clamd.ClamdNetworkSocket")
    scanner = VirusScanner()
    mocker.patch.object(scanner, "connection", return_value=mock_connection)
    mocker.patch.object(scanner, "is_available", return_value=True)
    yield scanner


@pytest.fixture
def mock_get_authority_payment_account_by_authority(mocker):
    yield mocker.patch.object(AuthorityPaymentAccount, "get_authority_payment_account_by_authority")
