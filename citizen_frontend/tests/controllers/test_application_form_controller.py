from copy import deepcopy

import pytest
from common.models.licence_application import LicenceApplication
from common.services.virus_scanner import ScanResult, VirusScanner
from conftest import (
    MOCK_PDF_CONTENT,
    TEST_AUTHORITY,
    TEST_CUSTOMISATION_NO_FEE,
    TEST_LICENCE,
    TEST_LICENCE_APPLICATION,
    TEST_UUID,
)
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponseRedirect
from django.urls import reverse

from citizen_frontend.exceptions import DocumentStorageError, LicenceSubmissionError
from citizen_frontend.services.application_submission import Application, ApplicationSubmission


@pytest.fixture
def submit_url_path():
    def _url(**overrides) -> str:
        defaults = {
            "licence_slug": TEST_LICENCE.url_slug,
            "authority_slug": TEST_AUTHORITY.url_slug,
            "interaction_id": "apply",
            "interaction_sub_id": TEST_LICENCE.licence_interactions[0].interaction_sub_id,
        }

        merged_kwargs = {**defaults, **overrides}
        return reverse("submit", kwargs=merged_kwargs)

    return _url


VALID_FORM_SUBMISSION = {
    "email": "anemail@example.com",
    "confirmation_email": "anemail@example.com",
    "application_upload": SimpleUploadedFile(
        name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
    ),
    "supporting_document_0": SimpleUploadedFile(
        name="supporting_document_0.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
    ),
    "declaration": "on",
}

mock_application = Application(
    email=VALID_FORM_SUBMISSION["email"],
    files={
        "application_upload": VALID_FORM_SUBMISSION["application_upload"],
        "supporting_document_0": VALID_FORM_SUBMISSION["supporting_document_0"],
    },
    licence=TEST_LICENCE,
    authority=TEST_AUTHORITY,
    customisation=TEST_CUSTOMISATION_NO_FEE,
    interaction=TEST_LICENCE.licence_interactions[0],
    are_supporting_documents_online=False,
)


@pytest.fixture
def mock_scanner(mocker):
    scanner = mocker.MagicMock(spec=VirusScanner)
    scanner.is_available = True
    scanner.ping.return_value = True
    scanner.scan_file.return_value = ScanResult.CLEAN
    mocker.patch("citizen_frontend.services.application_submission.VirusScanner", return_value=scanner)
    yield scanner


@pytest.fixture
def application_submission_service(mock_s3, mock_s3_client, mocker, mock_scanner):
    mock_licence_application = LicenceApplication
    mocker.patch.object(mock_licence_application, "_get_next_count", return_value=1)
    mocker.patch.object(
        mock_licence_application, "create_new_licence_application", return_value=TEST_LICENCE_APPLICATION
    )

    service = ApplicationSubmission(mock_application)
    mocker.patch.object(service, "licence_application_repository", mock_licence_application)
    yield service


@pytest.fixture
def session_client(client, settings):
    settings.SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    return client


def test_application_form_submission_happy_path(
    session_client,
    mocker,
    mock_get_licence_interaction_context,
    mock_find_published_customisation_with_no_fee,
    submit_url_path,
    application_submission_service,
):

    expected_application_reference_number = f"{TEST_AUTHORITY.url_slug}-1"
    mock_redirect = mocker.patch(
        "citizen_frontend.controllers.application_form_controller.redirect",
        return_value=HttpResponseRedirect(
            reverse("application_uploaded", query={"id": expected_application_reference_number})
        ),
    )

    mocker.patch(
        "citizen_frontend.controllers.application_form_controller.ApplicationSubmission.submit",
    ).return_value = expected_application_reference_number

    expected_redirect_url = reverse("application_uploaded", query={"id": expected_application_reference_number})

    session_client.post(
        submit_url_path(),
        data={
            "email": "anemail@example.com",
            "confirmation_email": "anemail@example.com",
            "application_upload": SimpleUploadedFile(
                name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "supporting_document_0": SimpleUploadedFile(
                name="supporting_document_0.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "supporting_document_1": SimpleUploadedFile(
                name="supporting_document_1.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "supporting_document_2": SimpleUploadedFile(
                name="supporting_document_1.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "declaration": "on",
        },
    )

    assert expected_application_reference_number in session_client.session["applicationReferenceNumbers"]
    mock_redirect.assert_called_with(expected_redirect_url)


def test_licence_application_form_submission_throws_500_response_on_error(
    session_client,
    mocker,
    submit_url_path,
    mock_get_licence_interaction_context,
    mock_find_published_customisation_with_no_fee,
    application_submission_service,
):
    mock_call = mocker.patch("citizen_frontend.controllers.application_form_controller.ApplicationSubmission.submit")
    mock_call.side_effect = LicenceSubmissionError("Failed to upload document")

    response = session_client.post(
        submit_url_path(),
        data={
            "email": "anemail@example.com",
            "confirmation_email": "anemail@example.com",
            "application_upload": SimpleUploadedFile(
                name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "supporting_document_0": SimpleUploadedFile(
                name="supporting_document_0.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "declaration": "on",
            "will_submit_by_post": "off",
        },
    )

    assert response.status_code == 500


def test_submit_uploads_application_documents_to_s3_when_postal_is_not_allowed(
    application_submission_service,
    mock_get_licence_interaction_context,
    mock_find_published_customisation_with_no_fee,
    submit_url_path,
    mock_uuid,
    session_client,
):
    session_client.post(submit_url_path(), data=VALID_FORM_SUBMISSION)

    application_form = application_submission_service.document_store.get_file(key=f"{TEST_UUID}/application_upload.pdf")
    supporting_document = application_submission_service.document_store.get_file(
        key=f"{TEST_UUID}/supporting_document_0.pdf"
    )

    assert application_form.read() == MOCK_PDF_CONTENT
    assert supporting_document.read() == MOCK_PDF_CONTENT


def test_submit_does_not_upload_supporting_documents_to_s3_when_postal_is_allowed_will_post_checked_mandatory_document(
    application_submission_service,
    mock_uuid,
    session_client,
    mock_get_licence_interaction_context,
    mock_find_published_customisation_with_no_fee,
    submit_url_path,
):
    postal_allowed_free_customisation = deepcopy(TEST_CUSTOMISATION_NO_FEE)
    postal_allowed_free_customisation.is_postal_allowed = True

    mock_find_published_customisation_with_no_fee.return_value = postal_allowed_free_customisation

    session_client.post(
        submit_url_path(),
        data={
            "email": "anemail@example.com",
            "confirmation_email": "anemail@example.com",
            "application_upload": SimpleUploadedFile(
                name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "declaration": "on",
            "will_submit_by_post": "on",
        },
    )

    application_form = application_submission_service.document_store.get_file(key=f"{TEST_UUID}/application_upload.pdf")

    assert application_form.read() == MOCK_PDF_CONTENT

    # Raise error because object does not exist.
    with pytest.raises(DocumentStorageError) as e:
        application_submission_service.document_store.get_file(key=f"{TEST_UUID}/supporting_document_0.pdf")

    assert e.value.args[0] == "Failed to get file from S3."


def test_submit_uploads_supporting_documents_to_s3_when_postal_is_allowed_will_post_not_checked_mandatory_document(
    application_submission_service,
    mock_uuid,
    session_client,
    mock_get_licence_interaction_context,
    mock_find_published_customisation_with_no_fee,
    submit_url_path,
):
    postal_allowed_free_customisation = deepcopy(TEST_CUSTOMISATION_NO_FEE)
    postal_allowed_free_customisation.is_postal_allowed = True

    session_client.post(
        submit_url_path(),
        data={
            "email": "anemail@example.com",
            "confirmation_email": "anemail@example.com",
            "application_upload": SimpleUploadedFile(
                name="application_upload.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "supporting_document_0": SimpleUploadedFile(
                name="supporting_document_0.pdf", content_type="application/pdf", content=MOCK_PDF_CONTENT
            ),
            "declaration": "on",
            "will_submit_by_post": "off",
        },
    )

    application_form = application_submission_service.document_store.get_file(key=f"{TEST_UUID}/application_upload.pdf")
    supporting_document = application_submission_service.document_store.get_file(
        key=f"{TEST_UUID}/supporting_document_0.pdf"
    )

    assert application_form.read() == MOCK_PDF_CONTENT
    assert supporting_document.read() == MOCK_PDF_CONTENT
