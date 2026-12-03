"""Unicode-aware query normalization and grocery aliases."""

import re
import unicodedata

ALIASES = {
    "paalu": "milk",
    "పాలు": "milk",
    "दूध": "milk",
    "kandi pappu": "toor dal",
    "కంది పప్పు": "toor dal",
    "arhar dal": "toor dal",
    "పెరుగు": "curd",
    "dahi": "curd",
    "munagakaya": "drumstick",
    "మునగకాయ": "drumstick",
    "eggplant": "brinjal",
    "aubergine": "brinjal",
    "red lentils": "masoor dal",
    "panner": "paneer",
    "choclate": "chocolate",
    "chocolaate": "chocolate",
}


def normalize_text(value: object) -> str:
    """Normalize text, replacing whole-word aliases without substring matches."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    for alias in sorted(ALIASES, key=len, reverse=True):
        phrase = re.escape(alias).replace(r"\ ", r"[\W_]+")
        pattern = r"(?<!\w)" + phrase + r"(?!\w)"
        text = re.sub(pattern, ALIASES[alias], text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).strip()


def tokenize(value: object) -> list[str]:
    """Return Unicode-aware word tokens from normalized text."""
    return re.findall(r"\w+", normalize_text(value), flags=re.UNICODE)
