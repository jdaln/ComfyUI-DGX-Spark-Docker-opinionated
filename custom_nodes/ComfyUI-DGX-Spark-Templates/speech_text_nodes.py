"""Split Sentences: text prepared for speech.

Split Sentences cuts a text into sentences, one list item each, so a text to
speech node speaks them one by one and stays within what it can say in one go.
A full stop after an abbreviation such as esim. or klo, inside a time such as
9.30 or after an ordinal such as 3. does not end a sentence. In dictation mode
each sentence is cut further at its commas.
"""

import re
import unicodedata

# ---------------------------------------------------------------------- sentences

ABBREVIATIONS_BY_LANGUAGE = {
    "fi": {"esim", "mm", "jne", "ns", "n", "ym", "yms", "tms", "ks", "vrt", "ts", "puh", "os", "s", "v", "klo", "ko",
           "huom", "nk", "ap", "ip", "ma", "ti", "ke", "to", "pe", "la", "su", "tri", "prof", "rva", "hra", "nti"},
    "sv": {"t.ex", "bl.a", "osv", "ca", "kl", "s.k", "dvs", "m.fl", "f.d", "nr", "jfr", "st"},
    "en": {"mr", "mrs", "ms", "dr", "prof", "st", "e.g", "i.e", "etc", "vs", "no", "approx", "jr", "sr"},
    "de": {"z.b", "bzw", "usw", "ca", "nr", "dr", "u.a", "d.h", "s"},
}
_END = re.compile(r"([.!?…]+[\"'”’)\]]*)(\s+)")


def split_sentences(text, language="fi", dictation=False, max_characters=300):
    """Sentences of text as a list; with dictation, each sentence cut at its commas."""
    known = ABBREVIATIONS_BY_LANGUAGE.get(language, set()) | ABBREVIATIONS_BY_LANGUAGE["en"]
    sentences = []
    for paragraph in re.split(r"\n\s*\n|\n(?=\s*[-*#]|\s*\d+[.)]\s)", text):
        paragraph = re.sub(r"^\s*(?:#+|[-*]|\d+[.)])\s+", "", paragraph.strip())
        paragraph = " ".join(paragraph.split())
        start = 0
        for match in _END.finditer(paragraph):
            before = paragraph[start:match.start()].split()
            word = before[-1].lower().rstrip(".") if before else ""
            after = paragraph[match.end():match.end() + 1]
            if match.group(1).startswith(".") and len(match.group(1)) == 1:
                if word in known or re.fullmatch(r"\w", word) and not word.isdigit():
                    continue  # an abbreviation or an initial
                if word.isdigit() and after and not after.isupper():
                    continue  # an ordinal such as 3. kerros
            if after and not (after.isupper() or after.isdigit() or after in "\"'“”‘’(-–—«"):
                continue
            sentences.append(paragraph[start:match.end()].strip())
            start = match.end()
        if paragraph[start:].strip():
            sentences.append(paragraph[start:].strip())
    out = []
    for sentence in sentences:
        pieces = re.split(r"(?<=[,;:])\s+", sentence) if dictation else [sentence]
        for piece in pieces:
            out.extend(_limit(piece, max_characters))
    if dictation:  # a chunk of one or two words is read together with the next
        merged = []
        for piece in out:
            if merged and len(merged[-1].split()) < 3 and not merged[-1].endswith((".", "!", "?")):
                merged[-1] = f"{merged[-1]} {piece}"
            else:
                merged.append(piece)
        out = merged
    return out


def _limit(text, max_characters):
    """Cut text longer than max_characters at a comma or semicolon, else at the space nearest the middle."""
    if len(text) <= max_characters:
        return [text]
    cuts = [m.end() for m in re.finditer(r"[,;:]\s", text)]
    middle = len(text) / 2
    cut = min(cuts, key=lambda c: abs(c - middle)) if cuts else None
    if cut is None or not 0.2 < cut / len(text) < 0.8:
        spaces = [m.start() for m in re.finditer(r"\s", text)]
        if not spaces:
            return [text]
        cut = min(spaces, key=lambda c: abs(c - middle))
    return _limit(text[:cut].strip(), max_characters) + _limit(text[cut:].strip(), max_characters)


LANGUAGE_CODES = {
    "albanian": "sq", "arabic": "ar", "chinese": "zh", "danish": "da", "dutch": "nl", "english": "en",
    "estonian": "et", "finnish": "fi", "french": "fr", "german": "de", "greek": "el", "hebrew": "he", "hindi": "hi",
    "italian": "it", "japanese": "ja", "korean": "ko", "kurdish": "ckb", "kurdish (sorani)": "ckb", "malay": "ms",
    "norwegian": "no", "persian": "fa", "persian (dari)": "prs", "dari": "prs", "polish": "pl", "portuguese": "pt",
    "russian": "ru", "somali": "so", "spanish": "es", "swahili": "sw", "swedish": "sv", "thai": "th",
    "tigrinya": "ti", "turkish": "tr", "ukrainian": "uk", "vietnamese": "vi", "suomi": "fi", "svenska": "sv",
}


def longest_speech_seconds(text):
    """The longest a spoken clip of text can be. A speech model that misses its stop token talks on for up to
    40 s; a clip longer than this has done so. Full-width characters count three times."""
    return 2.0 + 0.2 * sum(3 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def language_code(language):
    """'Finnish (fi)', 'Finnish' or 'fi' to fi."""
    name = language.strip().lower()
    if name in LANGUAGE_CODES:
        return LANGUAGE_CODES[name]
    match = re.search(r"\((\w+)\)\s*$", name)
    if match:
        return match.group(1)
    return name


class SplitSentences:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"multiline": True, "default": ""}),
                "language": ("STRING", {"default": "Finnish",
                                        "tooltip": "Name or code of the text's language; sets which abbreviations "
                                                   "do not end a sentence."}),
                "dictation": ("BOOLEAN", {"default": False,
                                          "tooltip": "Also cut each sentence at its commas, for dictation."}),
                "max_characters": ("INT", {"default": 300, "min": 40, "max": 2000,
                                           "tooltip": "Longer pieces are cut at a comma or a space. Chatterbox "
                                                      "speaks at most about 40 seconds in one go."}),
            },
        }

    RETURN_TYPES = ("STRING", "INT")
    RETURN_NAMES = ("sentences", "count")
    OUTPUT_IS_LIST = (True, False)
    FUNCTION = "split"
    CATEGORY = "text"
    DESCRIPTION = ("Cuts a text into sentences, one list item each, so a text to speech node speaks them one by "
                   "one. Abbreviations, times such as 9.30 and ordinals such as 3. do not end a sentence.")

    def split(self, text, language, dictation, max_characters):
        sentences = split_sentences(text, language_code(language), dictation, max_characters)
        if not sentences:
            raise ValueError("The text is empty.")
        return (sentences, len(sentences))


NODE_CLASS_MAPPINGS = {
    "SplitSentences": SplitSentences,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "SplitSentences": "Split Sentences",
}
