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

## Getting a copy

**Download the ZIP.** Use the green *Code* button above, then *Download ZIP*. Or
clone it:

```bash
git clone https://github.com/octopus-legacy/ol-design-interview.git
```

**You do not need to fork.** This repo is public, so a fork would be public too.
Your work stays yours, on your own machine or in a private repo of your own.
Nothing you make needs to come back here.

## Before the interview, about 20 minutes, plus about 15 to set up your design tool

The 20 minutes include this page. Nothing else is required reading.

**1. Get it running (about 5 minutes, mostly waiting on installs).** You need
[uv](https://docs.astral.sh/uv/) and [bun](https://bun.sh) installed first. You
also need `make`, which runs the commands. The commands are written for macOS and
Linux.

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

Ctrl-C stops `make dev`. `make` then prints a line that looks like an error. That
is expected, and nothing is broken.
[`docs/TOKENS-AND-TOOLS.md`](docs/TOKENS-AND-TOOLS.md#running-it) covers that
line, a port that is taken, and Python and Node.

If any of that fails, tell us before the day by replying to the message that sent
you this repo. That is our bug, not yours, and we would rather fix it than spend
your interview on it. We have not tried the commands on Windows, so if that is
your machine, tell us the same way.

**2. Read [`BRIEF.md`](BRIEF.md) (about 5 minutes).** The problem, the question
the exercise starts from, and what good looks like in each stage.

**3. Skim [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css)
(about 5 minutes).** The colours, type, space and shape you will build on. Each
token has a comment saying what it is for.

That is the whole pre-read. Everything else in here is reference you can open
when you need it.

**Have your tools ready.** Your design tool and your coding agent, set up the way
you like to work. Fine before the day:

- Bring `frontend/src/styles/tokens.json` into your design tool as variables.
  [`docs/TOKENS-AND-TOOLS.md`](docs/TOKENS-AND-TOOLS.md#the-tokens) says what may
  not import.
- Make text styles and a shadow style from those tokens.
- Make an empty design file with empty pages.
- Read anything in this repo.
- Write down questions.

Not before the day:

- components, screens or wireframes
- a list of fields or a chosen slice
- code in `frontend/`

Bring questions into the room, not a prepared answer. If you use a design tool in
Stage 1, use a separate blank file. If you are unsure where the line is, ask by
replying to the message that sent you this repo.

## On the day

The interview is in person, in one room. We provide a whiteboard, pens and paper.
Bring your laptop, its charger and any display adaptor. In Stage 2 your laptop
goes on a room screen, and there is guest wifi.

| | | |
|---|---|---|
| **Stage 1** | 55 min | Working out the flow. Whiteboard, paper or a design tool, no code. We keep the time. About the last ten minutes are for choosing the slice and drawing it |
| Break | 10 min | |
| **Stage 2** | 55 min | Briefing us, about 35 minutes of building, then a 15 minute walkthrough. Your machine, different people |

The people in Stage 2 will not have seen Stage 1, so it opens with you briefing
them. [`docs/STAGE-1-WHITEBOARD.md`](docs/STAGE-1-WHITEBOARD.md) and
[`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md) have the detail. You do not need
to read the stage documents in advance, though you are welcome to. We will point
you at them on the day.

## What you are making in Stage 2

The slice of your flow that you chose in Stage 1, built as a small design system.
Small means the three or four components the slice needs: named, with their
states, built on the tokens.

By the end the system exists in two places, in a design tool and in code. You can
start from either side. We need to have seen you work on both by about minute 20.
You work in small iterations, and each one ends with something that works.

Running code in the browser is the aim, but we mark how you work, not whether you
finish.

The backend is already built. Read it if you like. There is no need to change it.
Simple rules decide every result, so you can reach any state on purpose.
[`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md#how-to-reach-each-state) sets
them out.

## Reference

Open these when you need them.

| | |
|---|---|
| [`BRIEF.md`](BRIEF.md) | The problem |
| [`docs/STAGE-1-WHITEBOARD.md`](docs/STAGE-1-WHITEBOARD.md) | Stage 1 |
| [`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md) | Stage 2 |
| [`docs/TOKENS-AND-TOOLS.md`](docs/TOKENS-AND-TOOLS.md) | Every command, where things are, the tokens in detail and what to do if it will not run |
| [`docs/API.md`](docs/API.md) | Every endpoint, every shape and the rules of the backend |
| [`sample-documents/`](sample-documents/README.md) | Three files to upload, one for each result |
| `CLAUDE.md` | Repo context written for a coding agent. Point yours at it |
| <http://localhost:8000/docs> | Interactive API docs, while `make dev` is running. The page loads its assets from the internet |
| `make help` | Every command |

## About the data

Everything is invented: the scenario, the rules, the account and the people in
the example applications. **There is no real customer data in this repo and none
should ever be added to it.**

- **Type invented details only.** Never your own, and never anyone else's.
- **For the document steps, use only the files in `sample-documents/`.** Never
  upload a file of your own.
- **Uploaded files are not kept.** The backend notes a file's name, type and
  size, then discards it.
