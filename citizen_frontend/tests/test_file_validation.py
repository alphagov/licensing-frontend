import io
import zipfile

import pytest
from conftest import TEST_CUSTOMISATION_NO_FEE
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from citizen_frontend.forms.file_validation import validate_accepted_mime_type
from citizen_frontend.forms.licence_submission import ApplicationSubmissionForm


@pytest.fixture
def sample_zip_bytes() -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("notes.txt", "hello from memory")
    buffer.seek(0)
    return buffer


def build_ooxml_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for filename, content in entries.items():
            zf.writestr(filename, content)
    return buffer.getvalue()


@pytest.fixture
def valid_docx_bytes() -> bytes:
    return build_ooxml_bytes(
        {
            "[Content_Types].xml": b"<Types></Types>",
            "word/document.xml": b"<w:document></w:document>",
        }
    )


def test_is_accepted_mime_type_returns_true_simple_file_mimetype():
    expected_content = b"%PDF-1.4 fake pdf content"
    test_file = SimpleUploadedFile(name="application.pdf", content_type="application/pdf", content=expected_content)

    assert validate_accepted_mime_type(test_file) is None


def test_is_accepted_mime_type_returns_true_ooxml_file(valid_docx_bytes):
    test_file = SimpleUploadedFile(name="test.docx", content_type="application/octet-stream", content=valid_docx_bytes)
    assert validate_accepted_mime_type(test_file) is None


def test_is_accepted_mime_type_raises_error_zip_file(sample_zip_bytes):
    test_file = SimpleUploadedFile(name="test.zip", content_type="application/zip", content=sample_zip_bytes.read())
    with pytest.raises(ValidationError) as e:
        validate_accepted_mime_type(test_file)
    assert e.value.args[0] == f"File {test_file.name} is not of an accepted file type"


def test_validate_max_file_size_raises_error_file_too_large():
    expected_content = b"%PDF-1.4 fake pdf content"
    test_application = SimpleUploadedFile(
        name="application.pdf", content_type="application/pdf", content=expected_content
    )
    oversized_content = b"a" * ((10 * 1024 * 1024) + 1)
    upload = SimpleUploadedFile(
        name="large_doc.pdf",
        content=oversized_content,
        content_type="application/pdf",
    )

    form = ApplicationSubmissionForm(
        data={"email": "example@email.com", "confirmation_email": "example@email.com", "declaration": "on"},
        files={"supporting_document_0": upload, "application_upload": test_application},
        published_customisation=TEST_CUSTOMISATION_NO_FEE,
    )

    assert not form.is_valid()
    assert "supporting_document_0" in form.errors


def test_form_throws_error_total_file_size_above_max_limit():
    oversized_application_content = b"%PDF-1.4 fake pdf content" + b"a" * ((70 * 1024 * 1024) + 1)
    test_application = SimpleUploadedFile(
        name="application.pdf", content_type="application/pdf", content=oversized_application_content
    )

    supporting_document = SimpleUploadedFile(
        name="large_doc.pdf",
        content=b"%PDF-1.4 fake pdf content",
        content_type="application/pdf",
    )

    form = ApplicationSubmissionForm(
        data={"email": "example@email.com", "confirmation_email": "example@email.com", "declaration": "on"},
        files={"supporting_document_0": supporting_document, "application_upload": test_application},
        published_customisation=TEST_CUSTOMISATION_NO_FEE,
    )

    assert not form.is_valid()
    assert "The total uploaded file size exceeds the maximum limit of 70mb" in form.errors["__all__"]
