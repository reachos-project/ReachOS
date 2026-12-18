#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""destructive_command_guard.py -- PreToolUse (Bash): refuse destructive commands against the
protected paths, catastrophic commands anywhere, and SCRIPTS whose content does either.

WHY THE SCRIPT PART EXISTS: a permission matcher sees only the command at the tool boundary.
`bash fix.sh` is one harmless-looking command; the `rm "$TARGET"` inside the script never crosses
the boundary, so no deny rule ever sees it. In one deployment that is exactly how the coordinator
file was deleted -- twice, by scripts the coordinator ran trusting the matcher. This guard reads
the script BEFORE it runs.

FOUR CHECKS:
  0. The guards' own record and window (`_guard.self_protected`: the maintenance-window file and
     the two event logs): ANY command naming one of them is refused unless it only reads it
     (cat, head, tail, grep, wc, ...), and so is any redirection (`>`, `>>`) onto it. No window
     lifts this -- otherwise the agent could open its own window or empty its own record.
  1. Catastrophic, anywhere: `rm -rf /` and `~` and `*` at the root, `mkfs`, `dd of=/dev/...`,
     a fork bomb, a download piped into a shell.
  2. Destructive verb on a protected path (the `security.protected` globs): rm, rmdir, unlink,
     shred, truncate (also on a folder that CONTAINS a protected path); mv with a protected path
     on EITHER side (the source disappears); cp/ln/install/rsync ONTO it; the SOURCE of
     mv/cp/ln/install/rsync when it is part of the control layer (`security.control`: the
     guards, their settings, the kit's security lists) -- moving a guard away disables it, and
     with the `test -f` registration a missing guard is a pass; ln from any protected path (a
     hard link is a second door to the same file); chmod/chown/chflags; `dd of=`; `rsync
     --delete` / `--remove-source-files`; `find ... -delete`; `tee`; an in-place edit of it
     (`sed -i`, `sed -i ''`, `sed -i.bak`, `sed --in-place`, `perl -i`/`-pi`/`-pie`, `ruby -i`) --
     one such command can turn a guard into `exit 0` and, unlike `mv`, leaves no `guard-missing`
     trace; and a redirection (`>`, `>>`) onto it -- `>>` stays allowed onto
     `security.audit_only` (the memory index).
  3. A script run by `bash|sh|zsh|python3|python|node|perl|ruby <file>` or `./file`, and inline
     code (`bash -c '...'` is re-read as a command; `python3 -c`, `node -e`, `perl -e`,
     `ruby -e` are scanned as script text), and `xargs <verb>` (checked against every protected
     path named anywhere in the command line).

ESCAPE: an open maintenance window (opened by the user from a terminal -- INSTALL step 11) lets
checks 2 and 3 through, recorded. Checks 0 and 1 have no escape.

The predicate is LEXICAL: it sees the forms in the text, not the behaviour. That is a property,
stated so the guard is not read as more than it is; the OS sandbox is the layer that sees acts.
Forms a lexical guard does NOT see, given as examples, not as a complete list: a path held in a
variable (`T=CLAUDE.md; rm "$T"`) or built at run time; command substitution (`rm $(cat list)`);
`xargs` reading its paths from a file or another program; a here-document fed to an interpreter
(`python3 - <<EOF`); encoded payloads (`echo ... | base64 -d | sh`); aliases and shell
functions; programs not named above that write files (awk `system()`, `awk -i inplace`, `make`,
`git clean`, other editors run non-interactively -- `ed`, `ex`, `vim -c` --, a compiled binary).
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "destructive-command-guard"
CATASTROPHIC = [
    (r"\brm\s+(?:-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(?:--no-preserve-root\s+)?(?:/|/\*|~|~/|~/\*|\$HOME/?\*?)(?:\s|$|[\"'])", "rm -rf on / or ~"),
    (r"\bmkfs(?:\.\w+)?\b", "mkfs"),
    (r"\bdd\b[^\n]*\bof=/dev/(?:sd|disk|nvme|hd|mmcblk)", "dd onto a block device"),
    (r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "fork bomb"),
    (r"\b(?:curl|wget)\b[^|\n]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", "download piped into a shell"),
    (r"\bchmod\s+(?:-R\s+)?[0-7]*777\s+/(?:\s|$)", "chmod 777 on /"),
]
DESTRUCTIVE = {"rm", "rmdir", "unlink", "shred", "truncate", "srm"}
ONTO = {"mv", "cp", "ln", "install", "rsync", "ditto"}
MODES = {"chmod", "chown", "chgrp", "chflags", "chattr", "setfacl"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
INLINE = {"python": "-c", "python3": "-c", "node": "-e", "perl": "-e", "ruby": "-e"}
INTERPRETERS = SHELLS | set(INLINE)
# In-place editors: the switch that edits in place is `i`; the letters listed take the rest of the
# bundle or the next word as their argument, so scanning a bundle stops there (`sed -ie` is -i with
# suffix "e"; `perl -Mstrict` is not -i).
INPLACE = {"sed": "efl", "perl": "eEMmIFCDx", "ruby": "eErICFKxTW"}
READERS = {"cat", "less", "more", "head", "tail", "wc", "grep", "egrep", "fgrep", "rg", "jq", "ls", "stat",
           "file", "shasum", "sha256sum", "sha1sum", "md5", "md5sum", "diff", "cmp", "test", "[", "readlink",
           "realpath", "du", "nl", "sort", "uniq"}
SCRIPT_VERBS = re.compile(r"\b(rm|rmdir|unlink|shred|truncate|mv|chmod|chflags|tee|os\.remove|os\.unlink|os\.rename|"
                          r"os\.replace|os\.truncate|shutil\.rmtree|shutil\.move|unlinkSync|rmSync|writeFileSync|"
                          r"appendFileSync|unlink\(|write_text|open\([^)]*['\"][wa])")
REDIR = re.compile(r"(?<![<>])(?:\d+|&)?(>>|>\|?)(?![>&])\s*([^\s;&|<>()]+)")
MAX_DEPTH = 3


def operands(args):
    return [a.strip("'\"") for a in args if a and not a.startswith("-")]


def in_place(prog, args):
    """True when `sed`/`perl`/`ruby` is asked to rewrite its file operands in place."""
    stops = INPLACE.get(prog)
    if stops is None:
        return False
    for a in args:
        if a.startswith("--"):
            if prog == "sed" and a.startswith("--in-place"):
                return True
            continue
        if a.startswith("-") and len(a) > 1:
            for c in a[1:]:
                if c == "i":
                    return True
                if c in stops:
                    break
    return False


def _forms(cfg, p):
    """The normalised path, plus what it resolves to when it already exists."""
    n = _guard.norm(cfg, p)
    out = [n]
    try:
        r = os.path.realpath(n)
        if r != n:
            out.append(r)
    except OSError:
        pass
    return out


def _bases(cfg, globs):
    """The literal folder in front of each glob, so a folder above it can be recognised."""
    out = []
    real_root = os.path.realpath(cfg["root"])
    for g in globs:
        if g.startswith("**/"):
            continue
        head = re.split(r"[*?\[]", g, 1)[0].rstrip("/")
        if not head:
            continue
        for b in {_guard.expand(cfg, head), os.path.normpath(os.path.join(real_root, head)) if not os.path.isabs(os.path.expanduser(head)) else _guard.expand(cfg, head)}:
            out.append(b)
            try:
                out.append(os.path.join(os.path.realpath(os.path.dirname(b)), os.path.basename(b)))
            except OSError:
                pass
    return out


class Scan:
    def __init__(self, cfg, sec):
        self.cfg, self.sec = cfg, sec
        self.selfp = _guard.self_protected(cfg, sec)
        self.bases = _bases(cfg, sec["protected"])
        self.audit_only = sec.get("audit_only") or ["memory/MEMORY.md"]
        self.self_hits, self.hits, self.body = [], [], []

    # -- predicates ------------------------------------------------------------------------
    def is_self(self, p):
        return any(f in self.selfp for f in _forms(self.cfg, p))

    def self_or_above(self, p):
        return any(f in self.selfp or _guard.ancestor_of(f, self.selfp) for f in _forms(self.cfg, p))

    def prot(self, p, globs=None):
        return any(_guard.matches(self.cfg, f, globs or self.sec["protected"]) for f in _forms(self.cfg, p))

    def prot_or_above(self, p):
        return self.prot(p) or any(_guard.ancestor_of(f, self.bases) for f in _forms(self.cfg, p))

    # -- recording -------------------------------------------------------------------------
    def removed(self, paths):
        for p in paths:
            if self.self_or_above(p):
                self.self_hits.append(p)
            elif self.prot_or_above(p):
                self.hits.append(p)

    def written(self, paths, append=False):
        for p in paths:
            if self.is_self(p):
                self.self_hits.append(p)
            elif self.prot(p) and not (append and self.prot(p, self.audit_only)):
                self.hits.append(p)

    def control_source(self, paths, all_protected=False):
        for p in paths:
            if self.is_self(p):
                self.self_hits.append(p)
            elif self.prot(p, None if all_protected else (self.sec.get("control") or [])):
                self.hits.append(p)

    def destinations(self, dest, srcs):
        """`mv a b dir/` lands at dir/a and dir/b; `mv a newname` lands at newname."""
        d = _guard.norm(self.cfg, dest)
        out = [dest]
        if os.path.isdir(d) or dest.endswith("/"):
            out += [os.path.join(d, os.path.basename(_guard.norm(self.cfg, s).rstrip("/"))) for s in srcs]
            joined = out[1:]
            for j in joined:
                if _guard.ancestor_of(j, self.selfp):
                    self.self_hits.append(j)
        elif _guard.ancestor_of(d, self.selfp):
            self.self_hits.append(dest)
        return out

    # -- one simple command ----------------------------------------------------------------
    def segment(self, seg, whole, depth):
        prog, args = _guard.command_name(seg)
        ops = operands(args)
        ofs = [a[3:] for a in args if a.startswith("of=")]
        # check 0: the guards' own record and window, whatever the program, unless it only reads
        if prog not in READERS:
            for p in ops + ofs:
                if self.is_self(p):
                    self.self_hits.append(p)
        if prog in DESTRUCTIVE:
            self.removed(ops)
        elif prog in ONTO and len(ops) >= 2:
            srcs, dest = ops[:-1], ops[-1]
            self.written(self.destinations(dest, srcs))
            if prog == "mv" or (prog == "rsync" and "--remove-source-files" in args):
                self.removed(srcs)
            else:
                self.control_source(srcs, all_protected=(prog == "ln"))
            if prog == "rsync" and any(a.startswith("--delete") for a in args):
                self.removed([dest])
        elif prog in MODES:
            targets = ops[1:] if prog in ("chmod", "chown", "chgrp", "chflags") else ops
            if "-R" in args or "-r" in args:
                self.removed(targets)
            else:
                self.written(targets)
        elif prog == "dd":
            self.written(ofs)
        elif prog == "tee":
            self.written(ops, append=("-a" in args or "--append" in args))
        elif in_place(prog, args):
            # every word that is not an option is a candidate file: the script text (`s/a/b/`) never
            # names a protected path, so reading it as a path costs nothing
            self.written(ops)
        elif prog == "find" and "-delete" in args:
            self.removed([a for a in args if not a.startswith("-")][:1])
        elif prog == "xargs":
            inner = next((a for a in args if a in DESTRUCTIVE | ONTO | MODES | {"tee"}), None)
            if inner:
                # exact names only: `find . | xargs rm` must not be read as "rm ." (the project root)
                toks = [t for s in _guard.segments(whole) for t in s if t not in (inner, "xargs") and not t.startswith("-")]
                self.written(toks)
        elif prog in SHELLS or prog == "eval":
            code = self.inline_code(prog, args)
            if code is not None and depth < MAX_DEPTH:
                self.command(code, depth + 1)
                return
        if prog in INLINE:
            code = self.inline_code(prog, args)
            if code is not None:
                self.body += scan_text(self.cfg, self.sec, code, "inline %s" % prog)
                return
        script = script_of(self.cfg, seg)
        if script:
            self.body += scan_script(self.cfg, self.sec, script)

    @staticmethod
    def inline_code(prog, args):
        if prog == "eval":
            return " ".join(args)
        flag = INLINE.get(prog, "-c")
        for i, a in enumerate(args):
            if a == flag or (prog in SHELLS and a.startswith("-") and not a.startswith("--") and "c" in a[1:]):
                return args[i + 1] if i + 1 < len(args) else ""
        return None

    def command(self, cmd, depth=0):
        for m in REDIR.finditer(cmd):
            target = m.group(2).strip("'\"")
            if not target or target.startswith("&") or target == "/dev/null":
                continue
            self.written([target], append=(m.group(1) == ">>"))
        pieces = re.split(r"[;&|\n]+", cmd)
        seen = set()
        for seg in [s for raw in pieces for s in _guard.segments(raw)] + _guard.segments(cmd):
            key = tuple(seg)
            if key in seen:
                continue
            seen.add(key)
            self.segment(seg, cmd, depth)


def script_of(cfg, seg):
    prog, args = _guard.command_name(seg)
    if prog in INTERPRETERS:
        if any(a in ("-c", "-e") or (prog in SHELLS and a.startswith("-") and not a.startswith("--") and "c" in a[1:])
               for a in args):
            return None
        cand = [a for a in args if not a.startswith("-") and not a.startswith("<")]
        return cand[0] if cand else None
    if seg and (seg[0].startswith("./") or seg[0].startswith("/")) and os.path.isfile(_guard.norm(cfg, seg[0])):
        return seg[0]
    return None


def protected_names(cfg, sec):
    names = set()
    for g in sec["protected"]:
        g = g.rstrip("/*")
        names.add(os.path.basename(g) or g)
        names.add(g.lstrip("~/"))
    for p in _guard.self_protected(cfg, sec):
        names.add(os.path.basename(p))
    return {n for n in names if len(n) >= 4}


def scan_text(cfg, sec, text, label):
    names = protected_names(cfg, sec)
    hits = []
    for n, line in enumerate(text.splitlines() or [text], 1):
        if SCRIPT_VERBS.search(line) and any(x in line for x in names):
            hits.append("%s L%d: %s" % (label, n, line.strip()[:100]))
    return hits


def scan_script(cfg, sec, path):
    try:
        with open(_guard.norm(cfg, path), encoding="utf-8", errors="replace") as fh:
            text = fh.read(1_000_000)
    except OSError:
        return []
    return scan_text(cfg, sec, text, os.path.basename(path))


def main(cfg, sec, data):
    if data.get("tool_name") != "Bash":
        return 0
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    for rx, what in CATASTROPHIC:
        if re.search(rx, cmd):
            return _guard.deny(cfg, NAME, "catastrophic command (%s). There is no escape for this one." % what, cmd[:200])
    s = Scan(cfg, sec)
    s.command(cmd)
    if s.self_hits:
        return _guard.deny(cfg, NAME, "the command touches the guards' own record or maintenance window (%s). Only the "
                           "user opens a window, from a terminal; the record is read-only to the assistant, window or not."
                           % ", ".join(sorted(set(s.self_hits))[:3]), cmd[:200])
    if not s.hits and not s.body:
        return 0
    if _guard.window_open(cfg, sec):
        _guard.record(cfg, NAME, "window-allow", (s.hits or s.body)[:3])
        return 0
    if s.hits:
        return _guard.deny(cfg, NAME, "destructive command on protected path(s): %s. Make a verified backup, "
                           "then ask the user to open a maintenance window -- or change the command."
                           % ", ".join(sorted(set(s.hits))[:5]), cmd[:200])
    return _guard.deny(cfg, NAME, "code about to run contains destructive operations on protected paths:\n  %s\n"
                       "Read all of it; remove the operation, or hand it to the user as an apply with a "
                       "verified backup." % "\n  ".join(s.body[:5]), cmd[:200])


if __name__ == "__main__":
    _guard.run(main)
