---
name: hire
description: "Full pipeline to add a new agent: skills research -> persona and agent file -> store registration -> confirmation."
disable-model-invocation: true
user-invocable: true
argument-hint: "[description of the role]"
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Hire

Two agents run this pipeline in the worked example: a **skills researcher** (`skills-researcher`)
and a **persona designer** (`persona-designer`). Rename them to yours.

## When to run

- The user asks for a new agent.
- A task needs a profile no current agent covers.

## Step 1 -- Confirm the gap

```bash
python3 tools/store.py query --sql "SELECT slug, display_name, role FROM agents WHERE active = 1"
```

Confirm no current agent covers the domain. If one does, tell the user and stop.

## Step 2 -- Skills research

```bash
python3 tools/store.py task-add --title "Skills research: <role>" --assigned-to skills-researcher
```

Delegate to `skills-researcher`: produce a skills profile report (competencies, frameworks,
ideal profile, failure modes of the role) and return it. Record the delegation:
`python3 tools/store.py interaction-add --task-id <id> --from coordinator --to skills-researcher --summary "skills profile: <role>"`.

## Step 3 -- Persona and agent file

Pass the report to `persona-designer`, who designs the persona (name, background, working
style) and writes `.claude/agents/<slug>.md` from `templates/agents/agent.template.md`: front
matter, identity, mission, constraints, and the source hierarchy. Record the interaction.

## Step 4 -- Register

```bash
python3 tools/store.py agent-add --slug <slug> --name "<display name>" --role "<role>"
python3 tools/store.py log-activity --actor coordinator --action agent_hired --summary "<slug>: <role>"
```

## Step 5 -- Confirm

1. Add the agent to the delegation map in `CLAUDE.md`, with its mode (`D` or `P`).
2. Tell the user: "Added <name> as <role>."
3. Close the tasks.

## Rules

- Never skip a step: the research comes first, and the persona is designed from it.
- The hire is not complete until the agent is in the delegation map.
- If the user states requirements, pass them to the research step verbatim.
