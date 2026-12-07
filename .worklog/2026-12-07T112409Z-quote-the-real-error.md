# A lesson quotes the real error

**Their words:**

> merged #148-#152. learn-failure 5/5 is what we needed
>
> last one before the freeze: the error quoted in a lesson must be the real error, not a line of the script that printed it. 3/5 quoted the runners own "docker run ..." line. take the quote from stderr or the error lines of the failing call, never from text that is the command itself or a source line echoed by cat/sed/head. failing test with that shape, then learn-failure 5x haiku, report how many quote the real error
>
> after that, features are frozen. bugs only, and only if i bring them. tomorrow is the readme read-through and the video

**What I did:**

No helper agents. I did all of it myself.

- **Shape:** from this morning's transcripts, the shape was one call that `cat`s the runner and then runs it. The source came first in the output, and its `exec docker run …` line matched the loose error fallback through "invalid" in the `.invalid` registry name.
- **Test:** wrote a failing test with that exact shape, plus a command echoed back by `set -x`. Saw it fail.
- **Fix (#153):** `summary()` gets the command, and leaves out every line of a project file that a reader in the same call printed (cat, head, tail, sed -n…), and the command itself echoed back. An error line that names the command stays.
- **Checks:** unit and hook tests pass.
- **learn-failure 5× on haiku:** 11/11 every run, and 5/5 lessons quote the real error ("Unable to find image…"). No kept file holds the script line.
- **Cleanup:** deleted the 5 kept test folders and my run folder by literal path, after listing them.

**Files changed:**

- solution/nsit/learn.py, tests/unit/test_learn.py (#153)
- this entry

**Where it stands:** Waiting for them: #153 and this entry are open against main. Features are frozen from here: bugs only, and only ones they bring.
