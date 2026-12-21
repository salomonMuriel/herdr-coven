"""Shell parsing for the run guard: which commands a Bash call actually runs.

Rules look at the words of each simple command (after env assignments and wrappers like
nohup), inside `bash -c` strings and commands sent over ssh, so a word that only appears in
quoted text, a commit message or a heredoc body never counts as something being run.
"""
import os
import re
import shlex

SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", ";;", "|&"}
WRAPPERS = {"env", "time", "nohup", "exec", "command", "builtin", "nice", "timeout", "xargs", "setsid", "sudo", "npx", "pnpx", "bunx"}
# Wrapper options that take a value, so the value isn't read as the command.
WRAPPER_VALUE_OPTIONS = {
    "sudo": {"-u", "-g", "-U", "-C", "-h", "-p", "-r", "-t", "-T", "-D"},
    "nice": {"-n"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "xargs": {"-n", "-I", "-P", "-L", "-s", "-d", "-E", "-a"},
}
# Wrappers whose first positional word is a value: timeout's duration.
DURATION = re.compile(r"^\d+(\.\d+)?[smhd]?$")
ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
SHELLS = {"bash", "sh", "zsh", "dash"}
SSH_OPTIONS_WITH_VALUE = set("bcDEeFIiJLlmOopQRSWw")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def strip_heredocs(command):
    """Drops heredoc bodies; they are data fed to a command, not commands."""
    lines, kept, ending = command.split("\n"), [], None
    for line in lines:
        if ending is not None:
            if line.strip() == ending:
                ending = None
            continue
        kept.append(line)
        match = HEREDOC.search(line)
        if match:
            ending = match.group(2)
    return "\n".join(kept)


def shell_tokens(command):
    lexer = shlex.shlex(command.replace("\n", " ;\n"), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return []


def parse_shell(command):
    """Each simple command's words, and the files its > and >> redirections write."""
    segments, current, redirects = [], [], []
    tokens = shell_tokens(strip_heredocs(command))
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token in SEPARATORS:
            segments.append(current)
            current = []
        elif token.endswith(">") and set(token) <= set("&>|"):
            if index + 1 < len(tokens):
                redirects.append(tokens[index + 1])
            index += 1
        elif token.startswith("<"):
            index += 1
        elif not (token.isdigit() and index + 1 < len(tokens) and tokens[index + 1].endswith(">")):
            current.append(token)
        index += 1
    return [s for s in [*segments, current] if s], redirects


def has_subshell(command):
    """Whether the call opens a subshell, where a cd doesn't carry to what follows it."""
    return "(" in shell_tokens(strip_heredocs(command)) or "$(" in command or "`" in command


def unwrap(words):
    """The command a segment really runs, without assignments and wrappers in front."""
    while words:
        head = os.path.basename(words[0])
        if "=" in words[0] and not words[0].startswith("-"):
            words = words[1:]
        elif head in WRAPPERS:
            with_value = WRAPPER_VALUE_OPTIONS.get(head, set())
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in with_value else words[1:]
            if head == "timeout" and words and DURATION.match(words[0]):
                words = words[1:]
        else:
            return words
    return words


def assignments(command, depth=0):
    """Every NAME=value the call sets, in front of a command, with env or with export, also in bash -c."""
    found = []
    for segment in parse_shell(command)[0]:
        for word in segment:
            match = ASSIGNMENT.match(word)
            if match:
                found.append((match.group(1), match.group(2)))
            elif word not in ("env", "export"):
                break
        words = unwrap(segment)
        if depth < 3 and words and os.path.basename(words[0]) in SHELLS and "-c" in words[1:-1]:
            found.extend(assignments(words[words.index("-c") + 1], depth + 1))
    return found


def option_values(words, options):
    """(option, value) for each option given with its value, as `-o v` or `--option=v`."""
    found = []
    for index, word in enumerate(words):
        if word in options and index + 1 < len(words):
            found.append((word, words[index + 1]))
        found += [(o, word.split("=", 1)[1]) for o in options if o.startswith("--") and word.startswith(o + "=")]
    return found


def ssh_remote(words):
    """The remote command of an ssh call, or None when it only opens a session."""
    index = 1
    while index < len(words) and words[index].startswith("-"):
        flag = words[index]
        index += 2 if len(flag) == 2 and flag[1] in SSH_OPTIONS_WITH_VALUE else 1
    rest = words[index + 1:]
    return " ".join(rest) if rest else None


def commands(command, depth=0):
    """Every simple command the call runs, including nested bash -c and ssh commands."""
    found = []
    segments, _ = parse_shell(command)
    for segment in segments:
        words = unwrap(segment)
        if not words:
            continue
        found.append(words)
        name = os.path.basename(words[0])
        if depth > 3:
            continue
        if name in SHELLS and "-c" in words[1:-1]:
            found.extend(commands(words[words.index("-c") + 1], depth + 1))
        elif name == "ssh":
            remote = ssh_remote(words)
            if remote:
                found.extend(commands(remote, depth + 1))
    return found


def remote_commands(command):
    """The commands a call runs on another machine, over ssh."""
    found = []
    for words in commands(command):
        remote = ssh_remote(words) if os.path.basename(words[0]) == "ssh" else None
        if remote:
            found.extend(commands(remote))
    return found


def subcommand(words, skip_with_value=("-C", "-c")):
    """First non-option argument, skipping options that take a value (git -C dir, -c k=v)."""
    index = 1
    while index < len(words):
        word = words[index]
        if word in skip_with_value:
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word, words[index + 1:]
    return None, []


FILE_COMMANDS = {"rm", "mv", "cp", "tee", "touch", "mkdir", "ln", "chmod", "truncate", "install", "rsync", "sed", "perl"}
TARGET_IS_LAST = {"mv", "cp", "ln", "install", "rsync"}
HARMLESS_TARGETS = {"/dev/null", "/dev/stderr", "/dev/stdout"}


def file_targets(words):
    name = os.path.basename(words[0])
    if name not in FILE_COMMANDS:
        return []
    if name in ("sed", "perl") and not any(a.startswith("-i") for a in words[1:]):
        return []
    args = [a for a in words[1:] if not a.startswith("-")]
    if name in ("sed", "perl"):
        return args[-1:]
    return args[-1:] if name in TARGET_IS_LAST else args


def written_files(command, runs):
    """The files a call writes: its redirections and the targets of file commands."""
    _, redirects = parse_shell(command)
    targets = [t for t in redirects if t not in HARMLESS_TARGETS]
    for words in runs:
        targets.extend(file_targets(words))
    return targets
