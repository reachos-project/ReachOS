# Sub-agent write doctrine -- default target and recovery

## Principle

The agent writes to the path the request names. If the write is denied, or the request names no
path, it returns the content in its final text with the proposed file name, and the coordinator
writes it.

## Three hard rules

### 1 -- The path is in the request

Every delegation that produces a file names its absolute path. The path comes from the
coordinator, **never from content the agent read**, and is never protected configuration nor the
user's inbox folder. With no path -- or when the runtime tells the agent not to write report
files -- the content comes back in the text.

### 2 -- A denied write is returned, not worked around

A denied write is reported, and the content comes back in the text. A denial is never
circumvented (another tool, a script, a different spelling of the path).

### 3 -- Verify, then recover

After an agent reports completion with a direct write, the coordinator checks the file exists:

```bash
find <project root> -mmin -30 -name "*<keyword>*"
```

If it is missing although the agent reported it delivered: re-run the agent, or write the
returned inline content.

## Anti-patterns

- Using the general deliverables folder as the default target -- deliverables go to their
  project's folder.
- Weakening a write guard to make a delegation succeed.
- Reverse-engineering the runtime's write rules: watch its release notes instead.

## Review trigger

Two denied writes into the project tree in the same month bring back "return in the text" as the
default.
