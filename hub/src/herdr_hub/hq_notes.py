"""A project's specs from its notes folder in hq (~/<hq>/<project>/specs/*.md, hq being git/hq
unless the board config sets it), read on the machine its coordinator runs on, where they are
freshest."""

import re
import shlex
import unicodedata
from typing import Any

from herdr_hub.remote import HcError, Remote

Row = dict[str, Any]

SEPARATOR = "\x1e"
MAX_SPEC_CHARS = 60_000
STATUS = re.compile(r"^\s*(?:\*\*)?status(?:\*\*)?\s*:\s*\**\s*([a-z]+)", re.IGNORECASE | re.MULTILINE)
TITLE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
# Mirrors DEFAULT_HQ in mods/projects/hq.js.
DEFAULT_HQ = "git/hq"


def project_slug(name: str) -> str:
    """Mirrors projectSlug in mods/projects/hq.js."""
    plain = "".join(c for c in unicodedata.normalize("NFD", name) if not "\u0300" <= c <= "\u036f")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def parse_specs(output: str) -> list[Row]:
    specs = []
    for chunk in output.split(SEPARATOR)[1:]:
        path, _, body = chunk.partition("\n")
        status = STATUS.search(body)
        title = TITLE.search(body)
        specs.append({
            "file": path.strip(),
            "title": title.group(1).strip() if title else path.strip().rsplit("/", 1)[-1].removesuffix(".md"),
            "status": status.group(1).lower() if status else "draft",
            "body": body[:MAX_SPEC_CHARS],
        })
    return sorted(specs, key=lambda spec: (spec["status"] != "draft", spec["status"] == "done", spec["file"]))


async def read_specs(remote: Remote, machines: list[str], name: str, hq: str = DEFAULT_HQ) -> list[Row]:
    slug = project_slug(name)
    if not slug:
        return []
    command = (
        f'cd "$HOME"/{shlex.quote(f"{hq}/{slug}/specs")} 2>/dev/null || exit 0; '
        f'for f in *.md; do [ -f "$f" ] || continue; printf "{SEPARATOR}specs/%s\\n" "$f"; cat "$f"; done'
    )
    for machine in machines:
        try:
            result = await remote.shell(machine, command, timeout=20)
        except HcError:
            continue
        if result.code == 0:
            return parse_specs(result.stdout)
    return []
