<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · stage 2`

# Stage 2: building the slice

**55 minutes, including the conversation at the end.** Your machine, your design
tool, your editor and your coding agent, whichever you actually use. Your laptop
on the room screen, talking as you go.

This is not a test of whether you can finish a flow in an hour. It is about how
you build: how you cut the work up, how the design and the code stay in step, and
how you get useful work out of a coding agent.

---

## Brief us first

Stage 2 is with different people. We will not have seen your Stage 1 session.

So the first two or three minutes are yours. Tell us:

- the flow you decided on in Stage 1
- the slice you chose
- how you will break the hour into iterations

Brief from your own record of Stage 1: the slice you wrote down, your rough
wireframes and the photo of the board.

## The task

Build your slice as a small design system, against the working backend in this
repo.

**The aim:** your slice running in the browser, made from components that also
exist in your design file.

Accessibility is a requirement in the brief. It applies to what you build here.

### A small design system

Small means the three or four components your slice needs. For example a button,
a text field with its error state, and a status message. Each one is:

- named
- shown with its states
- built on the tokens

Shown with its states means the states are laid out in your design file and can
be reached in code. Built on the tokens means the same on both sides: colours,
text sizes and spacing come from a variable, not a typed value.

That is all we mean by a design system here.

The tokens are a starting set and do not cover everything. Anything your slice
needs that is missing goes in `frontend/src/styles/tokens.candidate.css`.

### Both sides, in either order

By the end, the system exists in two places:

- **In a design tool.** Figma, the Paper app or whatever you use.
- **In code.** In `frontend/`, running in the browser.

Start from either side. We want to see both. Around halfway, if we have seen only
one side, we will ask to see the other.

### Iterations

Work in iterations. Each iteration ends with something that works and adds to the
system. Something that works can be in the design tool or in code.

Keep each one small: one component, one screen or one state. Not the whole slice
in one step. About three fit in the build.

At each boundary we will ask what the iteration added.

### The three states

You chose your slice in Stage 1 to cover three states:

1. A step where the customer enters information.
2. A state where the customer is waiting on us.
3. A result from the backend that is not a yes.

Two screens is enough. One screen can carry two of the states.

The backend's messages are written for a developer. The words a customer reads
are yours to write.

## Where to look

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
| `sample-documents/` | Three files to upload, one for each result |
| `CLAUDE.md` | Written for your agent. Pointing it here is a reasonable first move |

---

## Using the time

A suggestion, not a rule:

- **The first 2 or 3 minutes.** Brief us.
- **The next 40 or so.** Your iterations.
- **About the last 10.** Talk us through what you made, in the design tool and in
  code.

You should already have `make setup` and `make generate` done from the pre-read.
If anything is broken on the day, say so straight away. That is our problem, not
yours.

## How to reach each state

The backend checks nothing for real. Simple rules decide every result, so you can
reach any state on purpose. These tools are yours to use, while you build and
while you show us.

**The surname decides the result of a submitted application.**

| Surname       | After you submit                                                                       |
| ------------- | -------------------------------------------------------------------------------------- |
| `pass`        | Approved, 6 seconds later                                                              |
| `fail`        | Declined, 6 seconds later. It is final and nothing can change afterwards               |
| `info`        | More information needed, 6 seconds later. A new document and another submit can follow |
| Anything else | Stays in review for ever, until you deliver a result yourself                          |

Capitals and the spaces around the surname make no difference. While an
application is in review its checks settle one after another. For `pass`, `fail`
and `info` the result arrives with the third. For any other surname the third
check stays pending.

**The file name decides the result of an upload.**

| File                           | After you upload it                    |
| ------------------------------ | -------------------------------------- |
| `sample-documents/clear.png`   | Accepted, 4 seconds later              |
| `sample-documents/blurry.png`  | Rejected as blurry, 4 seconds later    |
| `sample-documents/expired.png` | Rejected as expired, 4 seconds later   |

**Results arrive later.** The backend never pushes anything to the app. The app
asks again until the answer has changed.

**To keep an application in review,** use any surname other than `pass`, `fail`
or `info`. It stays in review until you end the wait yourself:

```bash
make result OUTCOME=declined
```

`OUTCOME` is `approved`, `declined` or `more_info_needed`. The result goes to the
application in review that was submitted most recently. Add `APP=<id>` to choose
another. If nothing is in review, it says so and changes nothing. It works whether
or not `make dev` is running.

**To keep an upload in processing for longer,** stop `make dev` and start it
again with a longer delay:

```bash
DOCUMENT_DELAY_SECONDS=30 make dev
```

Every upload then takes 30 seconds to settle, not 4.

## Commands

| Command | What it does |
| --- | --- |
| `make dev` | Runs the API on port 8000 and the app on port 5173 |
| `make result OUTCOME=more_info_needed` | Delivers a result now |
| `make reset` | Puts the five example applications back and removes the rest |
| `make lint` | Type-checks the app, and checks the backend and `tokens.json` |
| `curl localhost:8000/api/applications` | Lists every application, newest first |

`bun add <package>` in `frontend/` if you want a dependency. Any library is
allowed. The components are still yours to make, on the tokens.

---

## We mark how you work, not whether you finish

Running code in the browser is the aim. But we mark how you work, not whether you
finish.

**These will not count against you:**

- not reaching all three states
- not finishing every component
- a rough design file
- stopping to think
- asking us questions
- changing your plan
- your choice of tools or libraries

## What we are paying attention to

Mostly how you work, not what you type.

- **Iterations.** How you cut the work into them.
- **Reuse.** Whether the system grows by reuse.
- **Two places, one system.** Whether the design file and the code stay in step.
- **Your agent.** How you direct it, and how you check what it produces.
- **The hard states.** How the waiting state and the result that is not a yes are
  handled, including the words.
- **Accessibility.** Whether it turned into decisions.

---

## The last ten minutes

We stop building and you talk us through what you made: the system in your design
tool, the same system in code, and how the two line up.
