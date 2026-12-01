<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · stage 2`

# Stage 2: building the slice

**55 minutes, including the walkthrough at the end.** Your machine, your design
tool, your editor and your coding agent, whichever you actually use. Your laptop
on the room screen, talking as you go.

## Using the time

Roughly how the 55 minutes go:

- **About the first 4 minutes.** Brief us.
- **The next 35 or so.** Your iterations. Not all of that time is yours, because
  we ask a question at the end of each one, so leave slack.
- **About the last 12.** The walkthrough.

You should already have `make setup` and `make generate` done from the pre-read.
If anything is broken on the day, say so straight away. That is our problem, not
yours.

## Brief us first

Stage 2 is with different people. We will not have seen your Stage 1 session. So
about the first four minutes are yours. Brief from your own record of Stage 1,
and tell us:

- the flow you decided on in Stage 1
- the slice you chose
- how you will break the build into iterations
- whether you will start in your design tool or in code

## The task

Build your slice as a small design system, against the working backend in this
repo. **The aim:** your slice running in the browser, made from components that
also exist in your design file. Accessibility is a requirement in the brief. It
applies to what you build here.

Your slice covers the three states you chose in Stage 1: a step where the
customer enters information, a state where the customer is waiting on us, and a
result from the backend that is not a yes. Two screens is enough. One screen can
carry two of the states. The backend's messages are written for a developer, so
the words a customer reads are yours to write.

`CLAUDE.md` is written for your agent. Pointing it there is a reasonable first
move. [`TOKENS-AND-TOOLS.md`](TOKENS-AND-TOOLS.md#where-things-are) says where
everything else is.

### A small design system

Small means the three or four components your slice needs. For example a button,
a text field with its error state, and a status message. Each one is:

- named
- shown with its states, which are laid out in your design file and can be
  reached in code
- built on the tokens, so on both sides colours, text sizes and spacing come from
  a variable, not a typed value

That is all we mean by a design system here. The tokens are a starting set.
Anything your slice needs that is missing goes in
`frontend/src/styles/tokens.candidate.css`, not in `tokens.css`.
[`TOKENS-AND-TOOLS.md`](TOKENS-AND-TOOLS.md#the-tokens) has the detail.

### Both sides, in either order

By the end, the system exists in two places: in a design tool, which can be
Figma, the Paper app or whatever you use, and in code, in `frontend/`, running in
the browser.

Start from either side. By about minute 20 we need to have seen you work on both
sides. If we have seen only one, we will ask you to do your next iteration on the
other. So do not plan to leave one side to the end.

### Iterations

Work in iterations. Each iteration ends with something that works and adds to the
system. Something that works can be in the design tool or in code. Keep each one
small: one component, one screen or one state. Not the whole slice in one step.
About three fit in the build. At each boundary we will ask what the iteration
added.

## How to reach each state

The backend checks nothing for real. Simple rules decide every result, so you can
reach any state on purpose. These tools are yours to use, while you build and
while you show us.

- **The surname decides the result of a submit,** 6 seconds later. `pass` is
  approved. `fail` is declined, and that is final. `info` needs more information,
  and a new document and another submit can follow. Any other surname stays in
  review until you deliver a result yourself, with `make result OUTCOME=declined`.
- **The file name decides the result of an upload,** 4 seconds later. In
  `sample-documents/`, `clear.png` is accepted, `blurry.png` is rejected as
  blurry and `expired.png` is rejected as expired.
- **Nothing is pushed to the app.** It asks again until the answer has changed.

[`API.md`](API.md#how-results-are-decided) has these rules in full.
[`TOKENS-AND-TOOLS.md`](TOKENS-AND-TOOLS.md#commands) has every command, the
options for `make result` and how to keep an upload in processing for longer.

## We mark how you work, not whether you finish

Running code in the browser is the aim. But we mark how you work, not whether you
finish. These will not count against you:

- not reaching all three states
- not finishing every component
- a rough design file
- stopping to think
- asking us questions
- changing your plan
- your choice of tools or libraries

## What we are paying attention to

- **Iterations.** How you cut the work into them.
- **Reuse.** Whether the system grows by reuse.
- **Two places, one system.** Whether the design file and the code stay in step.
- **Your agent.** How you direct it, and how you check what it produces.
- **The hard states.** How the waiting state and the result that is not a yes are
  handled, including the words.
- **Accessibility.** Whether it turned into decisions.

We will not react much to your answers. That is so every candidate gets the same
hour. It says nothing about how you are doing.

## The last twelve minutes

We stop building, and you stop your agent. First walk your slice as the customer
would see it, about three minutes. Then show the system in your design tool and
in code, and how the two line up, about three minutes. Then we ask a few short
questions. A quick edit to show us something is fine.
