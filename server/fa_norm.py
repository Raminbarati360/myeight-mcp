"""Persian text normalization shared by index builder and query pipeline."""

import re

ARABIC_YE = re.compile("[يۍ]")
ARABIC_KAF = re.compile("[كڪ]")
DIACRITICS = re.compile("[\u064b-\u065f\u0670\u0640\u0651]")
ZWNJ = "\u200c"
PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def fa_norm(text: str) -> str:
    """Normalize Persian/Arabic text for consistent FTS indexing and queries."""
    if not text:
        return ""
    text = text.replace(ZWNJ, " ")
    text = ARABIC_YE.sub("ی", text)
    text = ARABIC_KAF.sub("ک", text)
    text = DIACRITICS.sub("", text)
    text = text.translate(PERSIAN_DIGITS)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ؤ", "و")
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()
