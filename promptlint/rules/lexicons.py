"""Multilingual vocabularies shared by rules (OZ-026).

Languages: en (English), tr (Turkish), de (German), es (Spanish), fr (French).
Rules accept a ``languages`` option listing the codes to use.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Pattern, Tuple

LANGUAGES = ("en", "tr", "de", "es", "fr")

#: Vague quantities (PL001).
VAGUE: Dict[str, Tuple[str, ...]] = {
    "en": ("some", "a few", "several", "etc.", "and so on", "and so forth", "as needed", "as necessary"),
    "tr": ("bazı", "birkaç", "birtakım", "çeşitli", "vb.", "vesaire", "falan filan", "ve benzeri",
           "gerektiğinde", "gerektiği kadar", "ve bunun gibi"),
    "de": ("einige", "ein paar", "mehrere", "diverse", "usw.", "etc.", "und so weiter", "bei bedarf",
           "nach bedarf", "und ähnliches"),
    "es": ("algunos", "algunas", "unos cuantos", "unas cuantas", "varios", "varias", "etc.",
           "y así sucesivamente", "según sea necesario", "según se necesite", "y demás"),
    "fr": ("quelques", "plusieurs", "divers", "diverses", "etc.", "et ainsi de suite", "au besoin",
           "si nécessaire", "selon les besoins", "et cetera"),
}

#: Negative-only markers (PL005), non-English (English stays in the rule itself).
NEGATION: Dict[str, Tuple[str, ...]] = {
    "en": (),
    "tr": ("asla", "hiçbir zaman", "yapmayın", "yapma", "etmeyin", "kullanmayın", "kullanma", "vermeyin", "verme", "söylemeyin", "söyleme",
           "yazmayın", "yazma", "eklemeyin", "ekleme", "yasaktır"),
    "de": ("niemals", "nie", "darf nicht", "dürfen nicht", "solltest nicht", "sollst nicht", "sollen nicht",
           "bitte nicht", "verwende nicht", "verwenden sie nicht"),
    "es": ("nunca", "jamás", "no debes", "no debe", "no uses", "no use", "no hagas", "no utilices",
           "no incluyas", "no digas", "no escribas"),
    "fr": ("ne jamais", "jamais", "ne pas", "ne fais pas", "ne dis pas", "n'utilise pas", "n'utilisez pas",
           "ne dois pas", "ne doit pas", "ne mentionne pas", "n'écris pas"),
}

#: Positive-alternative markers (PL005), non-English.
POSITIVE: Dict[str, Tuple[str, ...]] = {
    "en": (),
    "tr": ("bunun yerine", "yerine", "ancak", "fakat", "ama", "sadece", "yalnızca", "her zaman", "daima",
           "bunun dışında", "hariç"),
    "de": ("stattdessen", "sondern", "aber", "immer", "nur", "außer", "anstatt", "statt"),
    "es": ("en su lugar", "en vez de", "sino", "pero", "siempre", "solo", "sólo", "solamente", "excepto",
           "salvo"),
    "fr": ("plutôt", "au lieu de", "mais", "toujours", "seulement", "uniquement", "sauf", "à la place"),
}

#: Politeness filler (PL019): (phrase, safe_to_delete). Non-deletable phrases are flagged only.
FILLER: Dict[str, Tuple[Tuple[str, bool], ...]] = {
    "en": (
        ("please kindly", True), ("kindly please", True), ("I would like you to", True),
        ("I'd like you to", True), ("I want you to", True), ("I need you to", True),
        ("I was wondering if you could", True), ("if you could please", True), ("if you could", True),
        ("if you would please", True), ("if you would", True), ("feel free to", True),
        ("could you please", False), ("would you please", False), ("would you kindly", False),
        ("would you mind", False), ("thanks in advance", False), ("thank you in advance", False),
    ),
    "tr": (
        ("lütfen nazikçe", False), ("nazikçe rica", False), ("rica etsem", False), ("eğer mümkünse", False),
        ("mümkünse", False), ("rica ediyorum", False), ("rica ederim", False), ("önceden teşekkürler", False),
        ("şimdiden teşekkürler", False), ("yapabilir misin", False), ("yapabilir misiniz", False),
    ),
    "de": (
        ("wenn du könntest", False), ("wenn sie könnten", False), ("könntest du bitte", False),
        ("könnten sie bitte", False), ("ich möchte, dass du", False), ("ich möchte dass du", False),
        ("ich würde mich freuen, wenn", False), ("wärst du so nett", False), ("vielen dank im voraus", False),
        ("danke im voraus", False),
    ),
    "es": (
        ("si pudieras", False), ("si pudiera", False), ("si fuera posible", False), ("me gustaría que", False),
        ("quisiera que", False), ("te agradecería que", False), ("le agradecería que", False),
        ("podrías por favor", False), ("amablemente por favor", False), ("gracias de antemano", False),
    ),
    "fr": (
        ("si tu pouvais", False), ("si vous pouviez", False), ("je voudrais que tu", False),
        ("je voudrais que vous", False), ("j'aimerais que tu", False), ("j'aimerais que vous", False),
        ("pourriez-vous s'il vous plaît", False), ("pourrais-tu s'il te plaît", False),
        ("merci d'avance", False), ("veuillez bien", False),
    ),
}

#: Relative-time words (PL011).
RELATIVE_TIME: Dict[str, Tuple[str, ...]] = {
    "en": ("today", "currently", "latest", "this year", "this month", "this week", "recently", "nowadays",
           "right now", "at the moment", "these days", "as of now", "current year", "current date"),
    "tr": ("bugün", "şu anda", "şu an", "şimdilerde", "son zamanlarda", "geçenlerde", "bu yıl", "bu sene",
           "bu ay", "bu hafta", "güncel", "en son", "yakın zamanda", "şimdi"),
    "de": ("heute", "aktuell", "aktuelle", "aktuellen", "neueste", "neuesten", "zurzeit", "derzeit", "kürzlich",
           "in letzter zeit", "dieses jahr", "diesen monat", "diese woche", "im moment", "gerade jetzt"),
    "es": ("hoy", "actualmente", "recientemente", "reciente", "últimamente", "este año", "este mes",
           "esta semana", "en este momento", "ahora mismo", "hoy en día", "más reciente"),
    "fr": ("aujourd'hui", "actuellement", "récemment", "dernièrement", "cette année", "ce mois-ci",
           "cette semaine", "en ce moment", "de nos jours", "à l'heure actuelle", "le plus récent"),
}

#: Words that name a date/time variable, which makes relative time words acceptable (PL011).
DATE_VARIABLE_HINT = re.compile(
    r"date|today|now|time|year|month|day|current|timestamp|tarih|bugun|datum|heute|fecha|hoy|fecha|jour", re.I)


def selected(table: Dict[str, Tuple], languages: Optional[Iterable[str]] = None) -> List:
    """Concatenate the entries of ``table`` for the chosen language codes (default: all)."""
    langs = LANGUAGES if languages is None else tuple(str(x).lower() for x in languages)
    out: List = []
    for code in langs:
        out.extend(table.get(code, ()))
    return out


def phrase_regex(phrases: Iterable[str], flags: int = re.I) -> Optional[Pattern[str]]:
    """Compile phrases into one whole-word, whitespace-tolerant, longest-first regex (None if empty)."""
    uniq = sorted({p.strip() for p in phrases if p and p.strip()}, key=lambda p: (-len(p), p))
    if not uniq:
        return None
    parts = []
    for p in uniq:
        dot = p.endswith(".")
        core = re.escape(p.rstrip(".")).replace(r"\ ", r"\s+").replace("'", "['\u2019]").replace(r"\'", "['\u2019]")
        parts.append(core + (r"\.?" if dot else ""))
    return re.compile(r"(?<![\w])(?:" + "|".join(parts) + r")(?![\w])", flags)
