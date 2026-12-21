"""Where the paths in a guarded call lead."""
import os

HOME = os.path.expanduser("~")
TEMP_ROOTS = ["/tmp", "/private/tmp", "/var/folders", os.environ.get("TMPDIR", "/tmp")]


def inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def in_temp(path):
    return any(inside(path, t) for t in TEMP_ROOTS if t)


def resolve(token, cwd):
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(token)))
