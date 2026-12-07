**Their words:**

> merged #169 #170. great run
>
> s08 is a real bug, not for later. "a partir de ahora las alturas del export van en metros" is exactly the change-of-mind moment the judges will replay in other words. i looked at the kept run: 24dac017 UserPromptSubmit silent 12130ms, no "model timeout" in the trace, and the feet rule still active in rules.json. so the model answered and something dropped it without a word
>
> 1. first make every drop say why. any path where capture gets an answer and keeps nothing must write one trace line: answer empty, parse failed, guard x, judged a repeat, merged into rN, whatever. that alone is worth a pr
> 2. then repro: replay that exact prompt against that rules.json and CLAUDE.md 5x on haiku, log the raw model answer and which drop fired. also an english version ("from now on export heights in metres, two decimals, the harbour office switched") 5x
> 3. fix the cause, test first. the old feet rule must be replaced in place, not a second rule next to it
> 4. rerun long-project 3x with the judge plus change-of-mind and change-of-mind-es 3x. table vs the ship run
>
> then we do the blind holdout, ill send it after this

**What I did:**

- #171: failing tests first. Then every path in capture that gets an answer and keeps nothing writes one fixed-word trace note: `drop: answer empty`, `drop: unreadable rule`, `drop: same block as rN`, `drop: not in their words` (after the retry). `skip: one-off over rN` was already there.
- Repro: I wrote a replay script in the scratchpad. It copies the kept project and sets git to the commit before s08. It drops `prompts.json` so the prompt isn't a repeat, wraps the real `claude` to log each raw answer, and runs the hook.
  - Spanish, 5× on main: all 5 kept the rule. In 2 of them the first answer was refused and only the retry was kept.
  - The refused answer said "Exporta las alturas de marea en metros, redondeadas a dos decimales, no en pies". "marea", "redondeadas" and "pies" translate the English feet rule, and the person never typed them, so grounding refused it as made up. The real s08 took 12.1 s, which fits both of its calls being refused.
  - English, 5× on main: 5/5 kept.
- #172: failing tests first (the s08 answer on both calls, English, and a one-off). When a rule that replaces one of ours is refused as not grounded, and the message says the change lasts, the person's own clause becomes the rule, in the old one's place.
- Reruns on main + #171 + #172:
  - Replays: 10/10 replaced r2 in place. 2 of them used the new fallback, with no retry.
  - change-of-mind and change-of-mind-es: 3/3 each.
  - long-project: s08 passed 3/3. The only failure is s05 scope, already in the ship run.
  - Judge per entry: why 1.49, source 1.57, where 1.74 (ship run: 1.51, 1.57, 1.75).
- I removed my worktree, 10 nsit-e2e folders and the replay copies by literal path.

**Files changed:**

- #171: solution/nsit/capture.py, tests/unit/test_every_drop_says_why.py.
- #172: solution/nsit/capture.py, tests/unit/test_change_of_mind_in_their_words.py.
- This entry.

**Where it stands:** Waiting for them to merge #171 and #172 (they merge cleanly in either order). Then the blind holdout they will send.
