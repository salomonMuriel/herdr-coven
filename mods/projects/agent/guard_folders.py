"""The folder each command of a guarded call runs in, so `cd X && git …` and `git -C X …`
are judged by the same path."""
import os

from guard_paths import resolve
from guard_shell import SEPARATORS, has_subshell, parse_shell, shell_tokens, strip_heredocs

CHAIN_SEPARATORS = {"&&", "|", "|&"}
CHANGES_DIRECTORY = {"cd", "pushd", "popd"}
DIRECTORY_OPTIONS = ("-C", "--dir", "--directory")


def cd_starts_chain(tokens, index, previous):
    """A cd outside a pipeline, with && after it: it ran in this shell when what follows runs."""
    following = next((t for t in tokens[index + 1:] if t in SEPARATORS), "&&")
    return previous in (None, "&&") and following == "&&"


def follows_cd(command, runs):
    """A cd carries to later commands only in a top-level chain of && (pipes allowed after it)."""
    tokens = shell_tokens(strip_heredocs(command))
    if has_subshell(command):
        return False
    previous, at_start = None, True
    for index, token in enumerate(tokens):
        if token in SEPARATORS:
            if token not in CHAIN_SEPARATORS:
                return False
            previous, at_start = token, True
            continue
        if at_start and os.path.basename(token) in CHANGES_DIRECTORY and not cd_starts_chain(tokens, index, previous):
            return False
        at_start = False
    top, _ = parse_shell(command)
    return sum(os.path.basename(w[0]) in CHANGES_DIRECTORY for w in top if w) == \
        sum(os.path.basename(w[0]) in CHANGES_DIRECTORY for w in runs)


def cd_target(words, where):
    """Where a cd goes, or None when it can't be told: a bare cd goes home."""
    if os.path.basename(words[0]) == "popd" or len(words) > 2:
        return None
    if len(words) == 1:
        return os.path.expanduser("~")
    target = os.path.expandvars(words[1])
    return None if target == "-" or "$" in target else resolve(target, where)


def possible_folders(command, runs, cwd):
    """For each command, the folders it may run in: one when every cd before it is certain,
    else the call's folder and every folder a cd so far named."""
    certain = follows_cd(command, runs)
    where, seen, folders = cwd, [cwd], []
    for words in runs:
        if os.path.basename(words[0]) in CHANGES_DIRECTORY:
            target = cd_target(words, where or cwd)
            if target:
                seen.append(target)
            where = target if certain and target else None
        folders.append([where] if where else list(dict.fromkeys(seen)))
    return folders


def directory_option(words):
    for index, word in enumerate(words):
        if word in DIRECTORY_OPTIONS and index + 1 < len(words):
            return words[index + 1]
        for option in DIRECTORY_OPTIONS[1:]:
            if word.startswith(option + "="):
                return word.split("=", 1)[1]
    return None


def command_targets(words, folders):
    """The folders a command acts in: its -C/--dir option resolved from each folder it may run in."""
    option = directory_option(words)
    if option is None:
        return folders
    return list(dict.fromkeys(resolve(option, folder) for folder in folders))
