"""Removes private values from text before it leaves this computer.

It finds things that have a recognisable shape. It cannot find a name, a street address or a
password in an ordinary sentence, so it lowers the risk of an external provider and does not remove
it. That is why they are off by default. When in doubt it removes too much.
"""

import re

_LABEL = (
    r"(?<![\w-])([\w-]*(?:password|passwd|pwd|passphrase|credentials?|secret|token|api[_-]?key)(?:[_-][\w-]*)?"
    r"\\?[\"']?\s*[=:]\s*)"
)
# Other people choose this text. A pattern that could begin at every letter gets four times slower
# when a word gets twice as long, so each one may begin only where a word does.
_PATTERNS = (
    # Whole values come first, because the later patterns would leave a part of them.
    (
        re.compile(
            r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----(?:(?!-----)[\s\S])*"
            r"(?:-----END [A-Z ]{0,30}PRIVATE KEY-----)?"
        ),
        "[secret]",
    ),
    (re.compile(r"(?i)\b(authorization|(?:set-)?cookie)(\s*[=:]\s*)[^\n\"']+"), r"\1\2[secret]"),
    (re.compile(rf"(?i){_LABEL}\\\"[^\n]*?\\\""), r'\1\\"[secret]\\"'),  # JSON inside JSON
    # The last quotation mark may be missing, because long log lines are cut.
    (re.compile(rf"(?i){_LABEL}\"(?:\\.|[^\"\\\n])*\"?"), r'\1"[secret]"'),
    (re.compile(rf"(?i){_LABEL}'(?:\\.|[^'\\\n])*'?"), r"\1'[secret]'"),
    (re.compile(rf"(?i){_LABEL}[^\s\"'\\]+"), r"\1[secret]"),
    (re.compile(r"(?i)\bbearer\s+[\w.~+/=-]{8,}"), "Bearer [secret]"),
    (re.compile(r"(?<=://)[^/\s:]*:[^/\s]*(?=@)"), "[secret]"),  # user:password in an address
    (re.compile(r"\b(?:sk|pk|ghp|gho|github_pat|glpat|xox[abp])[-_][\w-]{12,}"), "[secret]"),
    (re.compile(r"\bAIza[\w-]{30,}"), "[secret]"),  # Google
    (re.compile(r"\bSG\.[\w-]{16,}\.[\w-]{16,}"), "[secret]"),  # SendGrid
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[secret]"),  # an AWS key
    (re.compile(r"(?<![\w-])eyJ[\w-]+\.[\w-]+\.[\w-]+"), "[secret]"),  # a signed web token
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "[secret]"),  # UUIDs have hyphens, so they are kept
    (re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<![\w.])\+\d[\d ()-]{7,}\d"), "[phone]"),
    (re.compile(r"(?<![\w.-])\(?0[2-478]\)?(?:[ -]?\d){8}\b"), "[phone]"),  # Australian
)


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
