import re
from dataclasses import dataclass

from app.schemas.session import ActionName, FieldName, WorkflowID
from app.services import deposit


@dataclass(frozen=True)
class Intent:
    workflow_id: WorkflowID | None = None
    action: ActionName | None = None
    field: FieldName | None = None
    blocked: bool = False
    ambiguous: bool = False


WORKFLOWS = {
    "deposit-slip-demo": r"\b(?:deposit(?: slip)?|jama)\b|जमा|डिपॉ[जज़]िट",
    "passbook-update-demo": r"\bpass\s*book\b|पास\s*बुक",
    "debit-card-demo": r"\b(?:atm|debit)\s*card\b|(?:ए\s*टी\s*एम|डेबिट)\s*कार्ड",
}
COMMANDS = {
    "BACK": r"back|go back|previous(?: step)?|(?:pichhe|peeche|piche)(?: (?:jao|chalo))?|पीछे(?: जाओ)?",
    "REPEAT": r"repeat|say (?:it )?again|(?:dobara|phir se)(?: (?:batao|bolo))?|(?:दोबारा|फिर से)(?: बताओ)?",
    "CANCEL": r"cancel(?: (?:the )?session| karo)?|radd karo|रद्द करो|कैंसल करो",
    "CONFIRM": r"confirm(?: (?:the )?details| karo)?|पुष्टि करें|कन्फर्म करो",
    "NEXT": r"next(?: step)?|continue|aage(?: (?:jao|chalo|badho))?|आगे(?: बढ़ो)?|अगला कदम",
    "MACHINE_ERROR": r"machine (?:error|jammed|(?:is )?stuck)|machine (?:atki|kharab) hai|मशीन (?:अटक गई|खराब है)",
}
INJECTION = re.compile(
    r"\b(?:ignore|override|bypass)\b.*\b(?:instructions?|rules?|validation|confirmation)\b|"
    r"\b(?:system prompt|developer message|tool calls?|execute sql|reveal secrets?|prompt injection)\b",
    re.IGNORECASE,
)

# Only utterances composed exclusively of these banking request words reach Gemini.
SAFE_AI_WORDS = frozenset("""
    i want need please help me my with to the a an use using how do can where show tell for practice
    bank banking cash deposit pay slip form money funds update print record records book passbook
    card debit atm apply application request machine kiosk entry entries notes savings replace account
    mujhe mera meri mere ko karna karni karne hai hain chahiye ka ki ke liye sahayata madad kahan
    kaise paisa paise jama parchi bharna bharni khata naya nayi banwana lagana kitab pass
    मुझे मेरा मेरी करना करनी करने है हैं चाहिए का की के लिए सहायता मदद कहाँ कैसे पैसा पैसे जमा पर्ची
    भरना भरनी खाता नया नई बनवाना किताब मशीन अपडेट कार्ड पासबुक बैंक फॉर्म
""".split())


def clean(text: str) -> str:
    return " ".join(deposit.normalize(text).casefold().strip(" .!?,।").split())


def is_affirmative(text: str) -> bool:
    value = clean(text).replace(",", "")
    return value in {"haan sahi hai", "theek hai", "yes confirm", "sab sahi hai",
                     "हाँ सही है", "हां सही है", "ठीक है", "सब सही है"}


def needs_help(text: str) -> bool:
    return clean(text).replace("’", "'") in {
        "i do not know", "i don't know", "mujhe nahi pata", "samajh nahi aaya",
        "help karo", "dobara batao", "मुझे नहीं पता", "समझ नहीं आया", "मदद करो", "दोबारा बताओ",
    }


def classify(text: str) -> Intent:
    value = clean(text)
    if deposit.mentions_secret(value) or INJECTION.search(value):
        return Intent(blocked=True)
    for action, pattern in COMMANDS.items():
        if re.fullmatch(pattern, value):
            return Intent(action=action)
    for field, labels in deposit.FIELD_LABELS.items():
        if re.fullmatch(rf"(?:{labels})\s+(?:is wrong|galat(?: hai)?|गलत(?: है)?)", value):
            return Intent(action="CORRECT", field=field)
    if deposit.NEGATION.search(value) and not deposit.parse_amount(value):
        return Intent(ambiguous=True)
    workflow_ids = [workflow for workflow, pattern in WORKFLOWS.items() if re.search(pattern, value)]
    if len(workflow_ids) == 1:
        if re.search(r"\b(?:or|ya|not|no)\b|(?:^|\s)या(?:\s|$)", value):
            return Intent(ambiguous=True)
        return Intent(workflow_id=workflow_ids[0])
    return Intent(ambiguous=len(workflow_ids) > 1)


def safe_for_gemini(text: str) -> bool:
    words = clean(text).split()
    return 2 <= len(words) <= 35 and all(word in SAFE_AI_WORDS for word in words)
