from __future__ import annotations

import re
from typing import List, Tuple

from ..models import Severity
from ._text import mask_code
from .base import Rule

_EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9][\w.+-]*@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})(?![\w-])")
_RESERVED = ("example.com", "example.org", "example.net", "example.edu", "test.com", "domain.com", "email.com",
             "yourcompany.com", "company.com", "localhost", "invalid", "test")
_IBAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?(?![A-Za-z0-9])")
_CARD = re.compile(r"(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])")
_PHONE = re.compile(r"(?<![\w.+-])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)[ .-]?)?\d{2,4}(?:[ -]\d{2,4}){2,4}(?![\w-])")


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def iban_ok(value: str) -> bool:
    s = value.replace(" ", "").upper()
    if not 15 <= len(s) <= 34 or not s[:2].isalpha() or not s[2:4].isdigit():
        return False
    moved = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in moved)
    return int(num) % 97 == 1


def _mask(raw: str) -> str:
    compact = re.sub(r"[\s-]", "", raw)
    return "..." + compact[-2:] if len(compact) > 4 else "..."


class PiiInPrompt(Rule):
    id = "PL017"
    name = "pii-in-prompt"
    description = ("Flags literal personal data: e-mail addresses, phone numbers, IBANs and credit-card "
                   "numbers (Luhn-checked).")
    default_severity = Severity.WARNING
    rationale = ("Personal data baked into a prompt file is sent to the model provider, logged, and committed "
                 "to version control. Pass it in at run time through variables, and only when needed.")
    bad = "Send the invoice to jane.doe@acme-corp.io, tel +49 151 2345 6789."
    good = "Send the invoice to {{customer_email}}."
    options = {"ignore_emails": ([], "E-mail domains or addresses that are fine to keep (e.g. support@yourco.com).")}

    def check(self, prompt, options=None):
        opts = self.resolve_options(options)
        ignore = {x.lower() for x in opts["ignore_emails"]}
        text = mask_code(prompt.text)
        found: List[Tuple[int, int, str]] = []
        taken: List[Tuple[int, int]] = []

        def add(start, end, label):
            if any(a < end and start < b for a, b in taken):
                return
            taken.append((start, end))
            found.append((start, end, label))

        for m in _EMAIL.finditer(text):
            domain = m.group(1).lower()
            if (domain in _RESERVED or domain.endswith((".example", ".test", ".invalid", ".localhost"))
                    or m.group(0).lower() in ignore or domain in ignore):
                continue
            add(m.start(), m.end(), "e-mail address")
        for m in _IBAN.finditer(text):
            if iban_ok(m.group(0)):
                add(m.start(), m.end(), "IBAN")
        for m in _CARD.finditer(text):
            if luhn_ok(m.group(0)):
                add(m.start(), m.end(), "credit-card number")
        for m in _PHONE.finditer(text):
            raw = m.group(0)
            digits = re.sub(r"\D", "", raw)
            if not 9 <= len(digits) <= 15 or re.match(r"\d{4}-\d{2}-\d{2}$", raw):
                continue
            if not (raw.startswith("+") or raw.startswith("(") or re.search(r"[ -]", raw)):
                continue
            add(m.start(), m.end(), "phone number")
        return [self.make(prompt, a, b, "Possible %s in prompt (%s)." % (label, _mask(text[a:b])),
                          "Replace with a template variable and pass the real value at run time.")
                for a, b, label in sorted(found)]
