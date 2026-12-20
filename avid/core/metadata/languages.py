"""Language codes from book metadata ('en', 'eng', 'en-US', 'English') to names."""

from __future__ import annotations

# ISO 639-1 code → (English name, ISO 639-2 codes, bibliographic and terminological).
_LANGUAGES = {
    "ar": ("Arabic", "ara"),
    "bn": ("Bengali", "ben"),
    "bg": ("Bulgarian", "bul"),
    "ca": ("Catalan", "cat"),
    "zh": ("Chinese", "chi zho"),
    "hr": ("Croatian", "hrv"),
    "cs": ("Czech", "cze ces"),
    "da": ("Danish", "dan"),
    "nl": ("Dutch", "dut nld"),
    "en": ("English", "eng"),
    "eo": ("Esperanto", "epo"),
    "et": ("Estonian", "est"),
    "fi": ("Finnish", "fin"),
    "fr": ("French", "fre fra"),
    "de": ("German", "ger deu"),
    "el": ("Greek", "gre ell"),
    "gu": ("Gujarati", "guj"),
    "he": ("Hebrew", "heb"),
    "hi": ("Hindi", "hin"),
    "hu": ("Hungarian", "hun"),
    "is": ("Icelandic", "ice isl"),
    "id": ("Indonesian", "ind"),
    "ga": ("Irish", "gle"),
    "it": ("Italian", "ita"),
    "ja": ("Japanese", "jpn"),
    "kn": ("Kannada", "kan"),
    "ko": ("Korean", "kor"),
    "la": ("Latin", "lat"),
    "lv": ("Latvian", "lav"),
    "lt": ("Lithuanian", "lit"),
    "ms": ("Malay", "may msa"),
    "ml": ("Malayalam", "mal"),
    "mr": ("Marathi", "mar"),
    "ne": ("Nepali", "nep"),
    "nb": ("Norwegian", "nob"),
    "no": ("Norwegian", "nor"),
    "fa": ("Persian", "per fas"),
    "pl": ("Polish", "pol"),
    "pt": ("Portuguese", "por"),
    "pa": ("Punjabi", "pan"),
    "ro": ("Romanian", "rum ron"),
    "ru": ("Russian", "rus"),
    "sa": ("Sanskrit", "san"),
    "sr": ("Serbian", "srp"),
    "sk": ("Slovak", "slo slk"),
    "sl": ("Slovenian", "slv"),
    "es": ("Spanish", "spa"),
    "sw": ("Swahili", "swa"),
    "sv": ("Swedish", "swe"),
    "tl": ("Tagalog", "tgl"),
    "ta": ("Tamil", "tam"),
    "te": ("Telugu", "tel"),
    "th": ("Thai", "tha"),
    "tr": ("Turkish", "tur"),
    "uk": ("Ukrainian", "ukr"),
    "ur": ("Urdu", "urd"),
    "vi": ("Vietnamese", "vie"),
    "cy": ("Welsh", "wel cym"),
}
_NAMES: dict[str, str] = {}
for _code, (_name, _long) in _LANGUAGES.items():
    _NAMES[_code] = _name
    _NAMES[_name.casefold()] = _name
    for _alias in _long.split():
        _NAMES[_alias] = _name
# Codes that mean "no language" or "several".
_NONE = {"", "und", "zxx", "mul", "unknown"}


def language_name(code: str | None) -> str:
    """English name of a language code, or '' when unknown or unset.

    Region and script parts are ignored ('en-GB' is English); an unknown code is
    shown as written, upper-cased ('XX').
    """
    value = (code or "").strip().replace("_", "-")
    base = value.split("-")[0].casefold()
    if base in _NONE:
        return ""
    return _NAMES.get(base) or _NAMES.get(value.casefold()) or value.upper()
