<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="docs/assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · start here`

# Opening an account: design engineer interview

Opening a bank account is more than a form. The bank asks, it checks, the
customer waits, and then they get an answer, which is not always yes. This
exercise is about working out that flow, then building a slice of it.

The scenario is invented. This repo is a working scaffold, not a blank page. The
backend, a starter app and a set of design tokens already exist. The flow and
the components do not.

---

## Getting a copy

**Download the ZIP.** Use the green *Code* button above, then *Download ZIP*. Or
clone it:

```bash
git clone https://github.com/octopus-legacy/ol-design-interview.git
```

**You do not need to fork.** This repo is public, so a fork would be public too.
Your work stays yours, on your own machine or in a private repo of your own.
Nothing you make needs to come back here.

---

## Before the interview, about 20 minutes

Including this page. Nothing else is required reading.

**1. Get it running (about 5 minutes, mostly waiting on installs).** You need uv
and bun installed first. See [requirements](#requirements).

```bash
make setup
make generate
make dev
```

`make setup` installs the backend's dependencies with uv and the frontend's with
bun. `make generate` writes five example applications to `data/app.db`.
`make dev` runs the API on port 8000 and the app on port 5173.

Open <http://localhost:5173>. You should see the starter page, and it should say:

> The API is connected. It found 5 applications.

**To stop `make dev`,** press Ctrl-C. `make` then prints a line like
`make: *** [dev] Error 1`. That is `make` saying the command was stopped, not
that anything is broken. A few `INFO` lines from the API can follow as it shuts
down, even after your prompt is back.

**If a port is already taken,** `make dev` stops before it starts anything and
names the port, for example `Port 8000 is taken.` Something else on your machine
has that port. Stop that, or run on two other ports:

```bash
make dev API_PORT=8101 WEB_PORT=5181
```

Then open <http://localhost:5181>. Wherever these pages say 8000 or 5173, use your
own ports.

If any of that fails, tell us before the day by replying to the message that sent
you this repo. That is our bug, not yours, and we would rather fix it than spend
your interview on it.

**2. Read [`BRIEF.md`](BRIEF.md) (about 5 minutes).** The problem, and the one
question the whole exercise turns on.

**3. Skim [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css)
(about 5 minutes).** The colours, type, space and shape you will build on. Each
token has a comment saying what it is for.

That is the whole pre-read. Everything else in here is reference you can open
when you need it.

**Have your tools ready.** Your design tool and your coding agent, set up the way
you like to work. Setting up can include bringing `tokens.json` into your design
tool. Please do not design or build the flow or its components in advance.

---

## On the day

The interview is in person, in one room. We provide a whiteboard, pens and paper.
Bring your laptop, its charger and any display adaptor. In Stage 2 your laptop
goes on a room screen, and there is guest wifi.

| | | |
|---|---|---|
| **Stage 1** | 55 min | Working out the flow. Whiteboard, no code |
| Break | 10 min | |
| **Stage 2** | 55 min | Building the slice. Your machine, different people |

- **Stage 1** is in [`docs/STAGE-1-WHITEBOARD.md`](docs/STAGE-1-WHITEBOARD.md).
  Whiteboard, paper or a design tool.
- **Stage 2** is in [`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md). It is with
  different people. They will not have seen Stage 1, so it opens with you
  briefing them.

You do not need to read the stage documents in advance, though you are welcome
to. We will point you at them on the day.

---

## What you are making in Stage 2

The slice of your flow that you chose in Stage 1, built as a small design system.
Small means the three or four components the slice needs: named, with their
states, built on the tokens.

By the end the system exists in two places, in a design tool and in code. You can
start from either side. You work in iterations, and each one ends with something
that works.

Running code in the browser is the aim, but we mark how you work, not whether you
finish. [`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md) has the detail.

The backend is already built. Read it if you like. There is no need to change it.

---

## Reaching each state

The backend checks nothing for real. Simple rules decide every result, so you can
reach any state on purpose. Those rules, and the commands that go with them, are
yours to use while you build and while you show us.
[`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md#how-to-reach-each-state) sets them
out.

---

## The tokens

The design tokens are in `frontend/src/styles/tokens.css`: colour, type, space
and shape.

- **Do not edit `tokens.css`.** Your own tokens go in
  `frontend/src/styles/tokens.candidate.css`. It loads after `tokens.css`, so it
  can add to those tokens or replace them.
- **The tokens do not cover everything.** They are a starting set. Anything your
  slice needs that is missing goes in `tokens.candidate.css`.
- **`frontend/src/styles/tokens.json` holds the same tokens** in a form a design
  tool can import, the Design Tokens Community Group format. Sizes are in pixels,
  at 16 pixels to 1rem, and each font family is one font name. Design tools
  differ in how much of the format they read, so check what yours imports.
- **A design tool may not make a variable from every token.** The card shadow,
  the font weights and the line heights are the likely ones to be missing, or to
  come in as plain numbers. Making those by hand is fine.
- **`tokens.json` is generated from `tokens.css`,** so it does not include your
  own tokens. To give your design tool those too, run this in `frontend/`:

  ```bash
  bun run tokens:json src/styles/tokens.candidate.css src/styles/tokens.candidate.json
  ```

  On the untouched starter, `tokens.candidate.css` has no tokens yet. The command
  then writes no file. It prints
  `No tokens found in src/styles/tokens.candidate.css.` and bun adds
  `error: script "tokens:json" exited with code 1`. That is expected. Add a token
  and run it again.

  A token that points at another with `var()`, or holds a time such as `150ms`,
  is kept as text with no type. The command names any it kept that way, and a
  design tool may skip them.
- **Your own tokens can start on either side.** Write them in
  `tokens.candidate.css` and export them with that command. Or make the variable
  in your design tool and type the same name into `tokens.candidate.css`. What
  matters is that the names match.
- **The starter uses plain CSS variables.** There is no CSS framework and no
  component library, on purpose.
- **The starter page is optional.** Delete it and work your own way if you
  prefer.
- **Any library is allowed.** The components are still yours to make, on the
  tokens.

---

## Reference

Open these when you need them, not before.

| | |
|---|---|
| [`BRIEF.md`](BRIEF.md) | The problem |
| [`docs/STAGE-1-WHITEBOARD.md`](docs/STAGE-1-WHITEBOARD.md) | Stage 1 |
| [`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md) | Stage 2 |
| [`docs/API.md`](docs/API.md) | Every endpoint, every shape and the rules of the backend |
| `frontend/src/api.ts`, `frontend/src/types.ts` | A typed client for every endpoint |
| `frontend/src/styles/` | The tokens, your own tokens and a small reset |
| `frontend/src/App.tsx` | The starter page |
| [`sample-documents/`](sample-documents/README.md) | Three files to upload, one for each result |
| `CLAUDE.md` | Repo context written for a coding agent. Point yours at it |
| <http://localhost:8000/docs> | Interactive API docs, while `make dev` is running. The page loads its assets from the internet |
| `make help` | Every command |

---

## About the data

Everything is invented: the scenario, the rules, the account and the people in
the example applications. **There is no real customer data in this repo and none
should ever be added to it.**

- **Type invented details only.** Never your own, and never anyone else's.
- **For the document steps, use only the files in `sample-documents/`.** Never
  upload a file of your own.
- **Uploaded files are not kept.** The backend notes a file's name, type and
  size, then discards it.

---

## Requirements

[uv](https://docs.astral.sh/uv/) and [bun](https://bun.sh). You also need `make`,
which runs the commands.

The commands are written for macOS and Linux. We have not tried them on Windows,
so if that is your machine, tell us before the day, the same way.

You do not need to install Python. If your machine has no Python 3.12 or later,
uv fetches one for the backend.

Node is not needed. With no Node on your machine, bun runs the app's dev server
itself. If Node is installed, the dev server runs on Node, so it has to be a
version the dev server supports: 20.19 or later on Node 20, 22.12 or later on
Node 22, or any newer Node. `node --version` says which you have.
