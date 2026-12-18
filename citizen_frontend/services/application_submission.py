import datetime
import json
import logging
import uuid
from dataclasses import dataclass
from io import BytesIO

from common.enums.countries import Countries
from common.models.authority import Authority
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence, LicenceInteraction
from common.models.licence_application import ApplicationStatus, SupportingDocument
from common.models.shared_models import SupportingDocumentDefinition
from common.services.virus_scanner import ScanResult, VirusScanner
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from govuk_bank_holidays.bank_holidays import BankHolidays

from citizen_frontend.exceptions import (
    DataIntegrityError,
    DocumentDBError,
    DocumentStorageError,
    LicenceSubmissionError,
)
from citizen_frontend.repository.licence_application_repository import LicenceApplicationRepository
from citizen_frontend.services.document_storage import S3Service
from citizen_frontend.services.pdf_generation.apto_pdf_provider import get_pdf_provider

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@dataclass
class Application:
    files: dict[str, SimpleUploadedFile]
    email: str
    authority: Authority
    licence: Licence
    customisation: Customisation
    interaction: LicenceInteraction
    are_supporting_documents_online: bool


class ApplicationSubmission:
    def __init__(self, application):
        self.application = application
        self.upload_id = str(uuid.uuid4())
        self.supporting_document_files = {
            key: file for key, file in self.application.files.items() if key.startswith("supporting_document_")
        }
        self.divisions = {
            Countries.ENGLAND.value: "england-and-wales",
            Countries.NORTHERN_IRELAND.value: "northern-ireland",
            Countries.WALES.value: "england-and-wales",
            Countries.SCOTLAND.value: "scotland",
        }
        self.country = (
            self.application.authority.countries[0] if self.application.authority.countries else Countries.ENGLAND.value
        )
        self.bank_holidays = BankHolidays()
        self.holidays = self._set_holidays()
        self.expected_processing_date = self._calculate_expected_processing_date()
        self.document_store = S3Service()
        self.licence_application_repository = LicenceApplicationRepository()
        self.virus_scanner = VirusScanner()
        self.pdf_provider = get_pdf_provider()
        self.pdf_provider_response: tuple[BytesIO, dict] | None = None
        self.application_data_status = ApplicationStatus()
        self.application_data: str = ""

    def submit(self) -> str:
        try:
            logger.info("Handling application submission")

            # TODO do we just attempt to flatten on every submission?
            #  A call is being made in the scheduled jobs to this anyway...
            if self.application.customisation.is_variable_fee:
                application_document = self._process_variable_fee_customisation_application_form_upload_document()

            else:
                application_document = self._upload_application_form(
                    application_file=self.application.files["application_upload"]
                )

            supporting_documents = self._upload_supporting_documents()

            fee = self._get_customisation_fee_pence()

            application_reference = self.licence_application_repository.create_new_licence_application(
                application_submission=self.application,
                application_document=application_document,
                supporting_documents=supporting_documents,
                expected_processing_date=self.expected_processing_date,
                fee=fee,
                application_status=self.application_data_status,
                extracted_application_data=self.application_data,
            )
            return application_reference
        except (DataIntegrityError, DocumentDBError, DocumentStorageError) as e:
            # TODO What gets logged here, how do we link submission/application to user, email...?
            raise LicenceSubmissionError(f"Failed to submit application: {e.args}") from e

    # TODO naming...
    def _process_variable_fee_customisation_application_form_upload_document(self) -> SupportingDocument:
        application_file = self.application.files["application_upload"]
        scan_result = self.virus_scanner.scan_file(application_file.file)

        if scan_result != ScanResult.CLEAN:
            raise LicenceSubmissionError("Virus scanning failed")

        self.pdf_provider_response = self.pdf_provider.flatten_pdf(application=application_file)

        self.application_data_status.process_attempt_count = 1

        if self.pdf_provider_response:
            # TODO if we get a response from apto should we scan before upload?,
            #  this file won't have been scanned only the one we sent to apto
            application_document = self._upload_application_form(
                application_file=SimpleUploadedFile(
                    name=application_file.name,
                    content=self.pdf_provider_response[0],
                    content_type=application_file.content_type,
                ),
                scan_result=scan_result,
            )
            # TODO may have to remove scan_result here,
            #  on scan failure here what do we do and log,
            #  the virus hasn't come from the user file but an issue on pdf provider side...
            self.application_data_status.is_data_available = True
            self.application_data_status.is_processed = True
            self.application_data = json.dumps(self.pdf_provider_response[1])
        else:
            application_document = self._upload_application_form(
                application_file=self.application.files["application_upload"],
                scan_result=scan_result,
            )
        return application_document

    def _upload_application_form(self, application_file, scan_result: ScanResult | None = None) -> SupportingDocument:
        application_document = self._create_application_document(application_file)
        logger.info("Uploading application form")

        self._upload_document(document=application_file, path=application_document._id, scan_result=scan_result)

        return application_document

    def _upload_supporting_documents(
        self,
    ) -> list[SupportingDocument]:

        supporting_document_object_entries = self._create_supporting_document_entry_objects()
        logger.info("Uploading supporting documents")
        for _key, value in self.supporting_document_files.items():
            self._upload_document(document=value, path=f"{self.upload_id}/{value.name}")

        return supporting_document_object_entries

    def _upload_document(self, document: SimpleUploadedFile, path: str, scan_result: ScanResult | None = None):
        result = self.virus_scanner.scan_file(document.file) if scan_result is None else scan_result
        if result == ScanResult.CLEAN:
            document.file.seek(0)
            self.document_store.store_file(path=path, file=document.file, content_type=document.content_type)
        else:
            raise LicenceSubmissionError("Virus scanning failed")

    def _create_supporting_document_entry_objects(self) -> list[SupportingDocument]:
        logger.info("Creating database application document for supporting documents")
        if not self.application.are_supporting_documents_online:
            return [
                SupportingDocument(definition=supporting_document_definition)
                for supporting_document_definition in self.application.customisation.supporting_document_definitions
            ]

        supporting_document_entries = []

        for index, supporting_document_definition in enumerate(
            self.application.customisation.supporting_document_definitions
        ):
            file = self.supporting_document_files.get("supporting_document_" + str(index))
            if file:
                entry = SupportingDocument(
                    _id=f"{self.upload_id}/{file.name}",
                    file_name=file.name,
                    definition=supporting_document_definition,
                )
            else:
                entry = SupportingDocument(definition=supporting_document_definition)
            supporting_document_entries.append(entry)

        return supporting_document_entries

    def _create_application_document(self, application_file: SimpleUploadedFile) -> SupportingDocument:
        logger.info("Creating database application document for application upload")
        return SupportingDocument(
            _id=f"{self.upload_id}/{application_file.name}",
            file_name=application_file.name,
            definition=SupportingDocumentDefinition(
                name="Completed form",
                description="Downloaded and filled PDF form",
                is_mandatory=True,
            ),
        )

    def _calculate_expected_processing_date(
        self,
    ) -> datetime.date:

        processing_days = (
            self.application.customisation.number_of_days_to_process
            if self.application.customisation.number_of_days_to_process
            else 30
        )
        expected_date = timezone.now().date()

        if not self.application.customisation.is_processing_days_working_days:
            return expected_date + datetime.timedelta(days=processing_days)

        start_day = datetime.date.weekday(expected_date)
        is_weekend_start = start_day >= 5

        if is_weekend_start:
            processing_days += 2 if start_day == 5 else 1

        days_added = 0

        while days_added < processing_days:
            expected_date += datetime.timedelta(days=1)

            is_weekend = datetime.date.weekday(expected_date) >= 5
            is_holiday = expected_date in self.holidays

            if not is_weekend and not is_holiday:
                days_added += 1

        return expected_date

    def _set_holidays(self):
        return {holiday["date"] for holiday in self.bank_holidays.get_holidays(self.divisions.get(self.country))}

    def _get_customisation_fee_pence(self) -> int:
        if self.pdf_provider_response and self.application.customisation.is_variable_fee:
            try:
                logger.info("Attempting to extract fee from PDF provider response.")
                return self.pdf_provider_response[1]["Root"]["CommonSections"]["PaymentDetails"]["Payment"]
            except KeyError, TypeError:
                logger.warning("PDF provider response did not contain fee details.")
                return 0

        has_fixed_fee_amount = (
            self.application.customisation.fixed_fee_amount
            and self.application.customisation.fixed_fee_amount.pence > 0
        )

        if has_fixed_fee_amount:
            return self.application.customisation.fixed_fee_amount.pence

        return 0
