import zipfile

import magic
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

OFFICE_CONTENT_TO_MIME = {
    "word/document.xml": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "ppt/presentation.xml": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xl/workbook.xml": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

accepted_mime_types = [
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "text/plain",
    "text/rtf",
    "application/rtf",
    "application/msexcel",
    "application/mspowerpoint",
    "application/msword",
    "application/vnd.ms-powerpoint",
    "application/vnd.ms-excel",
    "application/vnd.ms-word",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
]


def validate_accepted_mime_type(upload_file: SimpleUploadedFile) -> None:
    upload_file.seek(0)

    if zipfile.is_zipfile(upload_file):
        detected_mime_type = detect_ooxml(upload_file)
    else:
        sample = upload_file.read(4096)
        detected_mime_type = magic.from_buffer(sample, mime=True)

    if detected_mime_type not in accepted_mime_types:
        raise ValidationError(f"File {upload_file.name} is not of an accepted file type")
    upload_file.seek(0)


def validate_file_is_pdf(uploaded_file: SimpleUploadedFile) -> None:
    uploaded_file.seek(0)

    sample = uploaded_file.read(4096)
    detected_mime_type = magic.from_buffer(sample, mime=True)

    if detected_mime_type != "application/pdf":
        raise ValidationError(f"File {uploaded_file.name} is not of a PDF file.")
    uploaded_file.seek(0)


def detect_ooxml(uploaded_file):
    with zipfile.ZipFile(uploaded_file, "r") as zf:
        entries = set(zf.namelist())
        for key, value in OFFICE_CONTENT_TO_MIME.items():
            if key in entries:
                return value
        raise ValidationError(f"File {uploaded_file.name} is not of an accepted file type")


#     Current app has max_mb in both a config and hardcoded
def validate_max_file_size(max_mb):
    max_bytes = max_mb * 1024 * 1024

    def validator(uploaded_file):
        if uploaded_file.size > max_bytes:
            raise ValidationError(f"File must be {max_mb} MB or smaller.")

    return validator
