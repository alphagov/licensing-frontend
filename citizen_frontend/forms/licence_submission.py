import logging

from common.models.interaction_customisation import Customisation
from crispy_forms_gds.helper import FormHelper
from crispy_forms_gds.layout import HTML, Button, Fieldset, Layout
from django import forms
from django.core.validators import FileExtensionValidator
from django.template.loader import render_to_string

from citizen_frontend.enums.accepted_file_extension import SupportedDocumentFileExtensions
from citizen_frontend.forms.file_validation import (
    validate_accepted_mime_type,
    validate_file_is_pdf,
    validate_max_file_size,
)

logger = logging.getLogger(__name__)
logger.level = logging.INFO


class ApplicationSubmissionForm(forms.Form):
    email = forms.EmailField(
        help_text="Please provide your email address, "
        "so the licensing authority can let you know if your application has been successful or not.",
        error_messages={
            "required": "Please provide your email address",
            "invalid": "Enter an email address in the correct format, like name@example.com",
        },
        widget=forms.TextInput(attrs={"data-testid": "email-field", "autocomplete": "email"}),
        label="Email address",
    )

    confirmation_email = forms.EmailField(
        label="Confirmation email address",
        error_messages={
            "required": "Please confirm your email address",
            "invalid": "Enter an email address in the correct format, like name@example.com",
        },
        widget=forms.TextInput(attrs={"data-testid": "confirmation-email-field"}),
    )

    application_upload = forms.FileField(
        help_text="Please attach the completed application form below.",
        error_messages={"required": "Please provide filled Application form in PDF format"},
        validators=[FileExtensionValidator(allowed_extensions=["pdf"]), validate_file_is_pdf],
        label="Application Form",
        widget=forms.FileInput(
            attrs={
                "data-testid": "application-upload",
                "class": "govuk-file-upload",
                "accept": ".pdf,application/pdf",
            }
        ),
    )

    def __init__(self, *args, published_customisation: Customisation, **kwargs):
        self.customisation = kwargs.pop("published_customisation", published_customisation)
        super().__init__(*args, **kwargs)

        logger.info("Building Application Submission Form")
        layout_items = [
            Fieldset("email", "confirmation_email", legend="Email address", legend_tag="h2", legend_size="s"),
            Fieldset("application_upload", accept=".pdf", legend="Application form", legend_tag="h2", legend_size="s"),
        ]

        if published_customisation.supporting_document_definitions:
            (layout_items.append(self.build_supporting_documents_fieldset({"customisation": published_customisation})))

        if published_customisation.declarations:
            layout_items.append(
                self.build_declarations_fieldset({"default_declarations": published_customisation.declarations})
            )

        layout_items.append(HTML(render_to_string("citizen_frontend/partials/submission_statement.html")))

        submit_button_text = "Continue to pay fee" if published_customisation.is_fee_required else "Continue"

        layout_items.append(
            Button.primary(
                "submit",
                submit_button_text,
                data_testid="submit-button",
            )
        )
        self.helper = FormHelper()
        self.helper.layout = Layout(*layout_items)

    def build_supporting_documents_fieldset(self, context):
        logger.info("Building Supporting Documents Fieldset")
        accepted_file_extensions = SupportedDocumentFileExtensions.list()
        context.update({"accepted_file_extensions": accepted_file_extensions})

        fieldset_additions = [
            HTML(
                render_to_string(
                    "citizen_frontend/partials/supporting_documents_upload_additional_information.html", context=context
                )
            ),
        ]

        customisation = context["customisation"]
        supporting_documents = customisation.supporting_document_definitions

        for index, document in enumerate(supporting_documents):
            label = document.name if document.is_mandatory else f"{document.name}(optional)"
            self.fields[f"supporting_document_{index}"] = forms.FileField(
                label=label,
                help_text=document.description,
                required=document.is_mandatory,
                error_messages={"required": "Please submit mandatory supporting document"},
                widget=forms.FileInput(
                    attrs={"data-testid": f"supporting-document-upload-{index}", "class": "govuk-file-upload"}
                ),
                validators=[
                    FileExtensionValidator(allowed_extensions=accepted_file_extensions),
                    # Hardcoded max mb size
                    validate_max_file_size(10),
                    validate_accepted_mime_type,
                ],
            )

            fieldset_additions.append(f"supporting_document_{index}")

        if customisation.is_postal_allowed:
            logger.info("Adding is postal")
            self.fields["will_submit_by_post"] = forms.BooleanField(
                label="OK, I'll submit all the documents by post instead",
                required=False,
                widget=forms.CheckboxInput(attrs={"data-testid": "will-post-checkbox"}),
            )

            fieldset_additions.append("will_submit_by_post")

        return Fieldset(*fieldset_additions, legend="Supporting Documents", legend_tag="h2", legend_size="s")

    def build_declarations_fieldset(self, context):
        logger.info("Building Declarations Fieldset")
        fieldset_additions = [HTML(render_to_string("citizen_frontend/partials/declarations.html", context=context))]

        self.fields["declaration"] = forms.BooleanField(
            label="Ticking this box indicates you have read and understood the above declaration",
            required=True,
            error_messages={"required": "Please check the tick box to accept the declaration"},
            widget=forms.CheckboxInput(attrs={"data-testid": "declaration-checkbox"}),
        )

        fieldset_additions.append("declaration")

        return Fieldset(*fieldset_additions, legend="Declarations", legend_tag="h2", legend_size="s")

    def clean(self):
        cleaned_data = super().clean()
        emails_match = cleaned_data.get("email") == cleaned_data.get("confirmation_email")
        if not emails_match:
            self.add_error(
                "email",
                "Email addresses must match",
            )
            self.add_error("confirmation_email", "Email addresses must match")

        if self.customisation.is_postal_allowed:
            mandatory_supporting_documents = [
                document for document in self.customisation.supporting_document_definitions if document.is_mandatory
            ]

            if self.data.get("will_submit_by_post") not in ["off", "false", "False"]:
                for index, _document in enumerate(mandatory_supporting_documents):
                    self._errors.pop(f"supporting_document_{index}", None)
                    logger.info("Mandatory documents are being posted")

        self.validate_maximum_upload_size(cleaned_data)

    def validate_maximum_upload_size(self, cleaned_data, max_size_mb=70):
        application_document = cleaned_data.get("application_upload")
        uploaded_documents_size_bytes = []
        if application_document:
            uploaded_documents_size_bytes.append(application_document.size)

        for index, _document in enumerate(self.customisation.supporting_document_definitions):
            supporting_document = cleaned_data.get(f"supporting_document_{index}")
            if supporting_document:
                uploaded_documents_size_bytes.append(supporting_document.size)

        max_upload_size_bytes = max_size_mb * 1024 * 1024
        uploaded_file_size_bytes = sum(uploaded_documents_size_bytes)

        if uploaded_file_size_bytes > max_upload_size_bytes:
            logger.error("Maximum upload limit exceeded.")
            raise forms.ValidationError(f"The total uploaded file size exceeds the maximum limit of {max_size_mb}mb")
