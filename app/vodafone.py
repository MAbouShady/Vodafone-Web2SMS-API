"""Client for the Vodafone Egypt E'len Web2SMS API (spec v3.1)."""

import hashlib
import hmac
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

import httpx

from .config import Settings

NS = "http://www.edafa.com/web2sms/sms/model/"
ACCEPTED_SMS_STATUSES = {"SUCCESS", "SUBMITTED", "DELIVERED"}


def secure_hash(settings: Settings, receiver: str, text: str) -> str:
    """HMAC-SHA256 over the parameters in spec order, uppercase hex.

    The key is used as a raw string: this reproduces both examples in the
    spec (the spec text says "hex decoded", its examples don't).
    """
    msg = (
        f"AccountId={settings.vf_account_id}"
        f"&Password={settings.vf_password}"
        f"&SenderName={settings.vf_sender}"
        f"&ReceiverMSISDN={receiver}"
        f"&SMSText={text}"
    )
    return (
        hmac.new(settings.vf_secret_key.encode(), msg.encode(), hashlib.sha256)
        .hexdigest()
        .upper()
    )


def build_request(settings: Settings, receiver: str, text: str) -> str:
    x = lambda s: escape(s, {'"': "&quot;", "'": "&apos;"})  # noqa: E731
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<SubmitSMSRequest xmlns="{NS}">'
        f"<AccountId>{x(settings.vf_account_id)}</AccountId>"
        f"<Password>{x(settings.vf_password)}</Password>"
        f"<SecureHash>{secure_hash(settings, receiver, text)}</SecureHash>"
        "<SMSList>"
        f"<SenderName>{x(settings.vf_sender)}</SenderName>"
        f"<ReceiverMSISDN>{x(receiver)}</ReceiverMSISDN>"
        f"<SMSText>{x(text)}</SMSText>"
        "</SMSList>"
        "</SubmitSMSRequest>"
    )


@dataclass
class SendResult:
    success: bool
    result_status: str | None
    description: str | None
    sms_status: str | None
    sms_id: str | None
    http_status: int
    raw: str


def _find(root: ET.Element, tag: str) -> str | None:
    el = root.find(f".//{{{NS}}}{tag}")
    if el is None:
        el = root.find(f".//{tag}")
    return el.text.strip() if el is not None and el.text else None


def parse_response(http_status: int, body: str) -> SendResult:
    status = desc = sms_status = sms_id = None
    try:
        root = ET.fromstring(body)
        status = _find(root, "ResultStatus")
        desc = _find(root, "Description")
        sms_status = _find(root, "SMSStatus")
        sms_id = _find(root, "SMSID")
    except ET.ParseError:
        pass
    ok = http_status == 200 and (status or "").upper() == "SUCCESS"
    if sms_status:
        # Live API answers an accepted message with SMSStatus=SUBMITTED.
        ok = ok and sms_status.upper() in ACCEPTED_SMS_STATUSES
    return SendResult(ok, status, desc, sms_status, sms_id, http_status, body)


async def send_sms(
    client: httpx.AsyncClient, settings: Settings, receiver: str, text: str
) -> SendResult:
    resp = await client.post(
        settings.vf_url,
        content=build_request(settings, receiver, text).encode("utf-8"),
        headers={"Content-Type": "application/xml; charset=utf-8"},
        timeout=settings.vf_timeout_seconds,
    )
    return parse_response(resp.status_code, resp.text)
