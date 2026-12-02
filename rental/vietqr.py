"""VietQR (NAPAS 247, EMVCo) payload for a bank transfer with amount and note.

Free and offline: the QR is built here; no payment gateway or paid API. The
customer scans it with any Vietnamese banking app, which fills in the account,
amount and transfer content; staff confirm when the money shows in the bank.
"""

import re
import unicodedata

import qrcode
import qrcode.image.svg

NAPAS_GUID = "A000000727"
TO_ACCOUNT = "QRIBFTTA"


def tlv(tag, value):
    if len(value) > 99:
        raise ValueError("VietQR field too long")
    return f"{tag}{len(value):02d}{value}"


def crc16(data):
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF), as EMVCo requires."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def ascii_note(text, size=25):
    """Bank transfer content: no diacritics, letters/digits/spaces only."""
    plain = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = re.sub(r"[^A-Za-z0-9 ]+", " ", plain)
    return " ".join(plain.split())[:size].strip()


def payload(bank_bin, account, amount=0, note=""):
    if not re.fullmatch(r"\d{6}", bank_bin or "") or not re.fullmatch(
        r"[0-9A-Za-z]{4,19}", account or ""
    ):
        raise ValueError("Chưa cài đặt đúng ngân hàng và số tài khoản.")
    beneficiary = tlv("00", bank_bin) + tlv("01", account)
    merchant = tlv("00", NAPAS_GUID) + tlv("01", beneficiary) + tlv("02", TO_ACCOUNT)
    body = tlv("00", "01") + tlv("01", "12" if amount else "11") + tlv("38", merchant)
    body += tlv("53", "704")
    if amount:
        body += tlv("54", str(int(amount)))
    body += tlv("58", "VN")
    if note := ascii_note(note):
        body += tlv("62", tlv("08", note))
    body += "6304"
    return body + f"{crc16(body.encode('ascii')):04X}"


def svg(data):
    """Inline SVG of the QR code (no image request, works offline)."""
    image = qrcode.make(
        data,
        image_factory=qrcode.image.svg.SvgPathImage,
        box_size=8,
        border=2,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
    )
    # Size comes from CSS so the code fills a phone screen.
    return re.sub(
        r'\s(width|height)="[^"]*"', "", image.to_string(encoding="unicode"), count=2
    )
