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


class CitizenFrontendError(Exception):
    default_user_message = "Something went wrong. Please try again later."

    def __init__(self, message, *, user_message=None):
        self.user_message = user_message if user_message is not None else self.default_user_message
        super().__init__(message)


class DepartmentError(CitizenFrontendError):
    pass


class PaymentServiceError(CitizenFrontendError):
    pass
