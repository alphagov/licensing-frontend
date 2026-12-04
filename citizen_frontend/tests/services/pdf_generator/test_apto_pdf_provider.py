import json
import os
import re
import xml.etree.ElementTree as ET
from copy import deepcopy
from io import BytesIO

import pytest
import requests
from conftest import (
    MOCK_PDF_CONTENT,
    TEST_AUTHORITY,
    TEST_CUSTOMISATION_FIXED_FEE,
    TEST_CUSTOMISATION_NO_FEE,
    TEST_CUSTOMISATION_VARIABLE_FEE,
    TEST_DEPARTMENT,
    TEST_LICENCE,
)
from django.core.files.uploadedfile import SimpleUploadedFile
from requests import HTTPError
from requests_toolbelt import ImproperBodyPartContentException, MultipartEncoder

from citizen_frontend.exceptions import PDFFlattenError, PDFGenerationGeneralError, PDFProviderUnavailableError
from citizen_frontend.services.pdf_generation.pdf_provider import APTOPdfProvider


@pytest.fixture
def apto_pdf_provider(mocker):
    pdf_provider = APTOPdfProvider()
    mocker.patch.object(pdf_provider, "is_pdf_form_available_for_download", return_value=True)
    mocker.patch.object(pdf_provider, "is_available_to_process_pdf_form", return_value=True)
    yield pdf_provider


namespaces = {
    "ns": "http://www.aptosolutions.co.uk/businesslink/psc/common/2.3",
    "common": "http://www.aptosolutions.co.uk/businesslink/psc/common/2.3",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

BOUNDARY = "----=_Part_2_1397758962.1386843692736"


def create_mock_multipart_response():
    with open(
        "citizen_frontend/tests/resources/temporary-event-notice-parsed-pdf.txt", encoding="utf-8"
    ) as response_body:
        body = response_body.read()

    crlf_bytes = re.sub(r"(?<!\r)\n", "\r\n", body).encode("utf-8")
    response = requests.Response()
    response.status_code = 200
    response.headers["content-type"] = f"multipart/mixed; boundary={BOUNDARY}"
    response._content = crlf_bytes
    return response


def create_mock_multipart_missing_data_response():
    with open("citizen_frontend/tests/resources/temporary-event-notice-parsed-pdf.json", encoding="utf-8") as f:
        body = f.read()

    encoder = MultipartEncoder(
        fields={
            "parsed_pdf": (
                "temporary-event-notice-parsed-pdf.json",
                body,
                "application/json",
            ),
        }
    )

    response = requests.Response()
    response.status_code = 200
    response.headers["content-type"] = f"multipart/mixed; boundary={BOUNDARY}"
    response._content = encoder.to_string()
    return response


def test_request_pdf_form_happy_path(apto_pdf_provider, mocker):
    mock_post = mocker.patch.object(apto_pdf_provider.session, "post")

    with open("citizen_frontend/services/resources/test_forms/temporary-event-notice.pdf", "rb") as f:
        buffer = BytesIO(f.read())
        buffer.seek(0)

    mock_post.return_value.status_code = 200
    mock_post.return_value.content = buffer

    expected_xml_request_body = apto_pdf_provider.create_xml_request(
        authority=TEST_AUTHORITY,
        licence=TEST_LICENCE,
        customisation=TEST_CUSTOMISATION_FIXED_FEE,
        interaction=TEST_LICENCE.licence_interactions[0],
        return_url="",
        department=TEST_DEPARTMENT,
    ).encode("utf-8")

    xml_stream = BytesIO(expected_xml_request_body)
    mocker.patch("citizen_frontend.services.pdf_generation.pdf_provider.BytesIO", return_value=xml_stream)

    actual = apto_pdf_provider.request_pdf_form(
        authority=TEST_AUTHORITY,
        licence=TEST_LICENCE,
        department=TEST_DEPARTMENT,
        customisation=TEST_CUSTOMISATION_FIXED_FEE,
        interaction=TEST_LICENCE.licence_interactions[0],
        return_url="",
    )

    apto_pdf_provider.is_pdf_form_available_for_download.assert_called()
    mock_post.assert_called_with(
        url=f"{os.getenv('APTO_REQUEST_BASE_URL')}/Licence/{TEST_LICENCE.licence_interactions[0].form.form_ref_number}",
        files={
            "AttachedData": ("customisationFile.xml", xml_stream, "text/xml"),
        },
        timeout=(float(os.getenv("APTO_CONNECTION_TIMEOUT", 3.05)), int(os.getenv("APTO_SOCKET_TIMEOUT", 3))),
    )

    assert actual == buffer


def test_flatten_pdf_request_happy_path(apto_pdf_provider, mocker):
    mock_post = mocker.patch.object(apto_pdf_provider.session, "post")
    mock_parse = mocker.patch.object(apto_pdf_provider, "parse_flattened_pdf_response")
    test_file = SimpleUploadedFile(name="test.pdf", content=MOCK_PDF_CONTENT, content_type="application/pdf")

    apto_pdf_provider.flatten_pdf(test_file)

    mock_post.assert_called()
    _, kwargs = mock_post.call_args
    assert kwargs["url"] == f"{os.getenv('APTO_REQUEST_BASE_URL')}/ProcessForm.json"

    encoder = kwargs["data"]
    assert isinstance(encoder, MultipartEncoder)
    assert "file" in encoder.fields
    assert encoder.content_type == f"multipart/form-data; boundary={apto_pdf_provider.boundary}"
    assert encoder.fields["file"][1] == MOCK_PDF_CONTENT
    # assert kwargs["data"].boundary == apto_pdf_provider.boundary

    mock_parse.assert_called()


def test_flatten_pdf_returns_none_apto_not_available(apto_pdf_provider, mocker):
    mock_post = mocker.patch.object(apto_pdf_provider.session, "post")
    mocker.patch.object(apto_pdf_provider, "is_available_to_process_pdf_form", return_value=False)
    test_file = SimpleUploadedFile(name="test.pdf", content=MOCK_PDF_CONTENT, content_type="application/pdf")

    apto_pdf_provider.flatten_pdf(test_file)

    mock_post.assert_not_called()


def test_flatten_pdf_returns_none_on_http_error(apto_pdf_provider, mocker):
    mocker.patch.object(apto_pdf_provider.session, "post", side_effect=HTTPError)

    test_file = SimpleUploadedFile(name="test.pdf", content=MOCK_PDF_CONTENT, content_type="application/pdf")

    actual = apto_pdf_provider.flatten_pdf(test_file)

    assert not actual


def test_flatten_pdf_returns_none_parse_flatten_pdf_response_error(apto_pdf_provider, mocker):
    mocker.patch.object(apto_pdf_provider.session, "post")
    mocker.patch.object(apto_pdf_provider, "parse_flattened_pdf_response", side_effect=PDFFlattenError)
    test_file = SimpleUploadedFile(name="test.pdf", content=MOCK_PDF_CONTENT, content_type="application/pdf")

    actual = apto_pdf_provider.flatten_pdf(test_file)

    assert not actual


def test_parse_flattened_pdf_response_can_get_boundary_from_response_body(apto_pdf_provider):
    with open(
        "citizen_frontend/tests/resources/temporary-event-notice-parsed-pdf.txt", encoding="utf-8"
    ) as response_body:
        actual = apto_pdf_provider.get_boundary_from_content(response_body.read())
    # multipart decoder adds/removes -- from the boundary header vs what's in the body
    assert actual == BOUNDARY


def test_parse_flattened_pdf_response_reads_parts(apto_pdf_provider, mocker):
    mock_response = create_mock_multipart_response()
    actual = apto_pdf_provider.parse_flattened_pdf_response(mock_response)

    with open("citizen_frontend/tests/resources/temporary-event-notice-parsed-pdf.json", "rb") as json_bytes:
        json_response = json.loads(json_bytes.read())
    assert len(actual) == 2
    assert json_response in actual


def test_parse_flattened_pdf_response_throws_error_part_missing(apto_pdf_provider):
    mock_missing_part_response = create_mock_multipart_missing_data_response()

    with pytest.raises(PDFFlattenError) as e:
        apto_pdf_provider.parse_flattened_pdf_response(mock_missing_part_response)
    assert e.value.args[0] == "APTO response does not contain expected body."


def test_parse_flattened_pdf_response_throws_error_on_exception(apto_pdf_provider, mocker):
    mocker.patch("requests_toolbelt.MultipartDecoder.from_response", side_effect=ImproperBodyPartContentException)

    with pytest.raises(PDFFlattenError) as e:
        apto_pdf_provider.parse_flattened_pdf_response(create_mock_multipart_response())
    assert e.value.args[0] == "Failed to parse APTO response."


def test_apto_pdf_provider_throws_error_apto_not_available(apto_pdf_provider):
    apto_pdf_provider.is_pdf_form_available_for_download.return_value = False
    with pytest.raises(PDFProviderUnavailableError):
        apto_pdf_provider.request_pdf_form(
            authority=TEST_AUTHORITY,
            licence=TEST_LICENCE,
            department=TEST_DEPARTMENT,
            customisation=TEST_CUSTOMISATION_FIXED_FEE,
            interaction=TEST_LICENCE.licence_interactions[0],
            return_url="",
        )


def test_apto_pdf_provider_uses_correct_session(apto_pdf_provider):
    session = apto_pdf_provider.configure_apto_session()
    adapter = session.get_adapter("https://example.com")

    assert adapter._pool_connections == 1
    assert adapter._pool_maxsize == 16
    assert adapter._pool_block


def test_request_pdf_form_throws_error_on_non_200_response_from_apto_request(apto_pdf_provider, mocker):
    mocker.patch.object(apto_pdf_provider.session, "post", side_effect=HTTPError)

    with pytest.raises(PDFGenerationGeneralError):
        apto_pdf_provider.request_pdf_form(
            authority=TEST_AUTHORITY,
            licence=TEST_LICENCE,
            department=TEST_DEPARTMENT,
            customisation=TEST_CUSTOMISATION_FIXED_FEE,
            interaction=TEST_LICENCE.licence_interactions[0],
            return_url="",
        )


def test_xml_request_should_contain_calculation_instructions_and_no_payment_element_for_a_licence_with_variable_fee(
    apto_pdf_provider,
):
    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_VARIABLE_FEE,
        return_url="some return url",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.find("ns:CommonSections/ns:PaymentDetails/ns:isFixedFee", namespaces) is None
    assert root.find("ns:CommonSections/ns:PaymentDetails/ns:isPayment", namespaces) is None
    assert len(root.findall("ns:CommonSections/ns:PaymentDetails/ns:Calculation", namespaces)) == len(
        TEST_CUSTOMISATION_VARIABLE_FEE.fee_calculation_instructions
    )


def test_xml_request_should_contain_not_return_url_section_if_no_return_url_has_been_provided(apto_pdf_provider):
    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_VARIABLE_FEE,
        return_url="",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.find("ns:CommonSections/ns:returnURL", namespaces) is None


def test_xml_request_should_not_contain_logo_section_if_no_logo_has_been_provided(apto_pdf_provider):
    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_VARIABLE_FEE,
        return_url="",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.find("ns:CommonSections/ns:Branding/ns:logoUri", namespaces) is None


def test_xml_request_should_contain_fixed_fee_section_with_0_as_amount_for_free_licence(apto_pdf_provider):
    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=TEST_CUSTOMISATION_NO_FEE,
        return_url="",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.find("ns:CommonSections/ns:PaymentDetails/ns:Payment", namespaces).text == "0"


def test_xml_request_should_not_contain_declaration_section_if_customisation_had_no_declarations_set(apto_pdf_provider):
    customisation_with_no_declarations = deepcopy(TEST_CUSTOMISATION_FIXED_FEE)
    customisation_with_no_declarations.declarations = []

    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=TEST_AUTHORITY,
        customisation=customisation_with_no_declarations,
        return_url="",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.findall("ns:CommonSections/ns:Declarations/ns:Declaration", namespaces) == []
    assert root.find("ns:CommonSections/ns:Declarations/ns:Declaration", namespaces) is None


def test_apto_pdf_provider_creates_apto_request_xml_with_correct_structure(apto_pdf_provider):
    authority_with_image = deepcopy(TEST_AUTHORITY)
    authority_with_image.encoded_image = "this is an encoded image"

    xml_request = apto_pdf_provider.create_xml_request(
        licence=TEST_LICENCE,
        authority=authority_with_image,
        customisation=TEST_CUSTOMISATION_FIXED_FEE,
        return_url="some return url",
        department=TEST_DEPARTMENT,
        interaction=TEST_LICENCE.licence_interactions[0],
    )

    root = ET.fromstring(xml_request)

    assert root.find("ns:CommonSections/ns:returnURL", namespaces).text == "some return url"
    assert root.find("ns:CommonSections/ns:Branding/ns:logoUri", namespaces).text == authority_with_image.encoded_image
    assert root.find("ns:CommonSections/ns:Branding/ns:altText", namespaces).text == authority_with_image.name
    assert root.find("ns:CommonSections/ns:Branding/ns:colour", namespaces).text == "FFFFFF"
    assert (
        root.find("ns:CommonSections/ns:Branding/ns:HelpContact/ns:emailAddress", namespaces).text
        == TEST_DEPARTMENT.helpline_email_address
    )
    assert (
        root.find("ns:CommonSections/ns:Branding/ns:HelpContact/ns:telephone", namespaces).text
        == TEST_DEPARTMENT.helpline_phone_number
    )
    assert root.find("ns:CommonSections/ns:FormMetaData/ns:transactionId", namespaces).text == "Not Currently In Use"
    assert (
        root.find("ns:CommonSections/ns:FormMetaData/ns:formId", namespaces).text
        == TEST_LICENCE.licence_interactions[0].form.form_ref_number
    )
    assert (
        root.find("ns:CommonSections/ns:FormMetaData/ns:formName", namespaces).text
        == TEST_LICENCE.licence_interactions[0].licence_interaction_name
    )
    assert root.find("ns:CommonSections/ns:FormMetaData/ns:formalityId", namespaces).text == TEST_LICENCE.licence_code
    assert root.find("ns:CommonSections/ns:FormMetaData/ns:formalityVersion", namespaces).text == str(
        TEST_LICENCE.licence_interactions[0].form.form_version
    )
    assert (
        root.find("ns:CommonSections/ns:FormMetaData/ns:authorityShortName", namespaces).text
    ) == authority_with_image.name
    assert (
        root.find("ns:CommonSections/ns:FormMetaData/ns:authorityOrgName", namespaces).text
    ) == authority_with_image.full_name
    assert (
        root.find("ns:CommonSections/ns:FormMetaData/ns:governingLegislation", namespaces).text
        == TEST_CUSTOMISATION_FIXED_FEE.legislation_name
    )
    assert root.find("ns:CommonSections/ns:PaymentDetails/ns:isFixedFee", namespaces).text == "1"
    assert (
        root.find("ns:CommonSections/ns:PaymentDetails/ns:Payment", namespaces).text
        == TEST_CUSTOMISATION_FIXED_FEE.fixed_fee_amount.format_to_string_in_pounds
    )
    assert len(root.findall("ns:CommonSections/ns:Declarations/ns:Declaration", namespaces)) == len(
        TEST_CUSTOMISATION_FIXED_FEE.declarations
    )
