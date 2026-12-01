<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · tokens and tools`

# Tokens and tools

A reference for the build. Do not read it end to end. Look things up when you
need them.

## Commands

| Command | What it does |
| --- | --- |
| `make setup` | Installs the backend's dependencies with uv and the frontend's with bun |
| `make generate` | Writes five example applications to `data/app.db` |
| `make dev` | Runs the API on port 8000 and the app on port 5173 |
| `make result OUTCOME=declined` | Delivers a result now |
| `make reset` | Puts the five example applications back and removes the rest |
| `make lint` | Type-checks the app, and checks the backend and `tokens.json` |
| `make help` | Lists every command |
| `curl localhost:8000/api/applications` | Lists every application, newest first |
| `bun add <package>`, in `frontend/` | Adds a dependency |

**`make result` ends a wait.** `OUTCOME` is `approved`, `declined` or
`more_info_needed`. The result goes to the application in review that was
submitted most recently. Add `APP=<id>` to choose another. If nothing is in
review, it says so and changes nothing. It works whether or not `make dev` is
running.

**To keep an upload in processing for longer,** stop `make dev` and start it
again with a longer delay:

```bash
DOCUMENT_DELAY_SECONDS=30 make dev
```

Every upload then takes 30 seconds to settle, not 4.

[`STAGE-2-BUILD.md`](STAGE-2-BUILD.md#how-to-reach-each-state) has two tables:
what each surname gives after a submit, and what each sample file gives after an
upload. [`API.md`](API.md#how-results-are-decided) has those rules in full.

## Running it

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

**You do not need to install Python.** If your machine has no Python 3.12 or
later, uv fetches one for the backend.

**Node is not needed.** With no Node on your machine, bun runs the app's dev
server itself. If Node is installed, the dev server runs on Node, so it has to be
a version the dev server supports: 20.19 or later on Node 20, 22.12 or later on
Node 22, or any newer Node. `node --version` says which you have.

## Where things are

| | |
|---|---|
| [`docs/API.md`](API.md) | Every endpoint, every shape and the rules. A lookup, not a read |
| `frontend/src/api.ts`, `frontend/src/types.ts` | A typed client for every endpoint |
| `frontend/src/styles/tokens.css` | The design tokens. Not to be edited |
| `frontend/src/styles/tokens.candidate.css` | Your own tokens. It loads after `tokens.css` |
| `frontend/src/styles/tokens.json` | The same tokens, in a form a design tool can import |
| `frontend/src/styles/base.css` | A small reset. Yours to change |
| `frontend/src/App.tsx` | The starter page. Delete it and work your own way if you prefer |
| `frontend/index.html` | Holds the page title. Yours to change |
| [`sample-documents/`](../sample-documents/README.md) | Three files to upload, one for each result |
| [`CLAUDE.md`](../CLAUDE.md) | Repo context written for a coding agent. Point yours at it |

The starter uses plain CSS variables. There is no CSS framework and no component
library, on purpose. Any library is allowed. The components are still yours to
make, on the tokens.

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
