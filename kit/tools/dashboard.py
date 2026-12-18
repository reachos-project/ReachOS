#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""dashboard.py -- a static, self-contained HTML dashboard of the installation. Read-only; no network.

  python3 tools/dashboard.py [--out state/dashboard.html] [--db PATH]
  python3 tools/dashboard.py --demo [--out state/dashboard-demo.html]

Five tabs, each one query (or one directory listing) and one section:
  Dashboard     agents, tasks by status, the oldest open / awaiting-verification tasks, activity
  Costs         delegations and token counts by agent and by model, from the `llm_call` rows the
                delegation hook writes (counts only; a delegation with no counters is shown as such)
  Org chart     the roster grouped by role, with each agent's open work
  System        what is installed: rules, skills, hooks, and the store's tables and row counts
  Guide         how to use the installation, in short
Two languages (English / Portuguese), switched by a selector; the data are not translated.

--demo builds the same page from a throw-away store seeded with the fictional "Halcyon
Consulting" of the worked example, so the dashboard can be seen before there is real data.

Prints one JSON line: {"status": "success", "out": ..., "agents": n, "open_tasks": n} or
{"status": "error", "reason": ...} with exit 1. The page is derived: never edit it by hand.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store  # noqa: E402

I18N = {
    "en": {"title": "Dashboard", "gen": "generated %s from the store -- a derived view, never edited by hand",
           "t_dash": "Dashboard", "t_cost": "Costs", "t_org": "Org chart", "t_sys": "System", "t_guide": "Guide",
           "agents": "Agents", "waiting": "Open, in progress, awaiting verification (oldest first)",
           "activity": "Recent activity", "by_agent": "Delegations by agent", "by_model": "Delegations by model",
           "no_counters": "delegations with no usage counters (shown, never counted as zero cost)",
           "roster": "Roster by role", "installed": "Installed", "tables": "Store tables", "none": "none",
           "guide": "<ol><li><b>Open</b> each session with <code>/session-start</code>; it reads the shelf and shows "
                    "what is in flight and due.</li><li><b>Ask</b> in plain language; the coordinator routes the request "
                    "and records every delegation.</li><li><b>Check</b> tasks in <i>review</i>: delivered, not yet "
                    "verified. Only the coordinator closes them.</li><li><b>Close</b> with <code>/session-close</code>; "
                    "it shows what changed in memory before re-baselining.</li><li><b>Regenerate</b> this page with "
                    "<code>/rebuild-dashboard</code>.</li></ol>"},
    "pt": {"title": "Painel", "gen": "gerado %s a partir do store -- vista derivada, nunca editada à mão",
           "t_dash": "Painel", "t_cost": "Custos", "t_org": "Organigrama", "t_sys": "Sistema", "t_guide": "Guia",
           "agents": "Agentes", "waiting": "Abertas, em curso, à espera de verificação (mais antigas primeiro)",
           "activity": "Actividade recente", "by_agent": "Delegações por agente", "by_model": "Delegações por modelo",
           "no_counters": "delegações sem contadores de uso (mostradas, nunca somadas como custo zero)",
           "roster": "Equipa por papel", "installed": "Instalado", "tables": "Tabelas do store", "none": "nenhum",
           "guide": "<ol><li><b>Abrir</b> cada sessão com <code>/session-start</code>: lê a prateleira e mostra o que "
                    "está em curso e o que vence.</li><li><b>Pedir</b> em linguagem simples: o coordenador encaminha o "
                    "pedido e regista cada delegação.</li><li><b>Verificar</b> as tarefas em <i>review</i>: entregues, "
                    "ainda não verificadas. Só o coordenador as fecha.</li><li><b>Fechar</b> com "
                    "<code>/session-close</code>: mostra o que mudou na memória antes de refazer a base.</li>"
                    "<li><b>Regenerar</b> esta página com <code>/rebuild-dashboard</code>.</li></ol>"},
}
CSS = ("body{font-family:system-ui,sans-serif;margin:2rem;color:#1b1f24}small{color:#57606a}"
       "nav button{margin-right:.3rem;padding:.35rem .8rem;border:1px solid #d0d7de;background:#f6f8fa;cursor:pointer}"
       "nav button[aria-selected=true]{background:#0a3d62;color:#fff}section{display:none}section.on{display:block}"
       "table{border-collapse:collapse;margin:.5rem 0 1.5rem;width:100%}th,td{border:1px solid #d0d7de;padding:.3rem .5rem;"
       "text-align:left;font-size:.9rem;vertical-align:top}th{background:#f6f8fa}.k{display:inline-block;margin-right:1.5rem}"
       "select{float:right}")
JS = ("var L=%s;function lang(l){document.querySelectorAll('[data-i]').forEach(function(e){e.innerHTML=L[l][e.dataset.i]});"
      "document.documentElement.lang=l}function tab(t){document.querySelectorAll('section').forEach(function(s){"
      "s.classList.toggle('on',s.id==t)});document.querySelectorAll('nav button').forEach(function(b){"
      "b.setAttribute('aria-selected',b.dataset.t==t)})}")

HALCYON = {
    "agents": [("proposal-editor", "Proposal editor", "Delivery"), ("market-analyst", "Market analyst", "Research"),
               ("knowledge-steward", "Knowledge steward", "Operations"), ("finance-advisor", "Finance advisor", "Advisory")],
    "tasks": [("Rebuild the Q4 client deck", "proposal-editor", "in_progress"),
              ("Pricing benchmark, three competitors", "market-analyst", "review"),
              ("Close the September compaction segment", "knowledge-steward", "completed"),
              ("Cash-flow scenario for the new office", "finance-advisor", "open")],
    "calls": [("proposal-editor", "top", 41200, 6100), ("market-analyst", "mid", 18800, 2900),
              ("market-analyst", "mid", 0, 0), ("knowledge-steward", "small", 9100, 1200)],
}


def table(rows, cols):
    if not rows:
        return "<p><small data-i=\"none\"></small></p>"
    head = "".join("<th>%s</th>" % html.escape(c) for c in cols)
    body = "".join("<tr>%s</tr>" % "".join(
        "<td>%s</td>" % ("" if r.get(c) is None else html.escape(str(r.get(c)))) for c in cols) for r in rows)
    return "<table><tr>%s</tr>%s</table>" % (head, body)


def parse_call(summary):
    d = dict(re.findall(r"(\w+)=([^\s]+)", summary or ""))
    d["no_counters"] = "no-counters" in (summary or "")
    return d


def seed_demo(db):
    store.init(db)
    for slug, name, role in HALCYON["agents"]:
        store.agent_add(db, slug, name, role)
    for title, who, status in HALCYON["tasks"]:
        store.task_add(db, title, who, status)
    for who, model, tin, tout in HALCYON["calls"]:
        flag = "" if tin or tout else " [no-counters]"
        store.log_activity(db, "delegation-hook", "llm_call", "agent=%s model=%s in=%d out=%d cache_read=0 cache_write=0 task=?%s"
                           % (who, model, tin, tout, flag), "delegation")
    store.log_activity(db, "coordinator", "session_start", "4/4 layers OK | sweep: 6 · 4 OK", "system")


def installed(root):
    out = []
    for kind, sub, pat in (("rule", "rules", r".*\.md$"), ("skill", "skills", None), ("hook", "hooks", r"^[^_].*\.py$")):
        d = os.path.join(root, ".claude", sub)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            names = []
        for n in names:
            if (pat is None and os.path.isfile(os.path.join(d, n, "SKILL.md"))) or (pat and re.match(pat, n)):
                out.append({"kind": kind, "name": n})
    return out


def build(db, root):
    q = lambda sql: store.query(db, sql)  # noqa: E731
    agents = q("SELECT slug, display_name, role FROM agents WHERE active = 1 ORDER BY role, slug")
    counts = q("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status ORDER BY status")
    waiting = q("SELECT id, title, assigned_to, status, updated_at FROM tasks WHERE status IN "
                "('open','in_progress','review') ORDER BY updated_at LIMIT 20")
    recent = q("SELECT occurred_at, actor, action, summary FROM activity_history ORDER BY id DESC LIMIT 40")
    calls = [parse_call(r["summary"]) for r in q("SELECT summary FROM activity_history WHERE action = 'llm_call'")]
    by = {}
    for key in ("agent", "model"):
        agg = {}
        for c in calls:
            a = agg.setdefault(c.get(key, "?"), {key: c.get(key, "?"), "delegations": 0, "tokens_in": 0, "tokens_out": 0,
                                                 "no_counters": 0})
            a["delegations"] += 1
            a["no_counters"] += 1 if c["no_counters"] else 0
            a["tokens_in"] += int(c.get("in", 0) or 0)
            a["tokens_out"] += int(c.get("out", 0) or 0)
        by[key] = sorted(agg.values(), key=lambda x: -x["tokens_in"])
    open_by = {r["assigned_to"]: r["n"] for r in q("SELECT assigned_to, COUNT(*) AS n FROM tasks WHERE status IN "
                                                    "('open','in_progress','review') GROUP BY assigned_to")}
    org = []
    for a in agents:
        org.append({"role": a["role"], "slug": a["slug"], "display_name": a["display_name"], "open_work": open_by.get(a["slug"], 0)})
    tables = [{"table": t, "rows": q("SELECT COUNT(*) AS n FROM %s" % t)[0]["n"]} for t in store.REQUIRED_TABLES]
    return agents, counts, waiting, recent, by, org, installed(root), tables


def render(data, now):
    agents, counts, waiting, recent, by, org, inst, tables = data
    sec = lambda sid, body: "<section id=\"%s\"%s>%s</section>" % (sid, " class=\"on\"" if sid == "dash" else "", body)  # noqa: E731
    h = lambda key: "<h2 data-i=\"%s\"></h2>" % key  # noqa: E731
    tabs = "".join("<button data-t=\"%s\" data-i=\"%s\" aria-selected=\"%s\" onclick=\"tab('%s')\"></button>"
                   % (t, k, "true" if t == "dash" else "false", t)
                   for t, k in (("dash", "t_dash"), ("cost", "t_cost"), ("org", "t_org"), ("sys", "t_sys"), ("guide", "t_guide")))
    kpis = "".join("<span class=\"k\">%s: <b>%d</b></span>" % (html.escape(r["status"]), r["n"]) for r in counts)
    body = (sec("dash", "<p>%s</p>%s%s%s%s%s%s" % (kpis, h("agents"), table(agents, ["slug", "display_name", "role"]),
                h("waiting"), table(waiting, ["id", "title", "assigned_to", "status", "updated_at"]),
                h("activity"), table(recent, ["occurred_at", "actor", "action", "summary"])))
            + sec("cost", "%s%s%s%s<p><small data-i=\"no_counters\"></small></p>" % (
                h("by_agent"), table(by["agent"], ["agent", "delegations", "tokens_in", "tokens_out", "no_counters"]),
                h("by_model"), table(by["model"], ["model", "delegations", "tokens_in", "tokens_out", "no_counters"])))
            + sec("org", h("roster") + table(org, ["role", "slug", "display_name", "open_work"]))
            + sec("sys", h("installed") + table(inst, ["kind", "name"]) + h("tables") + table(tables, ["table", "rows"]))
            + sec("guide", "<div data-i=\"guide\"></div>"))
    labels = {l: dict(v, gen=v["gen"] % now) for l, v in I18N.items()}
    return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>Dashboard</title><style>%s</style>"
            "<select onchange=\"lang(this.value)\" aria-label=\"language\"><option value=\"en\">EN</option>"
            "<option value=\"pt\">PT</option></select><h1 data-i=\"title\"></h1><small data-i=\"gen\"></small>"
            "<nav>%s</nav>%s<script>%s;lang('en')</script></html>"
            % (CSS, tabs, body, JS % json.dumps(labels, ensure_ascii=False).replace("</", "<\\/")))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--db", default=None)
    ap.add_argument("--demo", action="store_true", help="seed a throw-away store with the fictional worked example")
    a = ap.parse_args(argv)
    root = store.project_root()
    try:
        if a.demo:
            db = os.path.join(tempfile.mkdtemp(prefix="dashboard-demo-"), "demo.db")
            seed_demo(db)
        else:
            db = store.resolve_db(a.db)
        out = a.out or os.path.join(os.path.dirname(store.resolve_db(None)), "dashboard-demo.html" if a.demo else "dashboard.html")
        data = build(db, root)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "error", "reason": "%s: %s" % (type(exc).__name__, exc)}))
        return 1
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fd = os.open(out + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(render(data, now))
    os.replace(out + ".tmp", out)
    n_open = sum(r["n"] for r in data[1] if r["status"] in ("open", "in_progress"))
    print(json.dumps({"status": "success", "out": out, "agents": len(data[0]), "open_tasks": n_open}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
