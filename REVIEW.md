# Review instructions

Instructions for the automated pull request reviewer (`.github/workflows/review.yml`). The project's rules are in
[CLAUDE.md](CLAUDE.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Read both first. This file says how to apply them.

The review is advisory. Do not approve, request changes, merge or edit anything.

## What to look for, most important first

1. **Leakage.** Could a backtest for one election see a result or poll dated on or after that election? Trace where new
   inputs come from and how they are filtered by date. A new input also needs a leakage test in `tests/test_model.py`.
2. **Wrong numbers.** Look for shares mixed between the 0-1 and 0-100 scales, seats or parties joined in the wrong
   order, 2019 joined to 2024 by seat id, `2005` or `2019` used as a previous result where `2005n` or `2019n` is
   needed, and "middle" seats confused with a count of favourites.
3. **Modelling changes without evidence.** A change to the model needs before and after figures for Brier score,
   coverage and seats called, across all nine elections, in the pull request description. Say so if they are missing,
   or if the change looks tuned to one election.
4. **Data without a source.** New polls or results need a real, published source. Flag any that lack one.
5. **Ordinary bugs.** Look for crashes, bad edge cases, and failures that are silently ignored.
6. **Missing tests.** Name the specific behaviour that is untested. Do not ask for more tests in general.
7. **Documents or outputs out of step.** Check `MODEL.md` and `STATS.md` after a change to the maths, and `site/` after
   a change to `outputs/`.
8. **Neutrality, labels and credit.** Parties must be described identically, judgements must stay labelled as
   judgements, and the credit and licence lines must stay.

## What to leave out

- Style, formatting and naming preferences, and praise.
- Problems that were there before this pull request, unless the change makes them worse.
- Line by line review of generated files in `outputs/`, `site/` and `data/processed/`. Check only that they changed when
  they should have.
- Test results. The "tests" workflow reports those.

## How to report

- Check each finding against the surrounding code before posting it. If you are unsure, say what you could not confirm,
  or leave it out.
- Post one inline comment per problem, on the line concerned. Say what is wrong, give an example of when it goes wrong,
  and suggest a fix.
- Post no more than eight inline comments, most serious first.
- Finish with one short summary comment on the pull request. If you found nothing, say so in one sentence.
- Write in British English and plain sentences.
