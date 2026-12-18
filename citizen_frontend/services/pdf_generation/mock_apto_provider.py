import base64
import json
import os
import re
from abc import ABC, abstractmethod
from io import BytesIO

import requests
from common.models.authority import Authority
from common.models.department import Department
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence, LicenceInteraction
from django.core.files.uploadedfile import SimpleUploadedFile
from requests_toolbelt import MultipartDecoder

from citizen_frontend.exceptions import PDFGenerationGeneralError, PDFProviderUnavailableError


class PdfProvider(ABC):
    @abstractmethod
    def request_pdf_form(self, *args, **kwargs):
        pass

    @abstractmethod
    def flatten_pdf(self, *args, **kwargs):
        pass


class MockAPTOPdfProvider(PdfProvider):
    def request_pdf_form(
        self,
        authority: Authority,
        licence: Licence,
        customisation: Customisation,
        department: Department,
        return_url: str,
        interaction: LicenceInteraction,
    ):
        if authority.name == os.getenv("MOCK_APTO_ERROR_AUTHORITY"):
            raise PDFGenerationGeneralError("Mocking general error with Barnet")

        if authority.name == os.getenv("MOCK_APTO_UNAVAILABLE_AUTHORITY"):
            raise PDFProviderUnavailableError("Mocking PDF Generation unavailable response with York")

        if customisation.is_fee_required and customisation.fee_calculation_instructions:
            return self.create_buffer("citizen_frontend/services/resources/test_forms/temporary-event-notice.pdf")
        else:
            return self.create_buffer("citizen_frontend/services/resources/test_forms/fish_dealers_licence.pdf")

    @staticmethod
    def create_buffer(file_path):
        with open(file_path, "rb") as f:
            buffer = BytesIO(f.read())
            buffer.seek(0)
            return buffer

    def flatten_pdf(self, application: SimpleUploadedFile):

        if application.name == os.getenv("MOCK_APTO_FLATTEN_ERROR_FILE_NAME"):
            return None

        with open(
            "citizen_frontend/services/resources/temporary-event-notice-parsed-pdf.txt", encoding="utf-8"
        ) as response_body:
            body = response_body.read()

        crlf_bytes = re.sub(r"(?<!\r)\n", "\r\n", body).encode("utf-8")
        response = requests.Response()
        response.status_code = 200
        response.headers["content-type"] = "multipart/mixed; boundary=----=_Part_2_1397758962.1386843692736"
        response._content = crlf_bytes

        response_parts = MultipartDecoder.from_response(response)

        json_response = None
        flattened_pdf_data = None

        for part in response_parts.parts:
            content_type = part.headers.get(b"Content-Type")
            if content_type == b"application/pdf":
                encoding = part.headers.get(b"Content-Transfer-Encoding", b"").strip().lower()
                flattened_pdf_data = base64.b64decode(part.content) if encoding == b"base64" else part.content
            if content_type == b"application/json":
                json_response = json.loads(part.content)

        return flattened_pdf_data, json_response
