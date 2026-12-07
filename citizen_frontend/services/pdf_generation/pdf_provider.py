import base64
import io
import json
import logging
import os
import re
from abc import ABC, abstractmethod
from enum import StrEnum
from io import BytesIO

import requests
from common.models.authority import Authority
from common.models.department import Department
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence, LicenceInteraction
from django.template.loader import render_to_string
from requests import HTTPError
from requests.adapters import HTTPAdapter
from requests_toolbelt import MultipartDecoder, MultipartEncoder

from citizen_frontend.exceptions import PDFFlattenError, PDFGenerationGeneralError, PDFProviderUnavailableError
from citizen_frontend.repository.base_repo import SettingsRepo

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class AptoStatuses(StrEnum):
    AVAILABLE = "available"
    DOWNLOAD_ONLY = "onlyForDownload"
    NOT_AVAILABLE = "notAvailable"


class PdfProvider(ABC):
    @abstractmethod
    def request_pdf_form(self, *args, **kwargs):
        pass

    @abstractmethod
    def flatten_pdf(self, *args, **kwargs):
        pass


class APTOPdfProvider(PdfProvider):
    def __init__(self):
        self.settings_repo = SettingsRepo()
        self.host = os.getenv("APTO_REQUEST_BASE_URL")
        self.session = self.configure_apto_session()
        self.boundary = "-----{}}AAA{{}-----"

    def request_pdf_form(
        self,
        authority: Authority,
        licence: Licence,
        customisation: Customisation,
        department: Department,
        return_url: str,
        interaction: LicenceInteraction,
    ):
        try:
            if not self.is_pdf_form_available_for_download():
                raise PDFProviderUnavailableError("PDF Generation not available")

            xml_bytes = self.create_xml_request(
                licence, authority, customisation, department, interaction, return_url
            ).encode("utf-8")

            byte_stream = BytesIO(xml_bytes)

            multi_part = MultipartEncoder(
                fields={"AttachedData": ("customisationFile.xml", byte_stream, "text/xml")},
                boundary=self.boundary,
            )

            response = self.session.post(
                url=f"{self.host}/Licence/{interaction.form.form_ref_number}",
                data=multi_part,
                timeout=(float(os.getenv("APTO_CONNECTION_TIMEOUT", 3.05)), int(os.getenv("APTO_SOCKET_TIMEOUT", 3))),
                headers={"Content-Type": "text/xml"},
            )

            response.raise_for_status()

            return response.content
        except HTTPError as e:
            logger.error(e)
            raise PDFGenerationGeneralError(f"Received error from APTO: {e}") from e

    def flatten_pdf(self, application_bytes):
        try:
            if not self.is_available_to_process_pdf_form():
                # TODO should this be a warning...?
                logger.error("APTO status is not available to process pdf.")
                return None

            multi_part = MultipartEncoder(
                fields={"file": ("application.pdf", application_bytes.read(), "application/pdf")},
                boundary=self.boundary,
            )

            response = self.session.post(
                url=f"{self.host}/ProcessForm.json",
                data=multi_part,
                timeout=(float(os.getenv("APTO_CONNECTION_TIMEOUT", 3.05)), int(os.getenv("APTO_SOCKET_TIMEOUT", 3))),
                headers={"Content-Type": "application/pdf"},
            )

            # TODO a non 200 response does not throw error...
            #  logged as warnings => left for the periodic jobs to pick up
            response.raise_for_status()

            return self.parse_flattened_pdf_response(response)
        except HTTPError as e:
            # TODO this may need to be a warning, and broken down by status code.
            logger.error(e)
            return None
        except PDFFlattenError as e:
            # TODO should this be a warning..?
            logger.error(e)
            return None

    @staticmethod
    def parse_flattened_pdf_response(response) -> tuple[io.BytesIO, dict] | None:
        try:
            response_parts = MultipartDecoder.from_response(response)

            json_response = None
            flattened_pdf_data = None

            for part in response_parts.parts:
                content_type = part.headers.get(b"Content-Type")
                if content_type == b"application/pdf":
                    # It's assumed that this part is base64 encoded following the current scala application.
                    encoding = part.headers.get(b"Content-Transfer-Encoding", b"").strip().lower()
                    flattened_pdf_data = base64.b64decode(part.content) if encoding == b"base64" else part.content
                if content_type == b"application/json":
                    json_response = json.loads(part.content)
            #       fee = json_response["CommonSections"]["PaymentDetails"]["Payment"]

        except Exception as e:
            logger.error(e)
            raise PDFFlattenError("Failed to parse APTO response.") from e

        if not flattened_pdf_data or not json_response:
            raise PDFFlattenError("APTO response does not contain expected body.")
        # TODO should we wrap flattened_pdf_data in a bytesIO object...?
        return io.BytesIO(flattened_pdf_data), json_response

    def is_pdf_form_available_for_download(self) -> bool:
        logger.info("Checking APTO status to download PDF form")
        status = self.settings_repo.get_setting(key="aptoStatus")
        return status == AptoStatuses.AVAILABLE or status == AptoStatuses.DOWNLOAD_ONLY

    def is_available_to_process_pdf_form(self) -> bool:
        logger.info("Checking APTO status to process PDF form")
        status = self.settings_repo.get_setting(key="aptoStatus")
        return status == AptoStatuses.AVAILABLE

    @staticmethod
    def configure_apto_session():
        logger.info("Configuring request session for APTO request")
        session = requests.Session()

        adapter = HTTPAdapter(
            pool_connections=1,
            pool_maxsize=int(os.getenv("APTO_MAX_CONNECTIONS_PER_ROUTE", 16)),
            pool_block=True,
        )
        #   pool_block=True limits concurrency, but it waits forever.
        #   Scala would give up after 2 seconds. If that matters,
        #   wrap the call in a threading.BoundedSemaphore(16) and use acquire(timeout=2.0).
        #   Return Error if it times out.

        session.mount("https://", adapter)
        return session

    @staticmethod
    def create_xml_request(
        licence: Licence,
        authority: Authority,
        customisation: Customisation,
        department: Department,
        interaction: LicenceInteraction,
        return_url: str,
    ):
        logger.info("Creating XML string for APTO request")

        modified_declarations = (
            [declaration.replace("&pound;", "\u00a3") for declaration in customisation.declarations]
            if customisation.declarations
            else None
        )
        modified_calculations = (
            [calculation.replace("&pound;", "\u00a3") for calculation in customisation.fee_calculation_instructions]
            if customisation.fee_calculation_instructions
            else None
        )

        fee_amount = (
            customisation.fixed_fee_amount.format_to_string_in_pounds
            if customisation.is_fee_required and customisation.fixed_fee_amount
            else "0"
        )

        context = {
            "return_url": return_url,
            "authority": authority,
            "department": department,
            "interaction": interaction,
            "licence": licence,
            "customisation": customisation,
            "fixed_fee_amount": fee_amount,
            "modified_declarations": modified_declarations,
            "modified_calculations": modified_calculations,
        }
        return render_to_string("citizen_frontend/pdf_generation/apto_template.xml", context)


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
        if authority.name == "Barnet":
            raise PDFGenerationGeneralError("Mocking general error with Barnet")

        if authority.name == "York":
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

    def flatten_pdf(self):
        with open(
            "citizen_frontend/tests/resources/temporary-event-notice-parsed-pdf.txt", encoding="utf-8"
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


def get_pdf_provider():
    return (
        MockAPTOPdfProvider() if os.getenv("IS_PRODUCTION", "true").lower() not in ["true", "1"] else APTOPdfProvider()
    )
