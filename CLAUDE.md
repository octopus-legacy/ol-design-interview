# Repo context

Design engineer interview exercise. A finished backend for an invented account
opening flow, and a starter app for building a frontend against it. The scenario,
the rules and all the data are invented.

`BRIEF.md` has the problem. `docs/STAGE-2-BUILD.md` has the build task.
`docs/API.md` is the full reference for the backend.

## The one thing to know

The backend is finished and should not be changed. The work happens in
`frontend/`.

The slice, the customer and what to collect are the candidate's decisions from
Stage 1. Ask for them before building. Do not invent them.

The words a customer reads are the candidate's too. If a state needs words you
were not given, write a plain placeholder and list it in your summary. Do not
write final copy.

## Commands

```bash
make setup      # uv sync + bun install
make generate   # write data/app.db with five example applications (the same every time)
make dev        # API :8000 + app :5173
make reset      # the same as generate. Safe while the API is running
make result OUTCOME=approved   # deliver a result now: approved, declined or more_info_needed
make test       # backend tests with pytest, then frontend tests with bun test
make lint       # ruff on the backend, tsc on the frontend, tokens.json checked against tokens.css
make help       # every command
```

`make result` delivers to the application in review that was submitted most
recently. `make result OUTCOME=approved APP=<id>` chooses another. It works
whether or not the API is running. `OUTCOME` and `APP` count only on the command
line, after `make result`. Set in the shell's environment, they are ignored and
one line says so.

`make dev API_PORT=8101 WEB_PORT=5181` moves either port. The app is then at
`http://localhost:5181`. If either port is taken, `make dev` names it and stops
before it starts anything. The two servers stop together. If one exits,
`make dev` says which and stops the other.

Frontend, from `frontend/`: `bun run typecheck`, `bun run test`, `bun add <pkg>`.
`bun run typecheck` covers the tests too. A test is a file named `*.test.ts` or
`*.test.tsx`.

Never `pip install` or `npm install` here. It is `uv` and `bun`.

## Layout

```
README.md BRIEF.md        where a candidate starts, and the problem
Makefile                  every command
backend/app/
  api.py main.py          FastAPI routes, built
  models.py               the shapes the API sends and accepts
  applications.py         starting, saving, submitting and results
  review.py               the surname rule, the checks and the decision
  documents.py            the file name rule
  uploads.py errors.py origins.py clock.py storage.py seed.py
backend/scripts/
  generate.py result.py   behind make generate and make result
  make_sample_documents.py   drew the files in sample-documents/. No need to run it
backend/tests/            pytest, all passing
backend/pyproject.toml    dependencies, and the pytest and ruff settings
frontend/
  index.html vite.config.ts package.json
  tsconfig.json           type-checks the browser code in src
  tsconfig.test.json      type-checks the tests in src
  tsconfig.node.json      type-checks vite.config.ts and scripts/
frontend/src/
  main.tsx                entry. Loads the font and the stylesheets, in order
  App.tsx                 the starter page. Optional, can be replaced or deleted
  api.ts types.ts         a typed client for every endpoint
  api.test.ts             tests for the client, run by make test
  styles/tokens.css             the design tokens. Not to be edited
  styles/tokens.candidate.css   the candidate's own tokens. Loads after tokens.css
  styles/tokens.json            the same tokens for a design tool. Generated
  styles/base.css               a small reset that applies the tokens to plain elements
frontend/scripts/
  tokens-json.ts          writes tokens.json. tokens-json.test.ts tests it
  typecheck.test.ts       tests that tsconfig.test.json always finds a file to check
sample-documents/         clear.png, blurry.png, expired.png and a README
data/                     app.db, which git ignores. .gitkeep keeps the folder in the repo
docs/                     API.md, TOKENS-AND-TOOLS.md, the two stage documents and assets/ for the logo
```

## Styling

- The design tokens are CSS variables in `frontend/src/styles/tokens.css`. That
  file is not to be edited.
- New tokens go in `frontend/src/styles/tokens.candidate.css`. It loads after
  `tokens.css`, so it can add to those tokens or replace them.
- If no token exists for a value you need, say so in your summary. Whether to add
  one to `tokens.candidate.css` is the candidate's call.
- `frontend/src/styles/tokens.json` is generated from `tokens.css`, in the Design
  Tokens Community Group format. Do not edit it by hand. `bun run tokens:json`
  writes it again and `bun run tokens:check` says whether the two are in step.
  Both run from `frontend/`. It does not include `tokens.candidate.css`.
- `bun run tokens:json src/styles/tokens.candidate.css src/styles/tokens.candidate.json`
  writes the candidate's own tokens in the same format, for a design tool. The
  second path is the JSON file to write. A path that ends in `.css` is refused
  there, so a CSS file is never written over.
- The export has limits, and the command names each token they apply to.
  - A value that points at another token with `var()`, a time such as `150ms`
    or a border such as `1px solid` is kept as text with no type. A design tool
    may skip it.
  - A token set again inside an at-rule, such as
    `@media (prefers-reduced-motion: reduce)`, keeps the value set outside it.
  - A token set twice outside any at-rule is an error, for example under `:root`
    and again under `[data-theme="dark"]`. Keep that override in another CSS
    file.
- In `tokens.json` a size is in pixels and a font family is one font name. A size
  in rem in `tokens.css` is written at 16 pixels to 1rem, so `0.25rem` is `4px`.
  A font stack is written as its first font name.
- The styling is plain CSS variables. The starter has no CSS framework and no
  component library. They are left out on purpose, not by oversight. The candidate
  may add any library.
- `--color-interactive` is the colour for links, focus outlines and outline-style
  buttons.
- Figtree is self-hosted through the `@fontsource/figtree` package. No font is
  fetched from a CDN.

## The API client

`frontend/src/api.ts` and `frontend/src/types.ts` are a typed client for every
endpoint. The API's own shapes are defined in `backend/app/models.py`.

The app's dev server proxies `/api` to the API, so the app calls `/api/...` on
its own origin. A `POST`, `PATCH` or `DELETE` from a page that is not on
`localhost` or `127.0.0.1` gets `403 origin_not_allowed`.

## Things that will trip you up

**The surname decides the result.** After a submit, the surname `pass` gives
`approved`, `fail` gives `declined` and `info` gives `more_info_needed`. Matching
ignores capitals and the spaces around it. Any other surname stays `in_review`
for ever. That is correct behaviour. Do not change the backend to make it
resolve. `make result OUTCOME=<outcome>` delivers a result on demand.

**After `more_info_needed`, a new document is enough.** A new upload that is
accepted, followed by another submit, gives `approved` whatever the surname.
Without one the surname decides again.

**The file name decides the result of an upload.** `sample-documents/clear.png`
is accepted. `blurry.png` and `expired.png` are rejected, each with that reason.
Any name containing `blurry` or `expired` is rejected, and any other name is
accepted.

**Results arrive later, and nothing is pushed.** A submit returns `in_review` at
once and the result arrives `RESULT_DELAY_SECONDS` later (default 6). The three
checks settle one at a time, the third with the result. With no result on the
way, the third check stays `pending`. An upload returns `processing` and settles
`DOCUMENT_DELAY_SECONDS` later (default 4). There is no web socket and no event
stream. The app reads the application again to see a change. Both delays are read
where the API starts, so `DOCUMENT_DELAY_SECONDS=30 make dev` keeps every upload in
`processing` for 30 seconds.

**Time is the real clock.** Nothing is pinned, sped up or simulated. A 6 second
wait takes 6 seconds.

**Only two statuses allow changes.** Saving, uploading, removing and submitting
work while the status is `draft` or `more_info_needed`. In `in_review`,
`approved` or `declined` they return `409 application_locked`.

**`details` is free-form.** The API stores any JSON object there and never looks
inside. Only `surname` and `details` are allowed at the top level of a body. A
save merges `details` at the top level only, and a key sent as `null` is removed.

**Uploads are multipart, one file per request.** The form has two parts, `file`
and `kind`. A form with more than one part named `file`, or more than one named
`kind`, is a `422 validation_error` on that field. `kind` is free text, and the
API has no list of kinds. The upload returns the document, not the application.

**Removing a document returns `204` with no body.**

**Every error has one shape.**

```json
{"error": {"code": "validation_error", "message": "...", "fields": [{"field": "kind", "message": "..."}]}}
```

`fields` is only there on a `validation_error`. The messages are written for a
developer, and so are the messages inside a decision and a rejection. They are
not customer copy.

**`make reset` and `make generate` wipe everything.** They leave five example
applications, one in each status.

## Stack

- Frontend: React 19, Vite and TypeScript in strict mode, with plain CSS
- Backend: Python 3.12+, FastAPI and Pydantic v2, with SQLite in `data/app.db`

## Data rules

All data here is invented. Use only invented details in forms, never a real
person's. For uploads use only the three files in `sample-documents/`, never a
file of the candidate's own. Uploaded files are not stored. Never commit the
database in `data/`. Git ignores everything in that folder except
`data/.gitkeep`, a placeholder that is tracked on purpose so the folder exists.
`make generate` makes the database again.
