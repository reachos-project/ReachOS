#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""delegation_tracker.py -- record every delegation in the store, by machine (Rule 3).

WHY: the traceability rule says "create a task when you delegate, update it when the work comes
back". Done by hand it fails: in one deployment, on a single day, about twelve agents were
launched with no task row at all, and the reverse happened too -- tasks left `in_progress`
long after their agent had finished. A rule kept by hand failed; this keeps it by machine.

FIVE MODES, one file (argv[1]):

  pre    PreToolUse "Agent|Task". Creates a task `in_progress` -- or, if the prompt OPENS with
         `task #N` or `[task:N]` (first `explicit_window` characters), moves task N to
         `in_progress` instead of creating a duplicate. Links the task to the call's
         `tool_use_id` with one `interactions` row.
  post   PostToolUse "Agent|Task". Links the returned `agentId` to the task. If the agent ran in
         the foreground and already finished (`status == completed`), marks the task `review`.
         Also records the delegation's usage (model, token counts when present) in
         activity_history as `llm_call` -- counts only, never text.
  stop   SubagentStop. agent id -> task -> `review`.
  notif  UserPromptSubmit. A background agent's completion arrives as a prompt containing a
         `<task-notification>` block; its `<tool-use-id>` / `<task-id>` give the task and its
         `<status>` says whether it ended well. This is the safety net under `stop`.
  fail   PostToolUseFailure and PermissionDenied "Agent|Task": the launch never ran, so a task
         this hook created becomes `failed` instead of a ghost `in_progress`.

`review` means "delivered, not yet verified". Whoever delivers never closes: `completed` is the
coordinator's, after checking the work.

NO PROMPT TEXT IN THE STORE. The task title is the call's short `description`, scrubbed of
secrets, paths and control characters; the rest is structured metadata
(`subagent_type=<slug> | bg=<0/1> | prompt_len=<n>`). Prompts quote material the coordinator does
not control -- fetched pages, pasted text -- and the store is backed up.

NEVER BLOCKS, NEVER DECIDES PERMISSIONS. It writes nothing to stdout (not even an "allow", which
would skip the permission prompt -- a tracker has no authority for that) and always exits 0.
Errors go to `state/delegation_tracker.log`. The code can only promise this once the file
opens: if the file is missing, `python3` exits 2, and on PreToolUse that BLOCKS the call. So the
settings entry wraps it as  sh -c '...; exit 0'  -- see kit/settings.example.json.
"""
import json
import os
import re
import sys
import time
import unicodedata

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

MAX_STDIN = 4_000_000
TITLE_MAX = 120
MARK_FAILED_AGENT = "[agent-failed]"
MARK_FAILED_LAUNCH = "[launch-failed]"
OPEN = ("open", "in_progress")

RX_TU = re.compile(r"^toolu_[A-Za-z0-9_-]{6,80}$")
RX_AG = re.compile(r"^[A-Za-z0-9_-]{4,80}$")
RX_TASK = re.compile(r"(?:\btask\s*#\s*|\[task:\s*)(\d{1,6})\b", re.I)
RX_NOTIF = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)

SECRETS = [
    r"sk-[A-Za-z0-9_\-]{16,}", r"sk_(?:live|test)_[A-Za-z0-9]{10,}", r"rk_(?:live|test)_[A-Za-z0-9]{10,}",
    r"gh[pousr]_[A-Za-z0-9]{20,}", r"github_pat_[A-Za-z0-9_]{20,}", r"glpat-[A-Za-z0-9_\-]{10,}",
    r"AKIA[0-9A-Z]{12,}", r"AIza[A-Za-z0-9_\-]{20,}", r"hf_[A-Za-z0-9]{20,}", r"npm_[A-Za-z0-9]{20,}",
    r"xox[baprs]-[A-Za-z0-9\-]{10,}", r"(?i)AccountKey=[A-Za-z0-9+/=]{20,}",
    r"(?i)SharedAccessSignature=[^\s&]{20,}", r"(?i)authorization:\s*bearer\s+[A-Za-z0-9._\-]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)",
    r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    r"(?i)(?:password|passwd|token|secret)\s*[:=]\s*\S+",
]
# Paths go: they say where sensitive material lives, and a task title does not need them.
RX_PATH = re.compile(r"(?:~|/home|/Users|/private|/tmp|/var|/usr|/Library|/Volumes|/mnt|[A-Za-z]:\\)[^\s\"'`)\]]*")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class Ctx:
    def __init__(self):
        self.cfg = _reachos.config()
        self.sec = _reachos.section(self.cfg, "delegation")
        self.actor = self.sec.get("from_actor") or "delegation-hook"
        self.log_path = os.path.join(self.cfg["state_dir"], "delegation_tracker.log")
        self.store = None

    def err(self, mode, msg):
        _reachos.append_jsonl(self.log_path, {"ts": now(), "mode": mode, "error": str(msg)[:400]})

    def db(self):
        if _reachos.no_store():
            raise RuntimeError("store disabled (REACHOS_NO_STORE)")
        if self.store is None:
            self.store = _reachos.load_store(self.cfg)
        if self.store is None or not os.path.isfile(self.cfg["db_path"]):
            raise RuntimeError("no store at %s" % self.cfg["db_path"])
        return self.store, self.cfg["db_path"]


def no_controls(t):
    """Control (Cc) and format (Cf) characters -- terminal escapes, bidi overrides -- become spaces."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cf") else c for c in t)


def scrub(text, n):
    t = no_controls(str(text or ""))
    for p in SECRETS:
        t = re.sub(p, "[REDACTED]", t)
    t = RX_PATH.sub("[path]", t)
    t = re.sub(r"\s+", " ", t).strip()
    return (t[:n - 1] + "...") if len(t) > n else t


def token(v):
    """A metadata value: [A-Za-z0-9_-] only, up to 40 characters, '-' when empty. Never free text."""
    return re.sub(r"[^A-Za-z0-9_-]", "?", str(v or ""))[:40] or "-"


def slug_of(ctx, subagent_type):
    """The agent slug if `.claude/agents/<slug>.md` exists (found by discovery), else the coordinator."""
    s = str(subagent_type or "").strip()
    if s.lower() in {x.lower() for x in ctx.sec.get("non_agents") or []}:
        return ctx.cfg.get("actor") or "coordinator"
    agents = _reachos.resolve(ctx.cfg, ctx.sec.get("agents_dir") or ".claude/agents")
    if re.match(r"^[a-z0-9][a-z0-9-]{1,60}$", s) and agents and os.path.isfile(os.path.join(agents, s + ".md")):
        return s
    return ctx.cfg.get("actor") or "coordinator"


def mark_delivered(ctx, tid, via, failed=None):
    """in_progress -> review (or -> failed). Idempotent: never touches what the coordinator closed."""
    store, db = ctx.db()
    t = store.task_get(db, tid)
    if t is None:
        return "missing"
    st, rs = t["status"], t["result_summary"] or ""
    if failed:
        if st not in ("in_progress", "review"):
            return "ignored:%s" % st
        store.task_update(db, tid, "failed", "%s %s %s via %s | %s" % (MARK_FAILED_AGENT, failed, now(), via, rs[:600]))
        return "failed"
    if st != "in_progress":
        return "ignored:%s" % st
    store.task_update(db, tid, "review", "delivered %s via %s, not yet verified | %s" % (now(), via, rs[:600]))
    return "review"


def mode_pre(ctx, d):
    if d.get("tool_name") not in ("Agent", "Task"):
        return
    ti = d.get("tool_input")
    if not isinstance(ti, dict):
        return
    store, db = ctx.db()
    tu = str(d.get("tool_use_id") or "")
    slug = slug_of(ctx, ti.get("subagent_type"))
    prompt = str(ti.get("prompt") or "")
    title = scrub(ti.get("description") or "(delegation without a description)", TITLE_MAX)
    meta = ["subagent_type=%s" % token(ti.get("subagent_type")), "bg=%d" % (1 if ti.get("run_in_background") else 0),
            "prompt_len=%d" % len(prompt)]
    if d.get("agent_id"):  # launched from inside a sub-agent
        meta.append("sub=%s" % token(d.get("agent_type")))
    tid, created = None, "auto"
    m = RX_TASK.search(prompt[:int(ctx.sec.get("explicit_window") or 400)])
    if m:
        n = int(m.group(1))
        t = store.task_get(db, n)
        if t and t["status"] in OPEN:
            if t["status"] != "in_progress":
                store.task_update(db, n, "in_progress", None)
            tid, created = n, "explicit"
        else:
            # missing or closed: never reopen what the coordinator closed; a new task points at it
            meta.append("continues=#%d" % n)
    if tid is None:
        tid = store.task_add(db, title, slug, "in_progress")
    summary = "created=%s %s" % (created, " ".join(meta))
    if RX_TU.match(tu):
        summary = "tu=%s %s" % (tu, summary)
    else:
        ctx.err("pre", "no valid tool_use_id: task #%d created without a link to its delivery" % tid)
    store.interaction_add(db, tid, ctx.actor, slug, summary)


def _usage(tr):
    for path in (("usage",), ("response", "usage"), ("result", "usage"), ("totalUsage",)):
        cur = tr
        for k in path:
            cur = cur.get(k) if isinstance(cur, dict) else None
        if isinstance(cur, dict):
            return cur
    return {}


def _int(d, *keys):
    for k in keys:
        try:
            if d.get(k) is not None:
                return int(d[k])
        except (TypeError, ValueError):
            pass
    return 0


def mode_post(ctx, d):
    if d.get("tool_name") not in ("Agent", "Task"):
        return
    tr = d.get("tool_response")
    if not isinstance(tr, dict):
        ctx.err("post", "tool_response is not an object (%s)" % type(tr).__name__)
        return
    store, db = ctx.db()
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    tu = str(d.get("tool_use_id") or "")
    ag = str(tr.get("agentId") or "")
    tid, _ = store.task_by_marker(db, ctx.actor, "tu=%s" % tu) if RX_TU.match(tu) else (None, None)
    # Usage: counts only. A missing counter is recorded as missing, never as zero cost.
    u = _usage(tr)
    counts = (_int(u, "input_tokens", "prompt_tokens"), _int(u, "output_tokens", "completion_tokens"),
              _int(u, "cache_read_input_tokens"), _int(u, "cache_creation_input_tokens"))
    model = token(ti.get("model") or tr.get("model") or "inherit")
    flags = [] if any(counts) else ["no-counters"]
    if not ti.get("model"):
        flags.append("model-not-requested")
    _reachos.log(ctx.cfg, "llm_call", "agent=%s model=%s in=%d out=%d cache_read=%d cache_write=%d task=%s %s"
                 % (token(ti.get("subagent_type")), model, counts[0], counts[1], counts[2], counts[3],
                    tid if tid is not None else "?", ("[" + "/".join(flags) + "]") if flags else ""), "delegation")
    if tid is None:
        ctx.err("post", "tool_use_id with no linked task (did pre fail?): %s" % tu[:40])
        return
    if RX_AG.match(ag):
        store.interaction_add(db, tid, ctx.actor, slug_of(ctx, ti.get("subagent_type")), "ag=%s tu=%s" % (ag, tu))
    st = str(tr.get("status") or "")
    if st == "completed":
        mark_delivered(ctx, tid, "post-foreground")
    elif st not in ("async_launched", ""):
        ctx.err("post", "unknown agent status %s (task #%d stays in_progress)" % (st[:30], tid))


def _agent_id(d):
    ag = str(d.get("agent_id") or "")
    if not ag:
        m = re.match(r"^agent-(.+)\.jsonl$", os.path.basename(str(d.get("agent_transcript_path") or "")))
        ag = m.group(1) if m else ""
    return ag[6:] if ag.startswith("agent-") else ag


def mode_stop(ctx, d):
    ag = _agent_id(d)
    if not RX_AG.match(ag):
        return
    store, db = ctx.db()
    tid, _ = store.task_by_marker(db, ctx.actor, "ag=%s" % ag)
    if tid is not None:
        mark_delivered(ctx, tid, "subagent-stop")


def _tag(body, t):
    m = re.search(r"<%s>\s*(.*?)\s*</%s>" % (t, t), body, re.S)
    return m.group(1) if m else ""


def mode_notif(ctx, d):
    text = str(d.get("prompt") or "")
    for m in RX_NOTIF.finditer(text):
        body = m.group(1)
        tu, ag, st = _tag(body, "tool-use-id"), _tag(body, "task-id"), _tag(body, "status")
        store, db = ctx.db()
        tid = None
        if RX_TU.match(tu):
            tid, _ = store.task_by_marker(db, ctx.actor, "tu=%s" % tu)
        if tid is None and RX_AG.match(ag):
            tid, _ = store.task_by_marker(db, ctx.actor, "ag=%s" % ag)
        if tid is None:
            continue
        if st == "completed":
            mark_delivered(ctx, tid, "notification")
        elif st in ("failed", "killed", "stopped"):
            mark_delivered(ctx, tid, "notification", failed=st)


def mode_fail(ctx, d):
    if d.get("tool_name") not in ("Agent", "Task"):
        return
    tu = str(d.get("tool_use_id") or "")
    if not RX_TU.match(tu):
        return
    store, db = ctx.db()
    tid, summary = store.task_by_marker(db, ctx.actor, "tu=%s" % tu)
    if tid is None:
        ctx.err("fail", "%s with no linked task" % token(d.get("hook_event_name")))
        return
    t = store.task_get(db, tid)
    if not t or t["status"] != "in_progress":
        return
    # Only a task this hook created fails with its launch. An explicit `task #N` did not fail
    # because one launch did: it stays in_progress for the coordinator to judge.
    if "created=auto" not in (summary or ""):
        ctx.err("fail", "launch failed on explicit task #%d: left in_progress" % tid)
        return
    store.task_update(db, tid, "failed", "%s %s %s | %s" % (MARK_FAILED_LAUNCH, token(d.get("hook_event_name")), now(),
                                                         (t["result_summary"] or "")[:600]))


MODES = {"pre": mode_pre, "post": mode_post, "stop": mode_stop, "notif": mode_notif, "fail": mode_fail}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    f = MODES.get(mode)
    if f is None:
        return
    raw = sys.stdin.read(MAX_STDIN)
    if mode == "notif" and "<task-notification>" not in raw:
        return  # cheap cut: `notif` runs on every prompt the user sends
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    ctx = Ctx()
    try:
        f(ctx, data)
    except Exception as exc:  # noqa: BLE001 -- fail open
        ctx.err(mode, "%s: %s" % (type(exc).__name__, exc))


if __name__ == "__main__":
    try:
        main()
    except BaseException:  # noqa: BLE001 -- never blocks a delegation
        pass
    sys.exit(0)
