# Semantic search -- when to use it, and how (pattern)

**Source of truth:** the markdown in `memory/` and `projects/`. The semantic index is **derived**
from it: rebuilt, never edited.

## Decision tree

1. **File known by name or path** -> read it directly (search is overkill).
2. **Verbatim term, rare word, a concrete id, jargon** -> `grep -rn` / `rg` over `memory/` and
   `projects/`: deterministic and exhaustive. Semantic search misses rare verbatim terms and
   anything written after the last index build.
3. **Semantic or conceptual question across the corpus** -> the semantic search tool, restricted
   to a section of the index whenever you can. Hybrid (vector + full-text) is the default.
   ⭐ If your full-text layer joins terms with AND by default, a natural-language question of a
   dozen words never matches all of them in one chunk, and "hybrid" is vector-only in practice.
   Measured in one deployment on a fixed bank of 50 questions: switching full-text to OR with
   synonym expansion raised recall@5 from 48 % to 64 % at no extra cost; adding a cross-encoder
   re-ranker raised it to 74 % at four times the latency. Measure on a **fixed** bank; numbers
   from different banks are not comparable.
4. **A question about a person, agent, project or relation** -> semantic search, not a knowledge
   graph lookup. Measured in the same deployment, blind-judged on 50 one-fact questions: the
   graph answered 18 %, search 42 % (exact McNemar p = 0.012); and **feeding the graph more facts
   made it worse** (locating the right file fell from 60 % to 20 % as facts grew from ~400 to
   ~7 400). The bottleneck was entity resolution, not the graph. Keep the graph only for what
   search structurally cannot do: **aggregation** ("how many / list all") and **temporal
   validity** ("is this still true?").

## Freshness

Know your index's delay. If notes are re-indexed on write (seconds) and everything else on a
schedule (hours), an empty result about something written in the last hours may be the window,
not the corpus -- fall back to `grep`. ⛔ Write the schedule here only as **the last run, with its
date**, never as "it runs every night": a nightly job in the deployment this comes from was dead
for six nights while this sentence said it ran.

**Write the query with the diacritics of its language**: the full-text layer matches tokens, and
an unaccented query does not match an accented corpus (in one measurement, recall fell by about
eight points without them).

## Hard rules

1. **Never write index entries by hand** for information that lives in a markdown file: edit the
   markdown and re-index.
2. **Never trust semantic search for verbatim recall** -- a concrete word or id goes to `grep`.
3. **Never use it for operational state**: tasks, deliverables and costs live in the store.
4. **Restrict the section** of the index whenever possible.
5. **An archived index entry whose source file is gone may be the only copy** of that content:
   mark it, never delete it.
