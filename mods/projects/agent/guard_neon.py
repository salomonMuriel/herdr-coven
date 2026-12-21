"""Neon rules for the run guard: dev branches may be deleted and migrated, production ones never.

Production is a project's default branch or any protected branch. A branch delete, reset or
restore is checked with `neonctl branches get`; set-default is refused. A drizzle push or migrate is checked by its database URL: localhost
passes, and a Neon host passes once its endpoint is found on a branch that isn't production, from
each project's endpoint and branch listings in the Neon API (with neonctl's own login). When a
check can't run, the call is refused.
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from guard_paths import HOME
from guard_shell import option_values

API = "https://console.neon.tech/api/v2"
CREDENTIALS = os.path.join(HOME, ".config", "neonctl", "credentials.json")
CACHE = os.path.join(HOME, ".cache", "herdr-coven", "neon-endpoints.json")
CACHE_SECONDS = 600
TIMEOUT = 20
NEON_HOST = re.compile(r"^(ep-[a-z0-9-]+?)(-pooler)?\.[a-z0-9.-]*neon\.tech$")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
URL_NAME = re.compile(r"(DATABASE_URL|POSTGRES_URL)", re.IGNORECASE)
ENV_FILES = (".env.local", ".env.development.local", ".env.development", ".env")
PASSED_OPTIONS = ("--project-id", "--api-key", "--config-dir", "--context-file")

# Branch commands that wipe or replace a branch's data: allowed on dev branches only.
OVERWRITES = {"delete", "reset", "restore"}
DELETE_PRODUCTION = "That Neon branch is production (the project's default or a protected branch); deleting, resetting or restoring it is the person's call."
DELETE_UNCHECKED = "Couldn't check with neonctl that this Neon branch isn't production, so it isn't deleted, reset or restored unattended."
SET_DEFAULT = "Changing a Neon project's default branch changes production; that's the person's call."
DRIZZLE_REMOTE = "drizzle-kit push or migrate on another machine waits for the person; its localhost and env files aren't checked here."
DOTENV_TOOLS = {"dotenv", "dotenvx", "env-cmd"}
DOTENV_OPTIONS = ("-e", "-f", "--file", "--env-file")
NEON_DELETES = "Deleting Neon projects, databases, roles or computes is the person's call."
DRIZZLE_PRODUCTION = "drizzle-kit push or migrate against a production Neon branch waits for the person; use a dev branch."
DRIZZLE_UNCHECKED = ("Couldn't confirm that this database is a Neon dev branch or localhost ({detail}), so drizzle-kit "
                     "push or migrate doesn't run unattended. Point DATABASE_URL at a Neon dev branch.")


def neonctl():
    return shutil.which("neonctl") or shutil.which("neon")


def is_neon(words):
    return os.path.basename(words[0]) in ("neonctl", "neon")


def neon_parts(words):
    """The positional words after the binary: ["branches", "delete", "x"]."""
    parts, skip = [], False
    for word in words[1:]:
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = "=" not in word and word not in ("--no-color", "--no-analytics")
        else:
            parts.append(word)
    return parts


def passed_options(words):
    kept = []
    for index, word in enumerate(words):
        for option in PASSED_OPTIONS:
            if word == option and index + 1 < len(words):
                kept += [option, words[index + 1]]
            elif word.startswith(option + "="):
                kept.append(word)
    return kept


def run_neonctl(args, folder):
    tool = neonctl()
    if not tool:
        raise RuntimeError("neonctl not found")
    result = subprocess.run([tool, *args], cwd=folder if folder and os.path.isdir(folder) else None,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"neonctl exited {result.returncode}")
    return result.stdout


def check_neon(words, folder):
    """The reason to refuse a neonctl call, or None."""
    parts = neon_parts(words)
    branch_command = parts[:1] in (["branches"], ["branch"])
    if branch_command and parts[1:2] == ["set-default"]:
        return SET_DEFAULT
    if branch_command and parts[1:2] and parts[1] in OVERWRITES:
        return check_branch(words, parts, folder)
    return NEON_DELETES if any(w in ("delete", "rm") for w in parts) else None


def check_branch(words, parts, folder):
    if len(parts) < 3:
        return DELETE_UNCHECKED
    try:
        branch = json.loads(run_neonctl(["branches", "get", parts[2], *passed_options(words), "-o", "json"], folder))
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
        return DELETE_UNCHECKED
    if not isinstance(branch, dict) or "default" not in branch:
        return DELETE_UNCHECKED
    return DELETE_PRODUCTION if branch.get("default") or branch.get("protected") else None


def runs_drizzle_change(words):
    """ssh's own words hold its remote command, which is judged on its own."""
    if os.path.basename(words[0]) == "ssh":
        return False
    tool = next((i for i, w in enumerate(words) if os.path.basename(w) == "drizzle-kit"), None)
    return tool is not None and any(w.split(":")[0] in ("push", "migrate") for w in words[tool + 1:])


def named_env_files(runs):
    """Env files the call loads itself: source/. and dotenv-style -e options."""
    files = []
    for words in runs:
        name = os.path.basename(words[0])
        if name in ("source", ".") and len(words) > 1:
            files.append(words[1])
        elif name in DOTENV_TOOLS:
            files += [value for _, value in option_values(words, DOTENV_OPTIONS)]
    return files


def env_file_urls(folder, names=ENV_FILES):
    urls = []
    for name in names:
        try:
            with open(os.path.join(folder, os.path.expanduser(name))) as handle:
                lines = handle.read().splitlines()
        except OSError:
            continue
        for line in lines:
            key, _, value = line.strip().removeprefix("export ").partition("=")
            if value and URL_NAME.search(key):
                urls.append(value.strip().strip("'\""))
    return urls


def database_urls(words, call, folders):
    """Every URL drizzle may connect with. A URL set in the call wins over the env files dotenv
    loads by default and over the environment, as dotenv doesn't override what is set."""
    named_files = named_env_files(call["runs"])
    urls = [value for _, value in option_values(words, ("--url",))]
    urls += [value for key, value in call["assignments"] if URL_NAME.search(key)]
    urls += [url for folder in folders for url in env_file_urls(folder, named_files)]
    if any(URL_NAME.search(key) for key, _ in call["assignments"]):
        return urls
    urls += [url for folder in folders for url in env_file_urls(folder)]
    return urls + [value for key, value in os.environ.items() if URL_NAME.search(key) and value]


def api_token():
    if os.environ.get("NEON_API_KEY"):
        return os.environ["NEON_API_KEY"]
    run_neonctl(["me", "-o", "json"], None)
    with open(CREDENTIALS) as handle:
        return json.load(handle)["access_token"]


def api_get(path, token):
    request = urllib.request.Request(f"{API}{path}", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)


def project_endpoints(project_id, token):
    """Endpoint id -> whether it serves a production branch, for one project."""
    branches = api_get(f"/projects/{project_id}/branches", token)["branches"]
    production = {b["id"] for b in branches if b.get("default") or b.get("protected")}
    endpoints = api_get(f"/projects/{project_id}/endpoints", token)["endpoints"]
    return {e["id"]: e["branch_id"] in production for e in endpoints}


def fetch_endpoints():
    token = api_token()
    orgs = [o["id"] for o in api_get("/users/me/organizations", token).get("organizations", [])]
    projects = [p["id"] for org in orgs for p in api_get(f"/projects?org_id={org}&limit=400", token)["projects"]]
    with ThreadPoolExecutor(max_workers=8) as pool:
        listings = list(pool.map(lambda p: project_endpoints(p, token), projects))
    return {endpoint: production for listing in listings for endpoint, production in listing.items()}


def cached_endpoints():
    try:
        with open(CACHE) as handle:
            cached = json.load(handle)
        return cached["endpoints"] if time.time() - cached["at"] < CACHE_SECONDS else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def known_endpoints(endpoint):
    """Endpoint id -> production, fetched again when the cache doesn't have this endpoint yet (a new dev branch)."""
    cached = cached_endpoints()
    if cached is not None and endpoint in cached:
        return cached
    endpoints = fetch_endpoints()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w") as handle:
        json.dump({"at": time.time(), "endpoints": endpoints}, handle)
    return endpoints


def url_verdict(url, lookup):
    """None when the URL is a dev database, else the reason to refuse."""
    host = (urlsplit(url).hostname or "").lower()
    if host in LOCAL_HOSTS:
        return None
    match = NEON_HOST.match(host)
    if not match:
        return DRIZZLE_UNCHECKED.format(detail=f"{host or 'no host'} isn't Neon or localhost")
    endpoints = lookup(match.group(1))
    if match.group(1) not in endpoints:
        return DRIZZLE_UNCHECKED.format(detail=f"{match.group(1)} isn't in any Neon project neonctl can list")
    return DRIZZLE_PRODUCTION if endpoints[match.group(1)] else None


def check_drizzle(words, call, folders):
    if not runs_drizzle_change(words):
        return None
    if words in call["remote"]:
        return DRIZZLE_REMOTE
    urls = database_urls(words, call, folders)
    if not urls:
        return DRIZZLE_UNCHECKED.format(detail="no DATABASE_URL found")
    try:
        return next((reason for reason in (url_verdict(url, known_endpoints) for url in urls) if reason), None)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return DRIZZLE_UNCHECKED.format(detail=f"the Neon lookup failed: {error}")
