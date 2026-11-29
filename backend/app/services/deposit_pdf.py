from decimal import Decimal
from io import BytesIO
from pathlib import Path

import reportlab
from num2words import num2words
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.core.config import Settings
from app.services import deposit
from app.services.journey import JourneyConflict
from app.services.session_store import Journey


FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "NotoSansDevanagari-Regular.ttf"
pdfmetrics.registerFont(TTFont("DepositLatin", str(Path(reportlab.__file__).parent / "fonts" / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("DepositHindi", str(FONT_PATH)))


def amount_words(amount: Decimal) -> str:
    rupees = int(amount)
    paise = int((amount - rupees) * 100)
    words = f"{num2words(rupees, lang='en_IN')} {'rupee' if rupees == 1 else 'rupees'}"
    if paise:
        words += f" and {num2words(paise, lang='en_IN')} {'paisa' if paise == 1 else 'paise'}"
    return f"{words.capitalize()} only"


def draw_name(page: canvas.Canvas, x: int, y: int, name: str):
    # Use the Hindi font for Devanagari runs and a Latin font for other text.
    runs: list[tuple[str, str]] = []
    for char in name:
        font = "DepositHindi" if "\u0900" <= char <= "\u097f" else "DepositLatin"
        if runs and runs[-1][0] == font:
            runs[-1] = (font, runs[-1][1] + char)
        else:
            runs.append((font, char))
    width = sum(pdfmetrics.stringWidth(text, font, 14) for font, text in runs)
    size = min(14, 480 * 14 / max(width, 1))
    for font, text in runs:
        page.setFont(font, size)
        page.drawString(x, y, text, shaping=(font == "DepositHindi"))
        x += pdfmetrics.stringWidth(text, font, size)


def generate_deposit_pdf(journey: Journey, settings: Settings) -> bytes:
    if journey.workflow_id != "deposit-slip-demo" or journey.state != "COMPLETED":
        raise JourneyConflict("A confirmed deposit session is required")
    values = {}
    for field in deposit.FIELDS:
        value = journey.fields.get(field)
        if not isinstance(value, str) or deposit.validate(field, value, settings) != value:
            raise JourneyConflict("The confirmed deposit details are invalid")
        values[field] = value
    amount = Decimal(values["amount"])
    output = BytesIO()
    page = canvas.Canvas(output, pagesize=A4, pageCompression=1)
    page.setTitle("BankSaathi illustrative cash deposit slip")
    page.setAuthor("BankSaathi")
    width, height = A4
    page.setFillColor(HexColor("#152820"))
    page.setFont("Helvetica-Bold", 23)
    page.drawString(48, height - 78, "Cash deposit slip")
    page.setFont("Helvetica", 12)
    page.drawString(48, height - 104, "BankSaathi / Illustrative prototype")
    page.setStrokeColor(HexColor("#afbfba"))
    page.line(48, height - 124, width - 48, height - 124)

    rows = (
        ("ACCOUNT HOLDER", values["account_holder"]),
        ("SYNTHETIC ACCOUNT NUMBER", values["account_number"]),
        ("AMOUNT", f"INR {deposit.indian_format(amount)}"),
        ("AMOUNT IN WORDS", amount_words(amount)),
    )
    for index, (label, value) in enumerate(rows):
        y = height - 156 - index * 72
        page.setFont("Helvetica-Bold", 9)
        page.drawString(48, y, label)
        if index == 0:
            draw_name(page, 48, y - 23, value)
        else:
            size = min(14, 480 * 14 / pdfmetrics.stringWidth(value, "Helvetica", 14))
            page.setFont("Helvetica", size)
            page.drawString(48, y - 23, value)
        page.line(48, y - 39, width - 48, y - 39)

    page.setFont("Helvetica-Bold", 11)
    page.drawString(48, height - 477, "For demonstration only. No bank has verified or approved this draft.")
    page.showPage()
    page.save()
    return output.getvalue()
