# Product

## Register

brand

## Users

Securities counsel, general counsel, and the cross-functional incident working groups
(legal, security, finance, IR) at public companies and the outside law firms that advise
them. They arrive under acute pressure: a cybersecurity incident has occurred and the SEC
Form 8-K Item 1.05 four-business-day disclosure clock is running. They are sophisticated,
risk-averse, and skeptical of software that claims to "decide" anything for them. Their job
is to reach a *defensible* materiality determination and produce a board-ready record before
the window closes, without fabricating facts or outsourcing judgment.

## Product Purpose

Materiality OS is a decision-support workbench for SEC Form 8-K Item 1.05 cybersecurity
materiality determinations. It does not make the call; it makes the call *defensible*. It
produces four traceable artifacts (a materiality memo mapped to Basic v. Levinson factors,
a FAIR Monte Carlo loss quantification, a structured qualitative-factor record, and a
first-draft 8-K for Item 1.05 or the Item 8.01 Gerding alternative) from a single incident
dossier, deterministically and with no LLM in the decision loop. The landing page exists to
convert sophisticated legal buyers into a 15-minute walkthrough by establishing credibility,
conveying the stakes, and proving the product is rigorous rather than hype.

## Brand Personality

Authoritative, precise, composed-under-pressure. The voice is that of an expert peer who
respects the reader's expertise: it states stakes plainly (real SEC penalties, real clock)
without alarmism, and it never overclaims. Three words: **defensible, exact, urgent-but-calm.**
The emotional arc is urgency resolving into control: the clock is the hook, but the payoff
is the confidence that counsel will reach a sound, documented determination before it runs
out. Tone is editorial and engineered, not salesy. Credibility comes from specificity
(named statutes, named cases, named settlements, reproducible numbers), not adjectives.

## Anti-references

- **Generic SaaS startup**: gradient blobs, rounded pastel cards, friendly-mascot energy,
  the hero-metric template, "Sign up free" growth-hacking patterns. This audience reads that
  as unserious.
- **Consumer / playful**: bright casual palettes, emoji-forward copy, marketing-bro
  enthusiasm, exclamation points. Wrong tone for general counsel under a regulatory clock.
- Also avoid the obvious category reflexes: legaltech navy-and-gold with stock courthouse
  imagery, and cyber/AI neon-on-black hacker aesthetics.

## Design Principles

1. **Defensibility is the product, so the page must look defensible.** Specific, sourced,
   reproducible. Every claim traces to a citation or a number a skeptic could check.
2. **Urgency resolves into control.** Lead with stakes and the clock, but the felt
   destination is composure: this tool gets you there in time. Never leave the reader anxious.
3. **Expert-to-expert restraint.** Respect the reader's sophistication. State, don't sell.
   No hype, no overclaiming, no adjective inflation.
4. **Show the work.** Prove rigor with real artifacts (terminal output, settlement figures,
   statute and case names) rather than asserting it.
5. **Engineered, not decorated.** Motion and visual flourish must earn their place by
   reinforcing the message (the clock = the deadline); decoration for its own sake undercuts
   credibility.

## Accessibility & Inclusion

Target WCAG 2.1 AA: AA contrast on all text and meaningful UI against the dark surface.
Honor `prefers-reduced-motion` for the heavy hero motion (the pulsing warning band, the
60-second looping countdown clock, the escalating animations) by reducing or stilling them.
Ensure the page is fully legible and the value proposition intact with motion and JavaScript
disabled. No information conveyed by color alone (e.g. the warning escalation states).
