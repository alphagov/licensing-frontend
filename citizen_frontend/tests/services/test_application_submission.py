import json
from copy import deepcopy
from datetime import datetime, timedelta

import pytest
from common.models.licence_application import SupportingDocument
from common.models.shared_models import SupportingDocumentDefinition
from common.services.virus_scanner import ScanResult
from conftest import (
    MOCK_PDF_CONTENT,
    TEST_AUTHORITY,
    TEST_CUSTOMISATION_FIXED_FEE,
    TEST_CUSTOMISATION_NO_FEE,
    TEST_CUSTOMISATION_VARIABLE_FEE,
    TEST_LICENCE,
    TEST_UUID,
)
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from freezegun import freeze_time

from citizen_frontend.exceptions import (
    DocumentStorageError,
    LicenceSubmissionError,
)
from citizen_frontend.services.application_submission import Application, ApplicationSubmission
from citizen_frontend.services.pdf_generation.mock_apto_provider import MockAPTOPdfProvider


def create_test_upload_file():
    return SimpleUploadedFile(name="application.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT)


def create_apto_upload_file():
    return SimpleUploadedFile(
        name="application.pdf",
        content_type="application/pdf",
        content=MockAPTOPdfProvider().flatten_pdf(create_test_upload_file())[0],
    )


@pytest.fixture
def mock_application():
    yield Application(
        email="anemail@example.com",
        files={
            "application_upload": create_test_upload_file(),
            "supporting_document_0": SimpleUploadedFile(
                name="supporting_document_0.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
        },
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_NO_FEE,
        interaction=TEST_LICENCE.licence_interactions[0],
        are_supporting_documents_online=False,
    )


@pytest.fixture
def simple_application_submission(mock_s3, mocker, mock_application, mock_uuid, mock_virus_scanner):
    service = ApplicationSubmission(mock_application)
    mocker.patch.object(service, "licence_application_repository")
    mocker.patch.object(service, "virus_scanner", return_value=mock_virus_scanner)
    yield service


@pytest.fixture
def ni_application_submission(mock_application, mock_uuid, mocker, mock_s3_service, mock_virus_scanner):
    ni_application = deepcopy(mock_application)
    ni_application.authority.countries[0] = "NI"

    service = ApplicationSubmission(ni_application)

    mocker.patch.object(service, "licence_application_repository")
    mocker.patch.object(service, "virus_scanner", return_value=mock_virus_scanner)
    yield service


@pytest.fixture
def variable_customisation_application_submission(mock_application, mock_uuid, mock_s3, mock_virus_scanner, mocker):
    variable_customisation_application = deepcopy(mock_application)
    variable_customisation_application.customisation = TEST_CUSTOMISATION_VARIABLE_FEE
    variable_customisation_application.files.pop("supporting_document_0")

    service = ApplicationSubmission(variable_customisation_application)

    mocker.patch.object(service, "licence_application_repository")
    mocker.patch.object(service, "virus_scanner", return_value=mock_virus_scanner)
    mocker.spy(service.pdf_provider, "flatten_pdf")
    mocker.spy(service, "_get_customisation_fee_pence")
    yield service


def test_submission_of_a_variable_fee_customisation_when_pdf_provider_has_clean_response(
    variable_customisation_application_submission, mock_uuid, mock_s3_client
):
    variable_customisation_application_submission.virus_scanner.scan_file.return_value = ScanResult.CLEAN

    variable_customisation_application_submission.submit()

    assert variable_customisation_application_submission.virus_scanner.scan_file.call_count == 2

    variable_customisation_application_submission.pdf_provider.flatten_pdf.assert_called()
    assert variable_customisation_application_submission.application_data_status.is_data_available
    assert variable_customisation_application_submission.application_data_status.is_processed
    assert variable_customisation_application_submission.application_data_status.process_attempt_count == 1
    assert variable_customisation_application_submission.application_data == json.dumps(
        variable_customisation_application_submission.pdf_provider_response[1]
    )

    file = mock_s3_client.get_object(
        Bucket="test-bucket",
        Key=f"{TEST_UUID}/application.pdf",
    )
    assert file["Body"].read() == variable_customisation_application_submission.pdf_provider_response[0]

    variable_customisation_application_submission._get_customisation_fee_pence.assert_called_once()
    variable_customisation_application_submission.licence_application_repository.create_new_licence_application.assert_called()


def test_submission_of_variable_fee_customisation_when_pdf_provider_has_infected_response(
    variable_customisation_application_submission, mock_uuid, mock_s3_client
):
    variable_customisation_application_submission.virus_scanner.scan_file.side_effect = [
        ScanResult.CLEAN,
        LicenceSubmissionError("Virus found"),
    ]

    variable_customisation_application_submission.submit()

    assert variable_customisation_application_submission.virus_scanner.scan_file.call_count == 2

    variable_customisation_application_submission.pdf_provider.flatten_pdf.assert_called()
    assert not variable_customisation_application_submission.application_data_status.is_data_available
    assert not variable_customisation_application_submission.application_data_status.is_processed
    assert variable_customisation_application_submission.application_data_status.process_attempt_count == 1
    assert variable_customisation_application_submission.application_data == ""

    file = mock_s3_client.get_object(
        Bucket="test-bucket",
        Key=f"{TEST_UUID}/application.pdf",
    )
    assert file["Body"].read() == MOCK_PDF_CONTENT

    variable_customisation_application_submission._get_customisation_fee_pence.assert_called_once()
    variable_customisation_application_submission.licence_application_repository.create_new_licence_application.assert_called()


def test_submission_of_a_variable_fee_customisation_when_no_response_from_pdf_provider(
    variable_customisation_application_submission, mock_uuid, mock_s3_client, mocker
):
    variable_customisation_application_submission.virus_scanner.scan_file.return_value = ScanResult.CLEAN
    mocker.patch.object(variable_customisation_application_submission.pdf_provider, "flatten_pdf", return_value=None)

    variable_customisation_application_submission.submit()

    variable_customisation_application_submission.virus_scanner.scan_file.assert_called_once()

    variable_customisation_application_submission.pdf_provider.flatten_pdf.assert_called()
    assert not variable_customisation_application_submission.application_data_status.is_data_available
    assert not variable_customisation_application_submission.application_data_status.is_processed
    assert variable_customisation_application_submission.application_data_status.process_attempt_count == 1
    assert variable_customisation_application_submission.application_data == ""

    file = mock_s3_client.get_object(
        Bucket="test-bucket",
        Key=f"{TEST_UUID}/application.pdf",
    )
    assert file["Body"].read() == MOCK_PDF_CONTENT
    variable_customisation_application_submission._get_customisation_fee_pence.assert_called_once()
    variable_customisation_application_submission.licence_application_repository.create_new_licence_application.assert_called()


def test_submission_of_a_variable_fee_customisation_throws_error_when_a_virus_is_found(
    variable_customisation_application_submission,
):
    variable_customisation_application_submission.virus_scanner.scan_file.return_value = ScanResult.INFECTED

    with pytest.raises(LicenceSubmissionError) as e:
        variable_customisation_application_submission.submit()
    assert e.value.args[0] == "Virus scanning failed"
    variable_customisation_application_submission.pdf_provider.flatten_pdf.assert_not_called()
    variable_customisation_application_submission._get_customisation_fee_pence.assert_not_called()
    variable_customisation_application_submission.licence_application_repository.create_new_licence_application.assert_not_called()


def test_application_submission_uploads_submitted_documents_to_s3(
    simple_application_submission, mock_uuid, mock_s3_client
):
    simple_application_submission.virus_scanner.scan_file.return_value = ScanResult.CLEAN
    mock_file_upload = create_test_upload_file()

    simple_application_submission._upload_document(mock_file_upload, f"{TEST_UUID}/{mock_file_upload.name}")

    simple_application_submission.virus_scanner.scan_file.assert_called()

    file = mock_s3_client.get_object(
        Bucket="test-bucket",
        Key=f"{TEST_UUID}/{mock_file_upload.name}",
    )
    assert file["Body"].read() == MOCK_PDF_CONTENT


def test_supporting_documents_uploaded_when_present(simple_application_submission, mocker, mock_uuid):
    mocker.patch.object(simple_application_submission, "_upload_document")
    mock_object_creation = mocker.patch.object(
        simple_application_submission, "_create_supporting_document_entry_objects"
    )

    simple_application_submission._upload_supporting_documents()

    simple_application_submission._upload_document.assert_has_calls(
        [
            mocker.call(
                document=simple_application_submission.supporting_document_files["supporting_document_0"],
                path=f"{TEST_UUID}/{simple_application_submission.supporting_document_files['supporting_document_0'].name}",
            )
        ]
    )

    mock_object_creation.assert_called()


def test_supporting_documents_not_uploaded_when_not_in_application(
    mock_s3_service, mocker, mock_uuid, mock_virus_scanner
):
    application = Application(
        email="anemail@example.com",
        files={
            "application_upload": create_test_upload_file(),
        },
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_NO_FEE,
        interaction=TEST_LICENCE.licence_interactions[0],
        are_supporting_documents_online=True,
    )
    service_under_test = ApplicationSubmission(application)
    mocker.patch.object(service_under_test, "virus_scanner", return_value=mock_virus_scanner)
    mocker.patch.object(service_under_test, "_upload_document")

    service_under_test._upload_supporting_documents()

    assert service_under_test.supporting_document_files == {}
    service_under_test._upload_document.assert_not_called()


def test_create_application_document_returns_expected_object(simple_application_submission, mock_uuid):
    mock_file_upload = create_test_upload_file()

    expected_object = SupportingDocument(
        _id=f"{TEST_UUID}/{mock_file_upload.name}",
        file_name=mock_file_upload.name,
        definition=SupportingDocumentDefinition(
            name="Completed form",
            description="Downloaded and filled PDF form",
            is_mandatory=True,
        ),
    )

    actual = simple_application_submission._create_application_document(mock_file_upload)
    assert actual._id == expected_object._id


def test_submit_creates_new_entry_in_licence_applications(simple_application_submission, mock_uuid, mocker):
    simple_application_submission.application.are_supporting_documents_online = True

    supporting_docs = mocker.patch.object(
        simple_application_submission,
        "_create_supporting_document_entry_objects",
        return_value=[
            SupportingDocument(definition=TEST_CUSTOMISATION_NO_FEE.supporting_document_definitions[0]),
            SupportingDocument(definition=TEST_CUSTOMISATION_NO_FEE.supporting_document_definitions[1]),
            SupportingDocument(definition=TEST_CUSTOMISATION_NO_FEE.supporting_document_definitions[2]),
        ],
    )

    expected_application_document = mocker.patch.object(
        simple_application_submission,
        "_create_application_document",
        return_value=SupportingDocument(
            _id=f"{TEST_UUID}/{simple_application_submission.application.files['application_upload'].name}",
            file_name=simple_application_submission.application.files["application_upload"].name,
            definition=SupportingDocumentDefinition(
                name="Completed form",
                description="Downloaded and filled PDF form",
                is_mandatory=True,
            ),
        ),
    )
    simple_application_submission.virus_scanner.scan_file.return_value = ScanResult.CLEAN

    simple_application_submission.submit()

    simple_application_submission.licence_application_repository.create_new_licence_application.assert_called_with(
        application_document=expected_application_document.return_value,
        supporting_documents=supporting_docs.return_value,
        application_submission=simple_application_submission.application,
        expected_processing_date=simple_application_submission.expected_processing_date,
        fee=0,
        application_status=simple_application_submission.application_data_status,
        extracted_application_data=simple_application_submission.application_data,
    )


def test_calculate_expected_processing_date_only_working_days_false(simple_application_submission):
    simple_application_submission.application.customisation.number_of_days_to_process = 20
    simple_application_submission.application.customisation.is_processing_days_working_days = False
    expected_processing_date = datetime.today() + timedelta(days=20)

    actual = simple_application_submission._calculate_expected_processing_date()
    assert actual == expected_processing_date.date()


@freeze_time("2026-11-27")
def test_calculate_expected_processing_date_working_days_true_handles_weekends(simple_application_submission):
    simple_application_submission.application.customisation.number_of_days_to_process = 2
    simple_application_submission.application.customisation.is_processing_days_working_days = True
    simple_application_submission.country = "England"
    expected_processing_date = datetime.fromisoformat("2026-12-01")

    actual = simple_application_submission._calculate_expected_processing_date()

    assert actual == expected_processing_date.date()


@freeze_time("2026-11-08")
def test_calculate_expected_processing_date_5_working_days_sunday_submission_expected_processing_date_is_week_monday(
    simple_application_submission,
):
    simple_application_submission.application.customisation.number_of_days_to_process = 5
    simple_application_submission.application.customisation.is_processing_days_working_days = True
    simple_application_submission.country = "England"

    expected_date = datetime(2026, 11, 16).date()

    actual = simple_application_submission._calculate_expected_processing_date()

    assert actual == expected_date


@freeze_time("2026-12-24")
def test_calculate_expected_processing_days_handles_holidays(simple_application_submission):
    simple_application_submission.application.customisation.number_of_days_to_process = 2
    simple_application_submission.application.customisation.is_processing_days_working_days = True
    simple_application_submission.country = "England"

    expected_date = datetime(2026, 12, 30).date()

    actual = simple_application_submission._calculate_expected_processing_date()
    assert actual == expected_date


@freeze_time("2027-03-16")
@pytest.mark.parametrize(
    "country, expected_date, application_submission_to_test",
    [("England", "2027-03-18", "simple_application_submission"), ("NI", "2027-03-19", "ni_application_submission")],
)
def test_calculate_expected_processing_date_handles_division_holidays(
    request, application_submission_to_test, country, expected_date
):
    application_submission_under_test = request.getfixturevalue(application_submission_to_test)
    application_submission_under_test.application.customisation.number_of_days_to_process = 2
    application_submission_under_test.application.customisation.is_processing_days_working_days = True

    expected_date = datetime.fromisoformat(expected_date).date()

    actual = application_submission_under_test._calculate_expected_processing_date()
    assert actual == expected_date


@pytest.mark.parametrize("error", [DatabaseError, ValidationError])
def test_submit_handles_application_licence_repository_errors(simple_application_submission, error, mocker):
    mocker.patch.object(
        simple_application_submission.licence_application_repository,
        "create_new_licence_application",
        side_effect=error,
    )

    with pytest.raises(LicenceSubmissionError):
        simple_application_submission.submit()


def test_submit_handles_document_storage_errors(simple_application_submission, mocker):
    mocker.patch.object(
        simple_application_submission.document_store,
        "store_file",
        side_effect=DocumentStorageError,
    )

    with pytest.raises(LicenceSubmissionError):
        simple_application_submission.submit()


def test_upload_document_handles_virus_found(simple_application_submission):
    simple_application_submission.virus_scanner.scan_file.return_value = ScanResult.INFECTED

    with pytest.raises(LicenceSubmissionError):
        simple_application_submission._upload_document(
            SimpleUploadedFile(name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT),
            "path",
        )


def test_get_application_fee_pence_free_customisation_returns_0(simple_application_submission):
    assert simple_application_submission._get_customisation_fee_pence() == 0


def test_get_customisation_fee_pence_fixed_fee_customisation_returns_fixed_fee_amount_pence(
    simple_application_submission,
):
    simple_application_submission.application.customisation = TEST_CUSTOMISATION_FIXED_FEE
    assert (
        simple_application_submission._get_customisation_fee_pence()
        == simple_application_submission.application.customisation.fixed_fee_amount.pence
    )


def test_get_customisation_fee_pence_variable_fee_customisation_extracts_fee_amount_pdf_provider_response_present(
    variable_customisation_application_submission,
):
    variable_customisation_application_submission.pdf_provider_response = (
        variable_customisation_application_submission.pdf_provider.flatten_pdf(create_test_upload_file())
    )
    actual = variable_customisation_application_submission._get_customisation_fee_pence()
    assert (
        actual
        == variable_customisation_application_submission.pdf_provider_response[1]["Root"]["CommonSections"][
            "PaymentDetails"
        ]["Payment"]
    )
    assert actual != 0


def test_get_customisation_fee_pence_variable_fee_customisation_returns_0_no_pdf_provider_response(
    variable_customisation_application_submission, mocker
):
    mock_pdf_provider_response = mocker.patch.object(
        variable_customisation_application_submission.pdf_provider, "flatten_pdf"
    )
    mock_pdf_provider_response.return_value = None

    assert variable_customisation_application_submission._get_customisation_fee_pence() == 0
