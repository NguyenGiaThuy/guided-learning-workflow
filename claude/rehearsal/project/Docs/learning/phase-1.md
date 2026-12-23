# Phase 1

## Notes for later

- The importer reads the sample file. It does not report its progress yet.

## Answers

### q1
The step runs once per loop, and I multiply by the time that has passed.
After a hint: the speed is per second, so the number of steps does not matter.

## Concept summary

### Processing loop
Idea: read the input, do a little work, save it, again and again (usual name: polling loop with elapsed time). Here `Importer.Run` gets the seconds since the last step. It resembles a request loop that also runs when nobody sends a request. Alternative not chosen: a fixed time step. What went wrong: at first the importer was twice as fast on a fast computer.

## Lessons

- Multiply by the time of the step.
- Small steps are easier to test than a whole import.
- Do differently: write the numbers down before tuning.

## Process

Surprised me: how much of the speed comes from one number
Differently: write the numbers down before tuning

## Scorecard

Build: 1/1 owner scripts pass their tests. Highest help level: Owner 1 Importer 2.
Predict: 1/1 tweaks had the right predicted direction.
Performance: 1/1 targets met.
Explain: Processing loop: with help.
Process: Surprised me: how much of the speed comes from one number | Differently: write the numbers down before tuning
