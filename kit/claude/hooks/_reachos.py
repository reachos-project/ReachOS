# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""_reachos.py -- shared helpers for the kit's hooks and tools.

Not a hook. Every hook in this folder imports it. It does three things only:
  * finds the project root (CLAUDE_PROJECT_DIR, else two levels above this file's folder);
  * reads <project>/.claude/reachos-kit.json and resolves its relative paths against the root;
  * logs to the store through tools/store.py, and never raises if the store is absent.

Nothing here talks to the network, and nothing here writes outside the paths the config names.
"""
import importlib.util
import json
import os

DEFAULTS = {
    "db_path": "state/assistant.db",
    "state_dir": "state",
    "compact_dir": "state/compact",
    "active_path": "ACTIVE.md",
    "memory_index_path": "memory/MEMORY.md",
    "warm_memory_dir": "memory",
    "narrative_log_path": "memory/narrative-log.md",
    "tools_dir": "tools",
    "shelf_max_kb": 64,
    "index_max_kb": 24,
    "summary_language": "English",
    "memory_agent": "knowledge-steward",
    "actor": "coordinator",
    "segment_gate": {
        "since": None,
        "launched_ttl_hours": 4,
        "free_tools": ["Agent", "Task", "Read", "ToolSearch", "AskUserQuestion"],
    },
    # wave 2 -- every section below is read only by the hook named in it
    "events_log": "state/gate_events.jsonl",
    "delegation": {
        "from_actor": "delegation-hook",
        "agents_dir": ".claude/agents",
        "non_agents": ["general-purpose", "fork", "explore", "claude", ""],
        "explicit_window": 400,
    },
    "language_gate": {
        "locale_file": None,
        "scope": ["projects/", "memory/", "docs/", "ACTIVE.md"],
        "exclude": ["/backups/", "/node_modules/", "/.git/", "/state/"],
        "min_letters": 300,
    },
    "claim_gate": {
        "registry_path": "memory/capability-registry.md",
        "registry_anchor": "Capability registry -- what this assistant can do",
        "enumeration_axis": True,
    },
    "shelf_gate": {"glyph": "⏳"},
    "trail": {"every": 5, "dir": "state/sessions"},
}

PATH_KEYS = ("db_path", "state_dir", "compact_dir", "active_path", "memory_index_path",
             "warm_memory_dir", "narrative_log_path", "tools_dir", "events_log")


def project_root():
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return os.path.abspath(env)
    # <root>/.claude/hooks/_reachos.py -> <root>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def config_path(root):
    """REACHOS_CONFIG (used by the probes to point at a throw-away copy), else <root>/.claude/reachos-kit.json."""
    return os.environ.get("REACHOS_CONFIG") or os.path.join(root, ".claude", "reachos-kit.json")


def config():
    """Defaults, overlaid by reachos-kit.json, with every path made absolute."""
    root = project_root()
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(config_path(root), encoding="utf-8") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            for k, v in user.items():
                if k.startswith("_"):
                    continue
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update({kk: vv for kk, vv in v.items() if not kk.startswith("_")})
                else:
                    cfg[k] = v
    except (OSError, ValueError):
        pass
    if os.environ.get("REACHOS_COMPACT_DIR"):
        cfg["compact_dir"] = os.environ["REACHOS_COMPACT_DIR"]
    if os.environ.get("REACHOS_DB"):
        cfg["db_path"] = os.environ["REACHOS_DB"]
    for k in PATH_KEYS:
        p = cfg.get(k)
        if isinstance(p, str) and not os.path.isabs(p):
            cfg[k] = os.path.join(root, p)
    cfg["root"] = root
    return cfg


def resolve(cfg, path):
    """A path from a nested config section, made absolute against the project root."""
    if not isinstance(path, str) or not path:
        return None
    return path if os.path.isabs(path) else os.path.join(cfg["root"], path)


def section(cfg, name):
    """A nested config section as a dict (empty if absent or malformed)."""
    v = cfg.get(name)
    return v if isinstance(v, dict) else {}


def append_jsonl(path, obj):
    """One JSON line, file created 0600. Returns (ok, reason). Never raises.

    O_NOFOLLOW: a symlink planted at the log's name is refused (ELOOP), never followed. Hooks run
    outside the tool sandbox, so following it would let whoever planted the link make the hook
    append to any file the user can write."""
    try:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, mode=0o700, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
        return True, None
    except Exception as exc:  # noqa: BLE001
        return False, "%s: %s" % (type(exc).__name__, exc)


def no_store():
    """Probes set REACHOS_NO_STORE=1 so that a test run never counts as real activity."""
    return os.environ.get("REACHOS_NO_STORE") == "1"


def load_store(cfg):
    """Import tools/store.py as a module, or return None if it is not installed."""
    path = os.path.join(cfg["tools_dir"], "store.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("reachos_store", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def log(cfg, action, summary, entity_type="system"):
    """Best effort. Returns True only if the row was written."""
    if no_store():
        return False
    try:
        store = load_store(cfg)
        if store is None or not os.path.isfile(cfg["db_path"]):
            return False
        store.log_activity(cfg["db_path"], cfg.get("actor") or "coordinator", action, summary[:1500], entity_type)
        return True
    except Exception:
        return False


# Handover file names: <first 8 chars of the session id>_<UTC stamp with microseconds>.md
HANDOVER_RE = r"^[0-9A-Za-z-]{8}_[0-9]{8}T[0-9]{6}\.[0-9]{6}Z\.md$"


def sid8(session_id):
    s = "".join(c for c in str(session_id) if c.isalnum() or c == "-")
    return (s + "--------")[:8]
