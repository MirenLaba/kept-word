"""Custom check for the delete-files example.

A python check receives a context dict:
    root      - project root
    action    - the action name, e.g. "delete-files"
    params    - parameters from --param, or from the hook (for Bash: "command", "subject")
It returns True / False, or (bool, "explanation").
"""

# <YOUR_PROTECTED_FOLDERS>: folders that must never be touched by a delete.
PROTECTED = ["<YOUR_PROTECTED_FOLDER, e.g. records/>", ".git/"]


def not_protected(ctx):
    target = ctx["params"].get("subject") or ctx["params"].get("path") or ""
    if not target:
        return False, "no target given (use --param path=...)"
    hits = [p for p in PROTECTED if p and p in target.replace("\\", "/")]
    if hits:
        return False, "target touches protected folder(s): %s" % ", ".join(hits)
    return True, "target is outside protected folders"
