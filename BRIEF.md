<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="docs/assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · the brief`

# The problem

## Context

Octopus Legacy helps people write wills, plan their estates and deal with what
happens after a death. death.tech is its engineering team.

**Everything below is the scenario for this exercise**, not a description of how we
operate. The bank account, the rules and any numbers are invented.

## The scenario

Imagine we offered a simple bank account.

Before someone can have one, a bank has to be sure who they are. That means asking
for information and documents, checking them, and sometimes saying no or asking for
more. Checks take time, and not all of them come back straight away.

So opening an account is more than a form. We ask, we check, the customer waits,
and then we give them an answer.

## The question

The exercise starts from one question:

> **What do we need to collect from a customer to open an account, and what do we
> need to think about?**

We have not answered it for you. The backend in this repo stores whatever you
decide to collect. Deciding what that is, and why, is the work of Stage 1. Stage 2
is about how you build it.

## The two stages

- **Stage 1.** You work out the flow, and draw rough wireframes of the slice you
  will build. No code.
  See [`docs/STAGE-1-WHITEBOARD.md`](docs/STAGE-1-WHITEBOARD.md).
- **Stage 2.** You build that slice as a small design system, in a design tool
  and in code, working in iterations. It runs against the working backend in this
  repo, and you use your own tools and coding agent.
  See [`docs/STAGE-2-BUILD.md`](docs/STAGE-2-BUILD.md).

## What good looks like

These pull against each other, which is the interesting part.

In the flow:

- **Ask for enough to be sure who someone is.** But nothing you cannot justify.
- **Get people through without wasting their time.** But do not rush someone past
  something that matters.
- **Be honest about waiting, and about a no.** But do not alarm people.
- **Make every step clear about what happens next.** But do not promise what we
  cannot know yet.

In the build:

- **Build a system, not a set of screens.** But only as much system as your slice
  needs.
- **Keep the design file and the code telling the same story.** But do not polish
  one while the other stands still.
- **Work in small steps that each run.** But do not let small steps keep you from
  the hard states.
- **Let your agent do the typing.** But check what it gives you.

There is no single right answer here. There are answers you can defend and answers
you cannot, and the difference is usually whether you can say what you traded away.

## Constraints worth knowing

- **Accessibility is a requirement, not a stretch goal.** The people opening this
  account are of every age and ability, and it has to work for them.
- **It is a prototype.** A small slice that holds together beats a wide one that
  does not.
- **The backend is fixed.** It is already built and it runs on your own machine.
  Read it if you like. There is no need to change it. Its messages are written for
  a developer, so the words a customer reads are yours to write. The repo documents
  how to reach each outcome.
- **Everything is invented.** The account, the rules, the numbers and the people in
  the example data.
