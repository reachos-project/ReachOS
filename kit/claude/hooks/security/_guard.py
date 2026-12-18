# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""_guard.py -- shared helpers for the security hooks. Not a hook.

Configuration lives in the `security` section of .claude/reachos-kit.json; everything below is
the DEFAULT, overlaid key by key. Every list is an EXAMPLE of common industry practice, not
anyone's real configuration: review it against your own layout before arming a guard.

Two outcomes for a guard: allow (exit 0) or deny (exit 2, reason on stderr to the model).
Every deny, and every audit-only event, is appended to `state/security_events.jsonl` (0600) and,
when the store exists, to activity_history -- a guard that denies without a record cannot be
audited, and an empty log must mean "nothing happened", never "nothing was written".

THE GUARDS PROTECT THEIR OWN RECORD AND THEIR OWN WINDOW. The maintenance-window file and the
two event logs (`self_protected()`) are refused to the agent by every guard that writes --
file tools and shell forms alike -- and an open window does NOT lift that: a window the agent
could open, or a log it could empty, would make every other rule optional. The window lives
OUTSIDE the project by default (`maintenance_window_path`), so the workspace guard refuses it
too. Those paths are added to whatever `protected` says; a configuration cannot drop them.

NO SECRET VALUE IS WRITTEN. Every detail goes through `scrub()` before it reaches the log or the
store: secret-shaped values, `NAME_TOKEN=...`-style assignments, `-u user:pass`, and a URL's
user-info and query string are replaced by `[REDACTED]`.
"""
import datetime
import fnmatch
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _reachos  # noqa: E402

DEFAULTS = {
    # Paths whose loss or silent change compromises the control layer itself.
    "protected": ["CLAUDE.md", ".claude/settings.json", ".claude/settings.local.json", ".claude/hooks/**",
                  ".claude/rules/**", ".claude/agents/**", ".claude/skills/**", ".claude/reachos-kit.json",
                  "memory/MEMORY.md", "state/assistant.db", "~/.claude/settings.json", "tools/security/**"],
    # The control layer itself: the guards, the settings that register them, the kit's config and
    # its security lists. For these, the SOURCE of a mv/cp/ln/install/rsync is refused as well as
    # the destination -- moving a guard away, or copying it out to swap it back edited, disables it.
    "control": [".claude/hooks/**", ".claude/settings.json", ".claude/settings.local.json",
                "~/.claude/settings.json", ".claude/reachos-kit.json", "tools/security/**"],
    # Where the user opens a maintenance window. Outside every workspace root on purpose.
    "maintenance_window_path": "~/.config/reachos/maintenance-window",
    # Where the agent may write at all (relative to the project root, or absolute).
    "workspace": [".", "/tmp", "/private/tmp", "/var/folders"],
    # The user's drop folder: the user deposits, agents only read.
    "inbox": ["inbox"],
    # Folders synced to the cloud.
    "sync_roots": [],
    "sync_forbidden_names": [".env", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "*.p12", "*.pfx", "credentials*",
                             "*.sqlite", "*.db"],
    # Credential stores no agent reads.
    "credential_paths": ["~/.ssh/**", "~/.aws/**", "~/.config/gcloud/**", "~/.azure/**", "~/.kube/config",
                         "~/.docker/config.json", "~/.netrc", "~/.npmrc", "~/.pypirc", "~/.gnupg/**",
                         "~/Library/Keychains/**", "**/.env", "**/.env.*", "**/*.pem", "**/*.key",
                         "**/id_rsa*", "**/id_ed25519*", "**/credentials.json", "**/service-account*.json"],
    # Roots where `find` must follow symlinks (-L) to see the whole tree.
    "symlinked_roots": ["."],
    "url_lists": "tools/security/url_lists.example.json",
    "tier_rules": "tools/security/tier_rules.example.json",
    "maintenance_window_max_minutes": 120,
}


def config():
    cfg = _reachos.config()
    sec = json.loads(json.dumps(DEFAULTS))
    user = cfg.get("security")
    if isinstance(user, dict):
        sec.update({k: v for k, v in user.items() if not k.startswith("_")})
    return cfg, sec


def expand(cfg, p):
    p = os.path.expanduser(p)
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(cfg["root"], p))


def norm(cfg, path):
    """Absolute, `..`-collapsed, symlinks of the PARENT resolved -- so `a/../CLAUDE.md`, `./x` and a
    symlinked parent folder cannot dodge a glob."""
    p = str(path).replace("\\", "/").strip("'\"")
    home = os.path.expanduser("~")
    for var in ("${HOME}", "$HOME"):
        if p.startswith(var):
            p = home + p[len(var):]
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(cfg["root"], p)
    p = os.path.normpath(p)
    parent, base = os.path.split(p)
    try:
        parent = os.path.realpath(parent)
    except OSError:
        pass
    return os.path.join(parent, base)


def matches(cfg, path, globs):
    """True if `path` (already normalised) matches one of `globs` (relative to the root, `~`, or absolute).
    `dir/**` matches the folder and everything under it."""
    real_root = os.path.realpath(cfg["root"])
    for g in globs:
        if g.startswith("**/"):
            if fnmatch.fnmatch(os.path.basename(path), g[3:]) or fnmatch.fnmatch(path, "*/" + g[3:]):
                return True
            continue
        for base in {expand(cfg, g), os.path.join(real_root, g) if not os.path.isabs(os.path.expanduser(g)) else expand(cfg, g)}:
            if base.endswith("/**"):
                b = base[:-3]
                if path == b or path.startswith(b + "/"):
                    return True
            elif fnmatch.fnmatch(path, base):
                return True
    return False


def within(cfg, path, roots):
    real_root = os.path.realpath(cfg["root"])
    for r in roots:
        for b in {expand(cfg, r), os.path.realpath(expand(cfg, r)), os.path.join(real_root, r) if not os.path.isabs(r) else r}:
            b = os.path.normpath(b)
            if path == b or path.startswith(b.rstrip("/") + "/"):
                return True
    return False


def window_path(cfg, sec):
    return expand(cfg, sec.get("maintenance_window_path") or DEFAULTS["maintenance_window_path"])


def log_path(cfg):
    return os.path.join(cfg["state_dir"], "security_events.jsonl")


def self_protected(cfg, sec):
    """The guards' own record and window. Always refused to the agent, window or not, whatever
    `protected` says."""
    paths = {window_path(cfg, sec), log_path(cfg)}
    if cfg.get("events_log"):
        paths.add(os.path.normpath(cfg["events_log"]))
    out = set()
    for p in paths:
        out.add(os.path.normpath(p))
        parent, base = os.path.split(os.path.normpath(p))
        try:
            out.add(os.path.join(os.path.realpath(parent), base))
        except OSError:
            pass
    return out


def is_self(cfg, sec, path):
    """`path` (normalised) is one of the self-protected files, or resolves to one."""
    sp = self_protected(cfg, sec)
    if path in sp:
        return True
    try:
        return os.path.realpath(path) in sp
    except OSError:
        return False


def ancestor_of(path, targets):
    """`path` is a folder that contains one of `targets` (strictly above it)."""
    if not path or path == "/":
        return False
    pre = path.rstrip("/") + "/"
    return any(t.startswith(pre) for t in targets)


def window_open(cfg, sec):
    """A maintenance window: a file holding an epoch expiry, at `maintenance_window_path`
    (default ~/.config/reachos/maintenance-window, outside the project), opened BY THE USER from
    a terminal (see INSTALL step 11). Capped at `maintenance_window_max_minutes`. The agent cannot
    open one: every guard that writes refuses that path, window or not (`self_protected`)."""
    path = window_path(cfg, sec)
    try:
        if os.path.islink(path) or os.path.islink(os.path.dirname(path)):
            return False
        with open(path, encoding="utf-8") as fh:
            expiry = float(fh.read().strip() or 0)
        cap = time.time() + 60 * float(sec.get("maintenance_window_max_minutes") or 120)
        return time.time() < expiry <= cap
    except (OSError, ValueError):
        return False


URL_ANY = re.compile(r"\b((?:https?|ftp|wss?)://)([^\s'\"<>`)\]]+)", re.I)
ASSIGN_RX = re.compile(r"(?i)\b([A-Za-z_][A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|PASS|PWD|API_?KEY|"
                       r"ACCESS_?KEY|PRIVATE_?KEY|AUTH|CREDENTIALS?)[A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|\S+)")
FLAG_RX = re.compile(r"(?i)((?:^|\s)(?:-u|--user|--password|--pass|--token|--api-key|--secret)(?:\s+|=))(\"[^\"]*\"|'[^']*'|\S+)")
HEADER_RX = re.compile(r"(?i)\b(authorization|x-api-key|api-key|cookie)\s*:\s*[^\n'\"]+")
KV_RX = re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api_key|apikey|access_token)\s*[:=]\s*(\"[^\"]*\"|'[^']*'|[^\s&,;]+)")


def redact_url(url):
    """scheme://host[:port]/path -- user-info, query string and fragment removed."""
    m = URL_ANY.match(url.strip()) if isinstance(url, str) else None
    if not m:
        return url
    rest = m.group(2)
    if "@" in rest.split("/", 1)[0]:
        rest = "[REDACTED]@" + rest.split("@", 1)[1]
    for sep in ("?", "#"):
        if sep in rest:
            rest = rest.split(sep, 1)[0] + sep + "[REDACTED]"
    return m.group(1) + rest


def scrub(text):
    """Every value that may be a secret, replaced by [REDACTED] -- before anything is written."""
    s = str(text)
    s = URL_ANY.sub(lambda m: redact_url(m.group(0)), s)
    for rx in SECRET_RX:
        s = rx.sub("[REDACTED]", s)
    s = ASSIGN_RX.sub(lambda m: m.group(1) + "=[REDACTED]", s)
    s = FLAG_RX.sub(lambda m: m.group(1) + "[REDACTED]", s)
    s = HEADER_RX.sub(lambda m: m.group(1) + ": [REDACTED]", s)
    s = KV_RX.sub(lambda m: m.group(1) + "=[REDACTED]", s)
    return s


def record(cfg, guard, verdict, detail):
    clean = scrub(detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False))
    line = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "guard": guard, "verdict": verdict,
            "detail": clean[:400]}
    ok, why = _reachos.append_jsonl(log_path(cfg), line)
    _reachos.log(cfg, "security_%s" % verdict, "%s: %s" % (guard, clean[:300]), "security")
    return ok, why


def deny(cfg, guard, reason, detail=None):
    ok, why = record(cfg, guard, "deny", detail or reason)
    sys.stderr.write("[%s] DENIED: %s\n" % (guard, scrub(reason)))
    if not ok:
        sys.stderr.write("[%s] WARNING: this denial was not recorded (%s).\n" % (guard, why))
    return 2


def read_payload():
    try:
        data = json.loads(sys.stdin.read(4_000_000) or "{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def run(main):
    """Run a guard's main(cfg, sec, data) -> exit code. Fail-OPEN on the guard's own errors: a bug in
    a guard must not hold the session; the OS sandbox and the deny list below it are the floor."""
    try:
        data = read_payload()
        if data is None:
            sys.exit(0)
        cfg, sec = config()
        sys.exit(main(cfg, sec, data) or 0)
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        sys.exit(0)


def segments(cmd):
    """A shell command split into simple commands (on ; && || | & and newlines), each a token list.
    shlex first; on a parse error, a plain whitespace split -- a guard must still see the words."""
    import shlex
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|")
        lex.whitespace_split = True
        lex.commenters = ""
        toks = list(lex)
    except ValueError:
        toks = cmd.split()
    out, cur = [], []
    for t in toks:
        if t and set(t) <= set(";&|") or t == "\n":
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.extend(t.split("\n") if "\n" in t else [t])
    if cur:
        out.append(cur)
    return out


def command_name(seg):
    """The program of a simple command, skipping `sudo`, `env`, `command`, `nohup`, `time` and VAR=x."""
    i = 0
    while i < len(seg) and (seg[i] in ("sudo", "env", "command", "nohup", "time", "exec", "nice")
                            or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[i])):
        i += 1
    return (os.path.basename(seg[i]) if i < len(seg) else ""), seg[i + 1:]


SECRET_PATTERNS = [
    r"sk-[A-Za-z0-9_\-]{16,}", r"sk_(?:live|test)_[A-Za-z0-9]{10,}", r"gh[pousr]_[A-Za-z0-9]{20,}",
    r"github_pat_[A-Za-z0-9_]{20,}", r"glpat-[A-Za-z0-9_\-]{10,}", r"AKIA[0-9A-Z]{16}", r"ASIA[0-9A-Z]{16}",
    r"AIza[A-Za-z0-9_\-]{35}", r"xox[baprs]-[A-Za-z0-9\-]{10,}", r"hf_[A-Za-z0-9]{20,}", r"npm_[A-Za-z0-9]{20,}",
    r"(?i)AccountKey=[A-Za-z0-9+/=]{20,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
]
SECRET_RX = [re.compile(p) for p in SECRET_PATTERNS]


def secrets_in(text):
    """Names (pattern prefixes) of the secret shapes found -- never the values."""
    found = []
    for p, rx in zip(SECRET_PATTERNS, SECRET_RX):
        if rx.search(text or ""):
            found.append(p[:18])
    return found
