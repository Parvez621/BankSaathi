import re
import unicodedata
from decimal import Decimal

from app.core.config import Settings
from app.schemas.session import FieldName


FIELDS: tuple[FieldName, ...] = ("amount", "account_holder", "account_number")
MAX_AMOUNT = Decimal("9999999.99")

PROMPTS = {
    "amount": ("How many rupees would you like to deposit?", "Aap kitne rupaye jama karna chahte hain?"),
    "account_holder": ("Enter the fictional account holder's name.", "Kalpanik khata dharak ka naam batayein."),
    "account_number": ("Enter a synthetic demo account number.", "Demo ke liye kalpanik khata number batayein."),
}

SECRET_WARNING = (
    "For your safety, remove any OTP, PIN, password or CVV before continuing.",
    "Suraksha ke liye OTP, PIN, password ya CVV hatakar dobara batayein.",
)

SECRET = re.compile(
    r"\b(?:o[ .-]*t[ .-]*p|p[ .-]*i[ .-]*n|c[ .-]*v[ .-]*v|pass[ -]*word|pass[ -]*code|"
    r"one[ -]*time[ -]*(?:code|password)|security[ -]*code|verification[ -]*code)\b"
    r"|ओ\s*टी\s*पी|पिन|पासवर्ड|सी\s*वी\s*वी|सुरक्षा कोड",
    re.IGNORECASE,
)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value)


def mentions_secret(value: str) -> bool:
    return bool(SECRET.search(normalize(value)))


ONES = {
    word: number
    for number, words in enumerate((
        "zero shunya शून्य", "one ek एक", "two do दो", "three teen tin तीन",
        "four char chaar चार", "five paanch panch पांच पाँच", "six chhe che chhah chah छः छह छे",
        "seven saat sat सात", "eight aath ath आठ", "nine nau nao नौ", "ten das दस",
    ))
    for word in words.split()
}
SCALES = {
    "hundred": 100, "sau": 100, "so": 100, "सौ": 100,
    "thousand": 1000, "hazar": 1000, "hazaar": 1000, "हजार": 1000, "हज़ार": 1000,
    "lakh": 100000, "lac": 100000, "लाख": 100000,
}
DIGITS = re.compile(
    r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,2})?"
)
AMOUNT_PREFIX = re.compile(
    r"^(?:(?:(?:amount|rakam|रकम|राशि)(?:\s*(?:is|hai|है))?\s*[:=]?\s+)"
    r"|(?:mujhe|mere ko|मुझे|i (?:want|would like) to deposit|deposit)\s+)*(?:₹\s*)?"
)
AMOUNT_SUFFIX = re.compile(
    r"(?:\s+(?:rupee|rupees|rupaye|rupay|rs\.?|रुपये|रुपए|रूपये|रुपया|jama|जमा|"
    r"करनी|karne|karna|karo|karni|करने|करना|hain|hai|हैं|है|please))+$"
)
NEGATION = re.compile(r"(?:^not\s+|\s+(?:nahi[n]?|nahin|नहीं|नही|not)\s*[,;]?\s+)")


def numeric_or_words(value: str) -> Decimal | None:
    value = AMOUNT_PREFIX.sub("", value)
    value = AMOUNT_SUFFIX.sub("", value).strip()
    if DIGITS.fullmatch(value) and len(value) <= 20:
        return Decimal(value.replace(",", ""))

    total = 0
    coefficient = None
    previous_scale = 10000000
    for word in value.split():
        if word in SCALES:
            scale = SCALES[word]
            if scale >= previous_scale or coefficient == 0 or (coefficient is None and total):
                return None
            total += (1 if coefficient is None else coefficient) * scale
            coefficient = None
            previous_scale = scale
        elif coefficient is None and (word in ONES or re.fullmatch(r"[0-9]{1,2}", word)):
            coefficient = ONES[word] if word in ONES else int(word)
        else:
            return None
    return Decimal(total + (coefficient or 0))


def parse_amount(value: str) -> Decimal | None:
    value = normalize(value).casefold().strip(" !?।")
    if value.endswith(".") and not value.endswith(".."):
        value = value[:-1]
    if value.startswith("not "):
        # A clear pause separates the rejected amount from its replacement.
        match = re.fullmatch(r"not (.+?),\s+(.+)", value)
        if not match:
            return None
        parts = list(match.groups())
        selected = 1
    else:
        parts = NEGATION.split(value)
        selected = 0 if re.search(r"\snot\b", value) else -1
    if len(parts) > 2:
        return None
    candidates = [numeric_or_words(part.strip()) for part in parts]
    if any(candidate is None or not 0 < candidate <= MAX_AMOUNT for candidate in candidates):
        return None
    return candidates[selected].quantize(Decimal("0.01"))


def resembles_amount(text: str) -> bool:
    words = normalize(text).casefold().split()
    return any(word in SCALES or word in ONES or re.search(r"[0-9₹]", word) for word in words)


def indian_format(amount: Decimal) -> str:
    whole, fraction = format(amount, ".2f").split(".")
    prefix, last_three = whole[:-3], whole[-3:]
    groups = [last_three]
    while prefix:
        groups.insert(0, prefix[-2:])
        prefix = prefix[:-2]
    return f"{','.join(groups)}.{fraction}"


def valid_name(value: str) -> bool:
    def name_character(char: str) -> bool:
        category = unicodedata.category(char)
        return (
            char in " .-'’"
            or category.startswith("L") and "LATIN" in unicodedata.name(char, "")
            or "\u0900" <= char <= "\u097f" and category.startswith(("L", "M"))
        )

    return (
        2 <= len(value) <= 60
        and len(value.split()) <= 5
        and value[0].isalpha()
        and sum(char.isalpha() for char in value) >= 2
        and all(map(name_character, value))
    )


def account_digits(value: str) -> str | None:
    value = value.removesuffix(".").removesuffix("।").strip()
    if re.fullmatch(r"[0-9]+", value):
        return value
    words = value.casefold().split()
    digits = []
    for word in words:
        if re.fullmatch(r"[0-9]", word):
            digits.append(word)
        elif word in ONES and 0 <= ONES[word] <= 9:
            digits.append(str(ONES[word]))
        else:
            return None
    return "".join(digits)


def validate(field: FieldName, value: str, settings: Settings) -> str | None:
    value = normalize(value).strip()
    if mentions_secret(value):
        return None
    if field == "amount":
        amount = parse_amount(value)
        return None if amount is None else format(amount, ".2f")
    if field == "account_holder":
        value = value.removesuffix("।").strip()
        return " ".join(value.split()) if valid_name(value) else None
    value = account_digits(value)
    if (
        value
        and settings.demo_account_min_length <= len(value) <= settings.demo_account_max_length
        and value.startswith(settings.demo_account_prefix)
    ):
        return value
    return None


FIELD_LABELS = {
    "amount": r"amount|rakam|रकम|राशि",
    "account_holder": r"account holder(?:'s)?(?: name)?|(?:my )?name|(?:mera )?naam|खाता धारक(?: का नाम)?|(?:मेरा )?नाम",
    "account_number": r"(?:my )?account (?:number|no\.?)|(?:mera )?khata (?:number|no\.?)|(?:मेरा )?खाता (?:नंबर|संख्या|नम्बर)",
}


def labeled_field(text: str) -> tuple[FieldName | None, str]:
    for field, labels in FIELD_LABELS.items():
        match = re.fullmatch(
            rf"(?:{labels})\s*(?:[:=]\s*|\s+(?:(?:is|hai|है)\s+)?)(.+)",
            text,
            re.IGNORECASE,
        )
        if match:
            value = re.sub(r"\s+(?:hai|है)[.!।]?$", "", match[1], flags=re.IGNORECASE)
            return field, value.strip()
    return None, text
