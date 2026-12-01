from common.models.authority_payment_account import AuthorityPaymentAccount
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db.utils import DatabaseError

from citizen_frontend.exceptions import DataIntegrityError, DocumentDBError


class AuthorityPaymentAccountRepository:
    def __init__(self):
        self.model = AuthorityPaymentAccount

    def get_authority_payment_account_by_authority(self, authority: str) -> AuthorityPaymentAccount:
        try:
            authority_payment_account = AuthorityPaymentAccount.objects.get(authority_url_slug=authority)
            authority_payment_account.clean_fields()
            return authority_payment_account
        except AuthorityPaymentAccount.DoesNotExist:
            raise ObjectDoesNotExist(f"AuthorityPaymentAccount does not exist for authority: {authority}") from None
        except ValidationError as e:
            raise DataIntegrityError(f"AuthorityPaymentAccount validation error: {e.messages}") from e
        except DatabaseError as e:
            raise DocumentDBError("DocumentDB error fetching AuthorityPaymentAccount") from e
