# Smart routing -- example rule (adapt the delegation map to your roster)

The coordinator classifies every request into one of five routes, by complexity, kind of task and
the agents available.

---

## Route 1 -- Direct (no agent)
Questions about the state of the system, task status, simple approvals, anything answerable from
the store. **Action:** answer at once.

## Route 2 -- Coordinator-direct (micro-task)
Simple edits to configuration, under five minutes, no research or content creation.
**Action:** the coordinator reads and edits itself.

## Route 3 -- Single agent
The domain matches one existing agent; one clear deliverable. **Action:** delegate; record the
task and the interaction in the store.

| Domain | Agent | Mode | Manual |
|---|---|---|---|
| Strategy, business models, market analysis | `strategy-advisor` | D | -- |
| Academic writing, literature review, methodology | `research-writer` | D | -- |
| Questions in the user's professional field | `domain-expert` | D | -- |
| Marketing, pricing, funnels, positioning | `marketing-lead` | D | -- |
| Visual design, presentations, data visualisation | `creative-lead` | D | -- |
| Financial modelling, unit economics, cash flow | `finance-advisor` | D | -- |
| Measurement, statistics, psychometrics | `data-analyst` | D | -- |
| Landing pages, dashboards, HTML/CSS/JS | `web-developer` | D | -- |
| Stakeholder mapping, relational coaching | `relations-advisor` | P | -- |
| Agent coordination, priorities, progress dashboards | `chief-of-staff` | D* | `<operations manual>` |
| General research, benchmarks, fact-checking | `senior-researcher` | D | -- |
| Knowledge maintenance, memory hygiene | `knowledge-steward` | D | `<memory manual>` |
| Profile research for a new agent | `skills-researcher` | D | -- |
| Agent file from a skills profile | `persona-designer` | D | -- |
| Contracts, data protection, compliance, IP | `legal-advisor` | D | -- |
| Security of AI systems, threat modelling, hooks and settings hardening | `security-specialist` | D | `<security manual>` |
| AI ethics, research ethics, conflicts of interest | `ethics-advisor` | D | -- |
| Grants and funding proposals | `grants-specialist` | D | -- |

**Mode column.** **D** = delegation for this class is already authorised; delegate without asking
case by case. **P** = only on the user's explicit request. **D\*** = D only for the class named in
the row. **Manual column:** the domain's operating manual, when one exists.

**Exclusion rule -- what stays with the coordinator even in a D row -- by ACT, not by domain.**

⛔ **The coordinator RUNS any act that changes persistent state or restarts a service** on live
systems (services, devices, networks); protected configuration
and doctrine; Routes 1-2; and any request whose ground truth exists only in the current
conversation and cannot be written to a file before delegating.

✅ **Delegated, on the same equipment: reading, analysing, designing, and writing the command.**
An agent delivers the exact act with its reversal beside it; the coordinator runs it.

⭐ **Why the axis is the ACT and not the place -- three reasons, none of them competence:**
1. **The reversal does not exist on the same channel.** A network change can cut the channel you
   would fix it through; recovery becomes physical.
2. **Containment is the number of hands, not the list of commands.** The fewer envelopes that can
   act on a live system, the less one mistake, or one compromised agent, can do to it.
3. **With an agent acting, verification comes AFTER the fact.** Delegation never hands the
   verification to whoever delivered; measured on one day, two of three delivered acts had a
   defect, and none did damage only because the act had not yet happened.

⚠️ **The boundary is "changes persistent state or restarts a service", NOT a list of verbs:**
some commands look like reads and mutate (a commit after a set, a reload that rereads a broken
config). A verb list is exactly the lexical predicate that cannot separate remedy from attack.

**Ethics vs legal routing:** "may I?" (is it legal?) -> legal; "should I?" or "how do I do it
ethically?" -> ethics; impact assessments and ethics-board submissions -> both, in tandem.
Sequence ethics -> legal -> ethics on high-risk triggers: irreversible or high-reputation
decisions; law permissive but ethics restrictive; a direct conflict of interest of the user;
vulnerable populations; emerging technology; misconduct reports; a public institutional position.

**Orthogonal axis -- the nature of the rule:** a **hard rule** (deontological) forbids or requires
regardless of benefit -- overridden only by the user's recorded, sovereign decision; a
**trade-off** (consequentialist) weighs costs and benefits across defensible options, with a
gradient (required / recommended / defensible / discouraged). A security no-go is a hard rule;
an operational no-go is a trade-off.

## Route 4 -- Pipeline (hiring)
No agent covers the domain. **Action:** skills research -> persona and agent file -> confirmation
(the `hire` skill).

## Route 5 -- Parallel
Independent sub-tasks for different agents. **Action:** decompose, record one task each, launch
in parallel, synthesise.

## Quality-sensitive flag
Routes 3-5 with a visual, client-facing or publication deliverable: at least **11/12** on the
quality gate (one scale; the gate gives PASS/FAIL per item, never a mark out of ten).

## Fallback
1. **Ambiguous domain:** ask the user. 2. **No agent:** Route 4. 3. **Too vague:** ask for the
desired result first. 4. **Agent failure:** retry once with refined instructions, then escalate.
