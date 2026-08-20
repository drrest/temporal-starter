# Live task — Temporal-orchestrated agent flow

About an hour. **A working end-to-end result is not expected, and not the point.**
We are interested in how you work: what you check, what you reject, what you fix
when it misbehaves. Use whatever tooling you normally use, Claude Code included —
we would rather watch you use it well than watch you avoid it.

Talk while you work. Ask us questions; we will answer them.

## What to build

A small SDLC flow orchestrated by **Temporal**, with **three agents run in
sequence**:

```
Architect  →  Developer  →  QA
```

Give them a trivial job — anything: a function to specify, write and check. The
agents themselves can be as thin as you like, and the model client shipped in the
starter kit returns stub text by default. Nothing here rests on the quality of
what the agents produce.

**The part that matters is the hand-offs.** Each agent's output has to become the
next agent's input, and **QA must be able to send work back to Developer** for
another pass, with the flow continuing afterwards. If the result is three calls
in a row, Temporal is not doing anything a shell script could not, and that is
the failure mode we are looking for.

## What is already done for you

`docker compose up -d` gives you a running Temporal and a UI on `:8080`. A
smoke-test workflow proves the worker loop end to end. See `README.md`.

## What we will ask afterwards

- Where the rework loop lives, and what happens to state across it.
- What you would want to see when a run fails at 3am, and whether you can see it
  today in the UI.
- What you would not ship as it stands, and what you would do next.
