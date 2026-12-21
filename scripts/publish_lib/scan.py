"""Finds personal data in the files about to be published: the person's own names (machines,
hosts, projects, people) and anything shaped like an email, a tailnet address, a home folder or
a secret."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MIN_TERM = 3
EMAIL = re.compile(r"[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "users.noreply.github.com")
ALLOWED_EMAILS = {"noreply@anthropic.com", "git@github.com"}
TAILSCALE_IP = re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")
HOME_FOLDER = re.compile(r"/(?:home|Users)/([A-Za-z0-9._-]+)")
ALLOWED_HOMES = {"someone", "you", "user", "me", "s", "x", "runner", "jo", "alice", "bob", "shared", "linuxbrew"}
TAILNET = re.compile(r"\b[a-z0-9-]+\.([a-z0-9-]+)\.ts\.net\b")
ALLOWED_TAILNETS = {"your-tailnet", "tailnet", "example"}
SECRETS = {
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    "Anthropic key": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "API key": re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    "AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Slack token": re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    "Neon password": re.compile(r"\bnpg_[A-Za-z0-9]{10,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
CONNECTION_STRING = re.compile(r"postgres(?:ql)?://[^:@/\s]+:([^@\s]+)@")
PLACEHOLDER_PASSWORD = re.compile(r"^(?:<[^>]*>|\$\{?\w+\}?|%s|\{[^}]*\}|password|PASSWORD|pw|testpw|nope|secret|x+|\.\.\.|…)$")


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    kind: str
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.text}"


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def term_pattern(terms: set[str]) -> re.Pattern[str] | None:
    usable = sorted({plain(t).lower() for t in terms if len(t) >= MIN_TERM}, key=len, reverse=True)
    if not usable:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(t) for t in usable) + r")(?![A-Za-z0-9])", re.IGNORECASE)


def read_allowed(path: Path) -> set[str]:
    lines = (line.strip() for line in path.read_text().splitlines())
    return {line.lower() for line in lines if line and not line.startswith("#")}


def without_allowed(text: str, allowed: set[str]) -> str:
    """The line with allowed phrases blanked, so a name inside one doesn't count."""
    for phrase in allowed:
        if "/" in phrase or "." in phrase:
            text = re.sub(re.escape(phrase), " ", text, flags=re.IGNORECASE)
    return text


def line_hits(text: str, names: re.Pattern[str] | None, allowed: set[str]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    scrubbed = without_allowed(text, allowed)
    if names:
        found += [("name", m.group(0)) for m in names.finditer(plain(scrubbed)) if m.group(0).lower() not in allowed]
    for match in EMAIL.finditer(scrubbed):
        email = match.group(0).lower().rstrip(".")
        # user:password@host in a connection string is the next check's.
        in_url = match.start() > 0 and scrubbed[match.start() - 1] == ":"
        if not in_url and email not in ALLOWED_EMAILS and not email.endswith(ALLOWED_EMAIL_DOMAINS):
            found.append(("email", match.group(0)))
    found += [("tailnet address", m.group(0)) for m in TAILSCALE_IP.finditer(scrubbed)]
    found += [("home folder", m.group(0)) for m in HOME_FOLDER.finditer(scrubbed) if m.group(1).lower() not in ALLOWED_HOMES]
    found += [("tailnet name", m.group(0)) for m in TAILNET.finditer(scrubbed) if m.group(1) not in ALLOWED_TAILNETS]
    for kind, pattern in SECRETS.items():
        found += [(kind, m.group(0)[:12] + "…") for m in pattern.finditer(scrubbed)]
    for match in CONNECTION_STRING.finditer(scrubbed):
        if not PLACEHOLDER_PASSWORD.match(match.group(1)):
            found.append(("connection string with a password", match.group(0).split(":")[0] + "://…"))
    return found


def scan_text(path: str, text: str, names: re.Pattern[str] | None, allowed: set[str]) -> list[Hit]:
    hits = [Hit(path, 0, kind, found) for kind, found in line_hits(path, names, allowed)]
    for number, line in enumerate(text.splitlines(), 1):
        hits += [Hit(path, number, kind, found) for kind, found in line_hits(line, names, allowed)]
    return hits


def names_pattern(terms: set[str], allowed: set[str]) -> re.Pattern[str] | None:
    return term_pattern({t for t in terms if t.lower() not in allowed})


def scan_tree(root: Path, files: list[str], terms: set[str], allowed: set[str]) -> list[Hit]:
    names = names_pattern(terms, allowed)
    hits: list[Hit] = []
    for relative in files:
        data = (root / relative).read_bytes()
        if b"\0" in data[:8192]:
            hits += scan_text(relative, "", names, allowed)
            continue
        hits += scan_text(relative, data.decode("utf-8", errors="replace"), names, allowed)
    return hits
