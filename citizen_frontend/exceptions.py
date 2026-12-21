import uuid


class DataIntegrityError(Exception):
    pass


class DocumentDBError(Exception):
    pass


class DocumentStorageError(Exception):
    pass


class PDFGenerationGeneralError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.id = uuid.uuid4()


class PDFProviderUnavailableError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.id = uuid.uuid4()


class PDFFlattenError(Exception):
    pass


class FormNotFoundException(Exception):
    pass


class FormNotPublishedException(Exception):
    pass


class LicenceSubmissionError(Exception):
    pass


class LicenceLookupError(Exception):
    pass


class DepartmentError(Exception):
    pass


class PaymentServiceError(Exception):
    pass
