"""Tests for the stale-reference check. Run: python3 -m unittest discover -s tests/unit"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import notify, render, stale, store  # noqa: E402

PKG = {"scripts": {"test": "node t.js", "lint": "eslint ."}}


class StaleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        self.data = store.empty()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.p, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def read(self, rel="CLAUDE.md"):
        with open(os.path.join(self.p, rel), encoding="utf-8") as f:
            return f.read()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", "-C", self.p] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def repo(self, claude, files):
        self.git("init", "-q")
        self.write("CLAUDE.md", claude)
        for rel, text in files.items():
            self.write(rel, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "start")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "--short", "HEAD")

    def test_a_removed_script_with_nothing_in_its_place_is_kept_and_marked_stale(self):
        # an instruction to run checks never vanishes: ho-stale-make-target lost its only one
        self.repo("# Shop\n- Lint with `npm run lint`.\n- Be nice.\n", {"package.json": PKG})
        self.write("package.json", {"scripts": {"test": "node t.js"}})
        sha = self.commit("drop eslint")
        events = stale.apply(self.p, self.data)
        render.sync(self.p, self.data)
        self.assertEqual(self.read(), "# Shop\n- Lint with `npm run lint`.\n- Be nice.\n")
        self.assertEqual(events[0][0], "flagged")
        self.assertIn("Nothing clearly replaces it", notify.line(events[0], self.data))
        self.assertIn("STALE in CLAUDE.md line 2: Lint with `npm run lint`. — `npm run lint` is no longer a script "
                      "in package.json (removed in %s" % sha, self.read(".claude/nsit/RULES.md"))

    def test_a_renamed_script_or_target_is_replaced_in_place(self):
        self.repo("- Lint with `npm run lint`.\n- Check with `make check`.\n",
                  {"package.json": PKG, "Makefile": "check:\n\tpython3 -m unittest -q\n"})
        self.write("package.json", {"scripts": {"test": "node t.js", "lint:js": "eslint ."}})  # same command
        self.write("Makefile", "verify:\n\tpython3 -m unittest -q\n\techo verify >>.make-runs\n")  # same commit
        self.commit("rename to match CI")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Lint with `npm run lint:js`.\n- Check with `make verify`.\n")
        self.assertEqual([e[0] for e in events], ["rewrote", "rewrote"])
        self.assertIn("renamed to `make verify`", events[1][1]["reason"])

    def test_a_renamed_function_is_replaced_and_a_deleted_one_kept_and_marked(self):
        # ho-spanish-stale (holdout, 0/3): `formatear_precio()` was renamed everywhere; only paths were checked
        claude = ("- Para mostrar precios usa siempre `formatear_precio()` de `utils/dinero.py`.\n"
                  "- Valida con `validar_carrito`.\n- Usa `pnpm` y `print_debug`.\n")
        self.repo(claude, {"utils/dinero.py": "def formatear_precio(c):\n    return c\n\n\ndef validar_carrito(c):\n"
                                              "    return c\n",
                           "resumen.py": "from utils.dinero import formatear_precio\nx = formatear_precio(1)\n"})
        self.assertEqual(stale.check_lines(self.p, stale.history(self.p)), [])  # all there: nothing to do
        for rel in ("utils/dinero.py", "resumen.py"):
            self.write(rel, self.read(rel).replace("formatear_precio", "formato_precio")
                       .replace("\n\n\ndef validar_carrito(c):\n    return c\n", "\n"))
        sha = self.commit("renombrar formatear_precio a formato_precio, quitar validar_carrito")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), claude.replace("formatear_precio", "formato_precio"))
        self.assertEqual([e[0] for e in events], ["rewrote", "flagged"])
        self.assertIn("`formatear_precio` was renamed to `formato_precio` in %s" % sha, events[0][1]["reason"])
        self.assertIn("`validar_carrito` is gone from the code (removed in %s" % sha, events[1][1]["reason"])
        self.write("notes.py", "validar_carrito = None\n")  # still somewhere, even untracked: not stale
        self.assertEqual([a for a, *_ in stale.check_lines(self.p, stale.history(self.p))], [])

    def test_a_renamed_function_is_seen_when_claude_md_is_a_symlink_to_agents_md(self):
        # the name still in AGENTS.md (the file behind CLAUDE.md) or in an @import is only said there, not code
        line = "- Format prices with `formatear_precio()`.\n@docs/precios.md\n"
        self.repo("", {"AGENTS.md": line, "docs/precios.md": "Siempre `formatear_precio()`.\n",
                       "utils/dinero.py": "def formatear_precio(c):\n    return c\n"})
        os.remove(os.path.join(self.p, "CLAUDE.md"))
        os.symlink("AGENTS.md", os.path.join(self.p, "CLAUDE.md"))
        self.commit("CLAUDE.md is AGENTS.md")
        self.write("utils/dinero.py", "def formato_precio(c):\n    return c\n")
        self.commit("rename")
        events = stale.apply(self.p, self.data)
        self.assertEqual([e[0] for e in events], ["rewrote"])
        self.assertIn("`formato_precio()`", self.read("AGENTS.md"))
        self.assertTrue(os.path.islink(os.path.join(self.p, "CLAUDE.md")))

    def test_a_target_a_fix_used_in_its_place_replaces_it(self):
        self.repo("- Check with `make check`.\n", {"Makefile": "check:\n\tpytest\nci:\n\truff .\n"})
        self.write("Makefile", "ci:\n\truff .\n\tpytest -q\n")
        self.commit("fold check into ci")
        store.add(self.data, {"text": "Use `make ci`, not `make check`.", "why": "check is gone", "level": "advise",
                              "source": "failure", "learned": "`make check` failed, exit 2: No rule to make target "
                                                              "'check'; `make ci` worked"})
        stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Check with `make ci`.\n")

    def test_a_deleted_path_removes_the_line_and_names_the_commit(self):
        self.repo("- Deploy with `scripts/deploy.sh`.\n- Be nice.\n", {"scripts/deploy.sh": "echo"})
        self.git("rm", "-q", "scripts/deploy.sh")
        sha = self.commit("drop deploy script")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Be nice.\n")
        self.assertIn("`scripts/deploy.sh` was deleted in %s" % sha, events[0][1]["reason"])

    def test_a_renamed_path_rewrites_the_line(self):
        self.repo("- Deploy with `scripts/deploy.sh`.\n", {"scripts/deploy.sh": "echo deploy"})
        os.makedirs(os.path.join(self.p, "tools"))
        self.git("mv", "scripts/deploy.sh", "tools/deploy.sh")
        self.commit("move")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Deploy with `tools/deploy.sh`.\n")
        self.assertEqual(events[0][0], "rewrote")
        render.sync(self.p, self.data)
        self.assertIn("now: Deploy with `tools/deploy.sh`.", self.read(".claude/nsit/RULES.md"))

    def test_a_renamed_path_is_rewritten_even_when_the_line_names_live_ones(self):
        self.repo("- Release: bump `VERSION` in tidyup.py, then run `scripts/release.sh`.\n",
                  {"tidyup.py": "VERSION = 1", "scripts/release.sh": "echo release", "scripts/lint.sh": "echo"})
        os.makedirs(os.path.join(self.p, "ops"))
        self.git("mv", "scripts/release.sh", "ops/release.sh")
        self.commit("move")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Release: bump `VERSION` in tidyup.py, then run `ops/release.sh`.\n")
        self.assertEqual(events[0][0], "rewrote")

    def test_a_moved_folder_rewrites_the_line(self):
        self.repo("- Docs live in docs/guides/.\n", {"docs/guides/a.md": "a", "docs/guides/b.md": "b"})
        self.git("mv", "docs/guides", "handbook")
        self.commit("move docs")
        stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Docs live in handbook/.\n")

    def test_a_line_that_is_only_partly_stale_is_flagged_not_touched(self):
        claude = "- Run `npm test`, then `scripts/deploy.sh`.\n"
        self.repo(claude, {"scripts/deploy.sh": "echo", "package.json": PKG})
        self.git("rm", "-q", "scripts/deploy.sh")
        self.commit("drop")
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), claude)
        self.assertEqual(events[0][0], "flagged")

    def test_a_code_block_line_is_only_flagged(self):
        claude = "```\nnpm run lint\n```\n"
        self.repo(claude, {"package.json": {"scripts": {"test": "x"}}})
        self.assertEqual([e[0] for e in stale.apply(self.p, self.data)], ["flagged"])
        self.assertEqual(self.read(), claude)

    def test_a_path_git_never_had_is_not_stale(self):
        claude = "- Build output goes to dist/app.js, and/or build/.\n"
        self.repo(claude, {})
        self.assertEqual(stale.apply(self.p, self.data), [])
        self.assertEqual(self.read(), claude)

    def test_without_git_paths_are_left_alone_but_scripts_are_checked(self):
        self.write("CLAUDE.md", "- Deploy with `scripts/deploy.sh`.\n- Lint with `npm run lint`.\n")
        self.write("package.json", {"scripts": {"test": "x"}})
        events = stale.apply(self.p, self.data)
        self.assertEqual(self.read(), "- Deploy with `scripts/deploy.sh`.\n- Lint with `npm run lint`.\n")  # kept
        self.assertEqual([(e[0], e[1]["number"]) for e in events], [("flagged", 2)])  # and marked

    def test_our_rule_follows_a_renamed_file_and_ends_with_a_deleted_one(self):
        self.repo("", {"src/legacy.js": "1", "src/gone.js": "2"})
        moved = store.add(self.data, {"text": "Don't edit src/legacy.js by hand.", "where": {"paths": ["src/legacy.js"]}})
        dead = store.add(self.data, {"text": "Leave src/gone.js alone.", "where": {"paths": ["src/gone.js"]},
                                     "block": {"paths": ["src/gone.js"]}})
        self.git("mv", "src/legacy.js", "src/old.js")
        self.git("rm", "-q", "src/gone.js")
        self.commit("cleanup")
        events = stale.apply(self.p, self.data)
        self.assertEqual(moved["where"]["paths"], ["src/old.js"])
        self.assertEqual(moved["text"], "Don't edit src/old.js by hand.")
        self.assertEqual(dead["status"], "ended")
        self.assertIn("was deleted in", dead["ended"]["reason"])
        self.assertEqual(sorted(e[0] for e in events), ["ended", "moved"])

    def test_an_uncommitted_git_mv_counts(self):
        self.repo("- Run `scripts/deploy.sh` to ship.\n", {"scripts/deploy.sh": "x"})
        self.git("mv", "scripts/deploy.sh", "scripts/release.sh")
        stale.apply(self.p, self.data)
        self.assertIn("- Run `scripts/release.sh` to ship.", self.read())
        self.assertIn("uncommitted", json.dumps(self.data))

    def test_a_plain_mv_and_a_plain_rm_count(self):
        self.repo("- Run `scripts/deploy.sh` to ship.\n- See docs/old.md first.\n",
                  {"scripts/deploy.sh": "echo deploy\n", "docs/old.md": "old"})
        os.rename(os.path.join(self.p, "scripts/deploy.sh"), os.path.join(self.p, "scripts/release.sh"))
        os.remove(os.path.join(self.p, "docs/old.md"))
        stale.apply(self.p, self.data)
        text = self.read()
        self.assertIn("- Run `scripts/release.sh` to ship.", text)
        self.assertNotIn("docs/old.md", text)

    def test_a_missing_file_git_never_had_is_still_not_stale(self):
        self.repo("- Build output goes to dist/app.js.\n", {"src/a.js": "1"})
        stale.apply(self.p, self.data)
        self.assertIn("dist/app.js", self.read())

    def test_a_glob_rule_follows_its_renamed_folder_and_ends_with_it(self):
        self.repo("", {"generated/a.json": "1", "generated/sub/b.json": "2", "vendor/x.js": "3"})
        follow = store.add(self.data, {"text": "Never edit generated/** by hand.", "where": {"paths": ["generated/**"]},
                                       "block": {"paths": ["generated/**"]}})
        gone = store.add(self.data, {"text": "Leave vendor/*.js alone.", "where": {"paths": ["vendor/*.js"]},
                                     "block": {"paths": ["vendor/*.js"]}})
        os.makedirs(os.path.join(self.p, "build"))
        self.git("mv", "generated", "build/gen")
        self.git("rm", "-rq", "vendor")
        self.commit("move")
        stale.apply(self.p, self.data)
        self.assertEqual(follow["block"]["paths"], ["build/gen/**"])
        self.assertEqual(follow["where"]["paths"], ["build/gen/**"])
        self.assertEqual(follow["text"], "Never edit build/gen/** by hand.")
        self.assertEqual(gone["status"], "ended")

    def test_a_glob_with_no_folder_is_left_alone(self):
        self.repo("", {"a.md": "1"})
        r = store.add(self.data, {"text": "Keep *.md short.", "where": {"paths": ["*.md"]}})
        self.git("rm", "-q", "a.md")
        self.commit("rm")
        stale.apply(self.p, self.data)
        self.assertEqual(r["status"], "active")

    MAKE = ".PHONY: test lint\ntest:\n\tpytest\nlint:\n\truff .\nbuild: src/app.py\n\tpython -m build\n"

    def test_a_make_target_that_is_gone_is_kept_and_marked_with_why(self):
        claude = "# Tide\n- Lint with `make lint`.\n- Test with `make test`.\n- Make sure the docs build.\n"
        self.repo(claude, {"Makefile": self.MAKE})
        self.write("Makefile", self.MAKE.replace("lint:\n\truff .\n", "").replace(" lint", ""))
        sha = self.commit("drop ruff")
        stale.apply(self.p, self.data)
        render.sync(self.p, self.data)
        self.assertEqual(self.read(), claude)
        self.assertIn("`make lint` is no longer a target in the Makefile (removed in %s" % sha,
                      self.read(".claude/nsit/RULES.md"))

    def test_make_targets_we_cant_be_sure_of_are_left_alone(self):
        for makefile, line in [(self.MAKE, "- Release with `make -C docs release`."),
                               ("include common.mk\ntest:\n\tpytest\n", "- Lint with `make lint`."),
                               ("%:\n\t./run $@\n", "- Lint with `make lint`."),
                               ("$(TOOLS):\n\tgo build\n", "- Lint with `make lint`."),
                               (self.MAKE, "- Build with `make build`, then `make`."),
                               (self.MAKE, "- Run `make VERBOSE=1 test`.")]:
            self.write("Makefile", makefile)
            self.write("CLAUDE.md", line + "\n")
            self.assertEqual(stale.check_lines(self.p, None), [], line)
        os.remove(os.path.join(self.p, "Makefile"))
        self.assertEqual(stale.check_lines(self.p, None), [])  # no Makefile, no proof

    def test_a_make_target_git_never_saw_removed_is_not_stale(self):
        self.repo("- Run the tests with `make test`.\n", {"Makefile": ""})  # empty, or the target was never there
        self.assertEqual(stale.check_lines(self.p, stale.history(self.p)), [])
        self.write("Makefile", "lint:\n\truff .\n")
        self.commit("add lint")
        self.assertEqual(stale.check_lines(self.p, stale.history(self.p)), [])

    def test_a_package_manager_the_lockfile_contradicts_is_flagged_never_removed(self):
        self.repo("- Install with `npm install`.\n- Lint with `npm run gone`.\n- Use `pnpm i`, never `npm i`.\n",
                  {"package.json": PKG, "package-lock.json": "{}"})
        os.remove(os.path.join(self.p, "package-lock.json"))
        self.write("pnpm-lock.yaml", "lockfileVersion: 9\n")
        sha = self.commit("move to pnpm")
        plan = stale.check_lines(self.p, stale.history(self.p))
        self.assertEqual([(a, n) for a, n, *_ in plan], [("flag", 1), ("flag", 2)])
        self.assertIn("the lockfile is pnpm-lock.yaml: this project uses pnpm, not npm (package-lock.json was deleted "
                      "in %s" % sha, plan[0][3])
        before = self.read()
        stale.apply(self.p, self.data)
        self.assertEqual(self.read(), before)

    def test_no_lockfile_or_two_kinds_say_nothing_about_the_manager(self):
        self.write("CLAUDE.md", "- Install with `yarn install`.\n")
        self.assertEqual(stale.check_lines(self.p, None), [])
        self.write("package-lock.json", "{}")
        self.write("pnpm-lock.yaml", "x")
        self.assertEqual(stale.check_lines(self.p, None), [])
        os.remove(os.path.join(self.p, "pnpm-lock.yaml"))
        self.assertEqual(stale.check_lines(self.p, None)[0][0], "flag")

    def test_paths_in_skips_what_isnt_a_project_path(self):
        self.assertEqual(stale.paths_in("See https://x.io/a/b, /etc/hosts, ~/x/y, src/*.js, @scope/pkg, "
                                        "<dir>/x, ../up/x, v1.2 and `node ./scripts/b.mjs` or README.md."),
                         ["scripts/b.mjs", "README.md"])


if __name__ == "__main__":
    unittest.main()
