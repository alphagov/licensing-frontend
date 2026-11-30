import pytest
from common.services.virus_scanner import ScanResult
from conftest import TEST_AUTHORITY, TEST_CUSTOMISATION_NO_FEE, TEST_LICENCE, TEST_UUID
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponseRedirect
from django.urls import reverse

from citizen_frontend.exceptions import LicenceSubmissionError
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


MOCK_PDF_CONTENT = b"%PDF-1.4 fake pdf content"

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
def application_submission_service(mock_s3, mock_s3_client, mock_licence_application_repo, mocker, mock_virus_scanner):
    mocker.patch(
        "citizen_frontend.services.application_submission.VirusScanner.scan_file", return_value=ScanResult.CLEAN
    )
    service = ApplicationSubmission(mock_application)
    service.virus_scanner.scan_file.return_value = ScanResult.CLEAN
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
    mock_redirect = mocker.patch(
        "citizen_frontend.controllers.application_form_controller.redirect",
        return_value=HttpResponseRedirect(reverse("application_uploaded", query={"id": TEST_UUID})),
    )

    expected_application_reference_number = f"{TEST_AUTHORITY.url_slug}-1"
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
