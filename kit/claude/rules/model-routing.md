# Model routing -- two zones by weekly consumption (pattern)

The model chosen for a delegation depends on the **zone of weekly consumption** of the user's
plan. The coordinator checks the zone at the start of each significant delegation.

| Zone | Trigger | Behaviour |
|---|---|---|
| **1 -- free** | 0-75 % of the weekly limit | the top model for everything; the one escalation above it is eligible |
| **2 -- matrix** | 75-100 % | a per-agent matrix (top / mid / small model) plus override triggers that force the top model; the escalation above it is NOT eligible |

**Thresholds:** zone 2 at 75 % of the account's real weekly reading; red flag at 90 %. If the
source itself reports a severity (warning / critical), that also forces the zone.

**The anchor is the account's own reading, and how fresh it is.** A reading from this week
decides, whether it is twenty minutes or forty hours old; only the weekly reset disqualifies it --
a number from last week is worse than none. With no usable reading: the last reading of this
week, flagged as possibly late; with none at all, zone 1 with a banner saying it is **absence of
information, not a measurement**.

⛔ **Why a local proxy was retired.** A parser of this machine's transcripts estimated usage for a
while. It saw only this machine (not other clients on the same account), and its error against
the real reading varied in scale from day to day (ratios of 0.47 and 0.86 on consecutive days),
so no correction factor could fix it. A number wrong by an unknown magnitude decides worse than
no number. Keep such a parser for one-off diagnosis, never as an authority.

## Example matrix for zone 2 (adapt)

| Model | Agents |
|---|---|
| top | research writing, security, data and measurement, ethics, legal, domain expert |
| mid | strategy, web, creative, senior research, skills research, grants, finance, relations, coaching, marketing, public voice, business development, knowledge steward |
| small | persona designer, chief of staff |

## Override triggers -- first hit wins

Triggers 1-13 force the top model in zone 2 (they are redundant in zone 1, kept for a quick
mid-week switch). Trigger 14 is the only escalation above the top model, zone 1 only.

| # | Trigger |
|---|---|
| 1 | submission to an external review or ethics board |
| 2 | final manuscript, proposal or keynote of publication grade |
| 3 | regulatory filing (data-protection or AI impact assessment) |
| 4 | investor-facing material |
| 5 | legally binding document |
| 6 | output that informs a real decision in a regulated field (not educational) |
| 7 | input above ~250k tokens |
| 8 | public content for more than ~1000 people |
| 9 | ethics + legal tandem on a high-risk decision |
| 10 | irreversible technical architecture |
| 11 | critical sections of a grant proposal |
| 12 | the user asks for the top model |
| 13 | the knowledge agent on architecture (proofs of concept, schema design) -- routine audits do not need it |
| 14 | zone 1 only, and ALL of: one long autonomous session (not fan-out); frontier-level difficulty; an error expensive to reverse. Evaluated last; hard-gated off in zone 2 (it spends quota at twice the rate) |

**Conditional downgrades in zone 2:** the knowledge agent to the small model for logs and simple
classification; the chief of staff up to mid when coordinating more than three dependencies;
senior research, finance, grants and public voice up to top on their high-stakes sub-tasks.

**Task naming:** prefix tasks that hit a trigger with a short tag (`[Ethics]`, `[Pub]`, `[Reg]`,
`[Investor]`, `[Legal]`, `[Regulated]`, `[LongCtx]`, `[Public]`, `[Arch]`, `[Grant]`), so the
choice can be audited afterwards.

**Reversal:** two consecutive reviews scoring an agent's deliverables below 7/10 on its zone-2
model revert that agent's default and recalibrate.

**Alerts without an open session:** the job that reads the account's usage pushes an alert on the
severities that justify interrupting (zone 2, red, an expired credential, a broken endpoint, the
job itself failing) to a channel that reaches the user, **in addition** to queueing it for the
next session -- the queue is the record, the push is the arrival. ⛔ A channel the user stopped
reading still answers "200 OK" and reaches nobody: re-check delivery when the user changes
devices.
