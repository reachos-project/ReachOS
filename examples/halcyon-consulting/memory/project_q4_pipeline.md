---
source: "`../ACTIVE.md`, entry of 2026-09-07"
created: "2026-09-01"
---

# Q4 pipeline

**Six-firm competitor matrix feeding a client deck.** The deadline is clock `q4-client-deck`
in the store — repeating it here would be a third copy free to drift (`docs/09-clocks-and-routines.md`).

## What is known, and how

- `[MEASURED]` two of six firms publish no prices — matrix second pass, 2026-09-07.
- `[REPORTED]` the deck date is fixed by the client and will not move.

## Why it matters

The deck depends on the matrix, and the matrix depends on a source refresh that has not run. The
dependency is the risk, not the deadline.

## What would change this

The refresh running, or the client moving the date. Either closes the open item on the shelf.
