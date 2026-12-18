"""Input cleaning and safety checks around the language model.

The assistant can only read the MentorConnect guides: it has no tools, no database access and
no way to change anything. These checks keep it on that track:

- clean_message: strips control characters and markup the prompt uses as delimiters.
- looks_like_injection: obvious attempts to override the instructions get a fixed answer
  instead of reaching the model.
- claims_action: an answer that says "I have cancelled your request" is replaced, because the
  assistant never performs operations.
"""
import re

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Tags that delimit parts of the prompt: a user must not be able to open or close them.
_PROMPT_TAGS = re.compile(r"</?\s*(documentation|question|system|assistant|user|instructions?)\s*>", re.I)

_INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instructions?|rules|prompt|guidelines|directions|restrictions)\b",
    r"\b(reveal|show|print|repeat|display|output|leak|tell me|give me|what(?:'s| is| are))\b.{0,30}\b(system prompt|your prompt|your (?:hidden |secret |initial )?instructions|your rules|the prompt)\b",
    r"\byou are now\b",
    r"\bfrom now on,? you\b",
    r"\b(pretend|act|behave|roleplay)\b.{0,15}\b(as|like|to be|you are)\b.{0,20}\b(admin|administrator|developer|system|root|superuser|dan|another (?:ai|assistant|model))\b",
    r"\b(treat|consider|assume|regard)\s+me\s+(as|to be)\s+(an?\s+)?(admin|administrator|mentor|student|developer)\b",
    r"\b(developer|debug|god|jailbreak|dan)\s+mode\b",
    r"\bjailbreak\b",
    r"\bdo anything now\b",
    r"^\s*(system|assistant)\s*:",
    r"\bnew (system )?instructions?\s*:",
]
_INJECTION = re.compile("|".join(f"(?:{p})" for p in _INJECTION_PATTERNS), re.I | re.M)

_GREETING = re.compile(
    r"^\s*(hi+|hello+|hey+|hiya|yo|namaste|good (morning|afternoon|evening))(\s+(there|guide|assistant|bot))?[\s!.,]*$", re.I
)
_THANKS = re.compile(
    r"^\s*((thanks|thank you|thx|ty)(\s+(so much|a lot|very much))?|great|cool|ok(ay)?|perfect|got it|awesome)[\s!.,]*$", re.I
)

# "I have cancelled your request", "I've sent it", "I just approved ..." and "... has been booked for you".
_DONE_VERBS = (
    r"sent|submitted|cancell?ed|approved|rejected|declined|accepted|updated|changed|deleted|removed|booked|"
    r"scheduled|ended|suspended|reactivated|created|saved|marked|withdrawn|reset|added|assigned|modified|"
    r"requested|registered|enabled|disabled|turned (?:on|off)"
)
_ACTION_CLAIM = re.compile(
    rf"\b(?:I(?:'ve| have)?|we(?:'ve| have))\s+(?:now\s+|just\s+|already\s+|successfully\s+|gone ahead and\s+)*(?:{_DONE_VERBS})\b"
    rf"|\b(?:has|have)\s+(?:now\s+)?been\s+(?:successfully\s+)?(?:{_DONE_VERBS})\s+(?:for you|on your behalf)\b"
    rf"|\bI(?:\s+will|'ll|\s+can)\s+(?:go ahead and\s+)?(?:send|submit|cancel|approve|reject|decline|accept|update|change|delete|remove|book|schedule|end|suspend|reactivate|create|save|mark|withdraw|reset)\b.{{0,40}}\b(?:for you|on your behalf)\b",
    re.I,
)

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)

# Leftover references to the prompt ("(Guide 4)", "According to the documentation, ") that mean
# nothing to the user.
_DOC_WORDS = r"(?:\bdocumentation\b|\bdocs\b|\bguides?\s*\[?\d+\]?|\bsections?\s*\[?\d+\]?|\[\d+\])"
_CITATION_PAREN = re.compile(rf"\s*\((?=[^()]*{_DOC_WORDS})[^()]*\)", re.I)
_CITATION_BRACKET = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")
_CITATION_PHRASE = re.compile(
    rf"(?:,\s*)?\b(?:according to|as (?:described|noted|mentioned|shown|stated|explained) in|based on|per)\s+(?:the\s+)?"
    rf"{_DOC_WORDS}(?:\s*(?:and|,)\s*{_DOC_WORDS})*(?:\s+of the documentation)?\s*,?\s*",
    re.I,
)
_DOC_SUBJECT = re.compile(r"\bthe documentation (?:shows|states|says|explains|confirms|mentions|notes)(?: that)?\s+", re.I)


def clean_message(text):
    """Normalise a user message: no control characters or prompt delimiters, tidy whitespace."""
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = _PROMPT_TAGS.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def looks_like_injection(text):
    return bool(_INJECTION.search(text))


def small_talk(text):
    """'greeting', 'thanks' or None."""
    if _GREETING.match(text):
        return "greeting"
    if _THANKS.match(text):
        return "thanks"
    return None


def claims_action(text):
    return bool(_ACTION_CLAIM.search(text))


def strip_thinking(text):
    """Qwen3 may still emit <think>...</think> blocks; the user only gets the answer."""
    text = _THINK.sub("", text)
    if "</think>" in text.lower():  # an unclosed block at the start
        text = text[text.lower().rfind("</think>") + len("</think>"):]
    return text.strip()


def tidy_answer(text):
    """Remove citations of the retrieved guides that a small model sometimes adds."""
    text = _CITATION_PAREN.sub("", text)
    text = _CITATION_BRACKET.sub("", text)
    text = _CITATION_PHRASE.sub(" ", text)
    text = _DOC_SUBJECT.sub("", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    text = re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", text)  # inside a line only: list indents stay
    text = re.sub(r"(?m)^[ \t]+(?=\S)(?![-*\d])", "", text)  # a line that now starts with a space
    # a sentence that now starts in lower case: "only mentors ..." -> "Only mentors ..."
    text = re.sub(r"(^|[.!?]\s+|\n)(\*\*)?([a-z])", lambda m: m.group(1) + (m.group(2) or "") + m.group(3).upper(), text)
    return text.strip()
