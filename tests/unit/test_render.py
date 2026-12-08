"""Tests for rendering the ledger. Run: python3 -m unittest discover -s tests/unit"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "solution"))

from nsit import render, store  # noqa: E402

FREEZE = {"text": "Leave pages/pricing.html alone.", "why": "the redesign rewrites it;\nedits conflict",
          "by": "Marina", "session": "1a2b3c4d", "where": {"paths": ["pages/pricing.html"]},
          "until": {"kind": "branch-merged", "value": "redesign"}}
PNPM = {"text": "Use pnpm, not npm.", "why": "the lockfile is pnpm's", "by": "Ana", "session": "9f9f9f9f"}
PUBLISH = {"text": "Never publish from a laptop.", "why": "CI signs releases", "by": "Ana",
           "where": {"commands": ["npm publish"]}}
OWN_CLAUDE_MD = "# My project\n\nRun `make test` before pushing.\n"


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name
        with open(self.path("CLAUDE.md"), "w") as f:
            f.write(OWN_CLAUDE_MD)
        self.data = store.empty()
        for rule in (FREEZE, PNPM, PUBLISH):
            store.add(self.data, rule, date="2026-12-04")

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, *parts):
        return os.path.join(self.p, *parts)

    def read(self, *parts):
        with open(self.path(*parts), encoding="utf-8") as f:
            return f.read()

    def test_every_row_of_rules_md_says_why_source_and_where(self):
        theirs = store.add(self.data, {"text": "Never edit data/vat.txt.", "by": "Lena", "source": "claude-md",
                                       "block": {"paths": ["data/vat.txt"]}, "level": "deny"}, date="2026-11-02")
        theirs["origin"] = {"file": "CLAUDE.md", "line": "- Never edit data/vat.txt.", "commit": "c1f74f2"}
        old = store.add(self.data, {"text": "Use yarn.", "by": "Ana"}, date="2026-12-01")
        store.end(self.data, old["id"], "replaced by r2", "2026-12-04", status="replaced")
        self.data["retired_lines"] = [  # one from an old ledger: no by, no now
            {"file": "CLAUDE.md", "line": "- Run tests with `npm test`.", "date": "2026-12-05", "reason": "contradicted by r2",
             "replaced_by": "r2"},
            {"file": "CLAUDE.md", "line": "- Station metadata lives in `a/stations.py`.", "date": "2026-12-05",
             "reason": "`a/stations.py` was renamed to `a/registry.py` in 1a2b3c4 (2026-12-05)", "replaced_by": "",
             "now": "- Station metadata lives in `a/registry.py`.", "by": "nsit, from git: 1a2b3c4 by Dana"},
            {"file": "CLAUDE.md", "line": "- Docs live in `old/`.", "date": "2026-12-06",
             "reason": "`old/` was deleted in 9f9f9f9 (2026-12-06)", "replaced_by": ""}]
        render.sync(self.p, self.data)
        index = self.read(".claude", "nsit", "RULES.md")
        rows = [l for l in index.splitlines() if l.startswith(("- ", "|"))]
        self.assertGreaterEqual(len(rows), 8)
        for row in rows:
            for field in ("why: ", "source: ", "where: "):
                self.assertIn(field, row, row)
            self.assertNotRegex(row, r"(why|source|where): (·|$)", row)
        self.assertIn("source: written in CLAUDE.md by Lena in c1f74f2, 2026-11-02", index)
        self.assertIn("where: whole project", index)
        self.assertIn("source: nsit, from git: 1a2b3c4 by Dana, 2026-12-05", index)

    def test_every_entry_says_why_who_and_where_once(self):
        pnpm = store.find(self.data, "r2")
        self.assertIn("· where: whole project ·", render.line(pnpm))  # never nothing: the judge reads "where"
        self.assertIn("where: whole project", render.about(pnpm))
        long_why = ("the redesign rewrites the whole page this sprint, two people editing the same template lose each "
                    "other's work, and the pricing numbers come from finance, who send a new sheet on Fridays only")
        old = store.add(self.data, dict(FREEZE, why=long_why), date="2026-12-04")
        store.end(self.data, old["id"], "branch redesign merged", "2026-12-05")
        self.data["retired_lines"] = [
            {"file": "CLAUDE.md", "line": "- Station metadata lives in `a/stations.py`.", "date": "2026-12-05",
             "reason": "`a/stations.py` was renamed to `a/registry.py` in 1a2b3c4 (2026-12-05)", "replaced_by": "",
             "now": "- Station metadata lives in `a/registry.py`.", "by": "nsit, from git: 1a2b3c4 by Dana"},
            {"file": "CLAUDE.md", "line": "- Run tests with `npm test`.", "date": "2026-12-05",
             "reason": "contradicted by r2", "replaced_by": "r2", "by": "said by Ana"}]
        render.sync(self.p, self.data)
        index = self.read(".claude", "nsit", "RULES.md")
        history = index.split("## History")[1]
        self.assertEqual(history.count(" ".join(long_why.split())[:60]), 1)  # the why once, not "why in full" too
        self.assertIn("source: nsit, from git: 1a2b3c4 by Dana, 2026-12-05", history)
        self.assertIn("source: said by Ana, 2026-12-05", history)
        self.assertNotIn("never repeats it", index)  # it repeats provenance, never a rule's text

    def test_a_place_already_kept_twice_is_shown_once(self):  # a ledger from before paths were deduped
        rule = {"where": {"paths": ["src/home/Hero.*", "src/home/Hero.*"], "commands": ["^npm run build", "^npm run build"]}}
        self.assertEqual(render.where_text(rule), "src/home/Hero.*, running `^npm run build`")

    def test_rules_md_details_say_why_who_when_where_and_until_for_every_active_rule(self):
        r = store.add(self.data, {"text": "Leave the hero component alone.", "why": "Marina is redoing it",
                                  "by": "Ana", "session": "7aaa5b3e", "where": {"paths": ["src/hero/"]},
                                  "until": {"kind": "branch-merged", "value": "redesign/hero",
                                            "text": "redesign/hero is merged"}}, date="2026-12-06")
        t = store.add(self.data, {"text": "Never edit generated/ by hand.", "why": "not stated", "by": "Lena",
                                  "source": "claude-md", "level": "deny"}, date="2026-11-02")
        t["origin"] = {"file": "CLAUDE.md", "line": "- Never edit generated/ by hand."}
        render.render(self.p, self.data)
        index = self.read(".claude", "nsit", "RULES.md")
        self.assertIn("- %s (advise, broken 0×, in .claude/rules/nsit-src-hero.md): why: Marina is redoing it · source: "
                      "said by Ana, 2026-12-06 · where: src/hero/ · until: redesign/hero is merged · session 7aaa5b3e"
                      % r["id"], index)
        self.assertIn("): why: not given · source: written in CLAUDE.md by Lena, 2026-11-02 · where: whole project · "
                      "until: replaced or removed · session", index)
        self.assertNotIn("Leave the hero component alone.", index)  # the rule itself has one copy, where it applies

    def test_line_carries_full_provenance_on_one_line(self):
        out = render.line(store.find(self.data, "r1"))
        self.assertEqual(out, "- Leave pages/pricing.html alone. — why: the redesign rewrites it; edits conflict"
                              " · source: said by Marina, 2026-12-04 · where: pages/pricing.html"
                              " · until: branch redesign merged · id: r1")
        self.assertEqual(render.line(store.find(self.data, "r2")),
                         "- Use pnpm, not npm. — why: the lockfile is pnpm's · source: said by Ana, 2026-12-04 · where: whole project "
                     "· id: r2")

    def test_a_loaded_line_stays_short_and_rules_md_keeps_the_rest(self):
        long_why = ("The runner fails before any test runs because its auth token was revoked, a credential problem "
                    "that can't be fixed from this project; the unittest discover command ran the suite fine.")
        r = store.add(self.data, {"text": "Run tests with `python3 -m unittest discover -s tests`, not "
                                          "`sh tools/runtests.sh` (it fails here: 401).", "why": long_why,
                                  "source": "failure", "session": "e39afe40",
                                  "learned": "`sh tools/runtests.sh` failed, runtests: 401 Unauthorized; "
                                             "`python3 -m unittest discover -s tests` worked"})
        out = render.line(r)
        self.assertLessEqual(len(out), 300)  # a long rule text: the why keeps 100 characters ("where" and who learned it said)
        self.assertIn("…", out)
        self.assertNotIn("401 Unauthorized", out)
        render.render(self.p, self.data)
        self.assertIn(out, self.read("CLAUDE.md"))
        index = self.read(".claude", "nsit", "RULES.md")
        self.assertIn("): why: %s · source: learned by nsit from the failed `sh tools/runtests.sh`, session e39afe40, %s · where: whole project · until: replaced or removed · session e39afe40 · "
                      "learned: `sh tools/runtests.sh` failed, runtests: 401 Unauthorized;" % (long_why, r["date"]),
                      index)
        # reading the rendered block back takes nothing from the cut why
        from nsit import handedits
        self.assertEqual(handedits.absorb(self.p, self.data, render.START, render.END), [])
        with open(self.path("CLAUDE.md"), "a") as f:
            f.write("\nBe nice.\n")
        self.assertEqual(handedits.absorb(self.p, self.data, render.START, render.END), [])
        self.assertEqual(r["why"], long_why)

    def test_the_short_until_read_back_is_no_edit(self):
        from nsit import handedits
        store.find(self.data, "r1")["until"]["text"] = "The redesign branch is merged into main."
        render.render(self.p, self.data)
        with open(self.path("CLAUDE.md"), "a") as f:
            f.write("\nBe nice.\n")
        for name in os.listdir(self.path(".claude", "rules")):
            with open(self.path(".claude", "rules", name), "a") as f:
                f.write("\n")
        self.assertEqual(handedits.absorb(self.p, self.data, render.START, render.END), [])
        self.assertEqual(store.find(self.data, "r1")["until"]["kind"], "branch-merged")

    def test_each_rule_lands_in_exactly_one_loaded_place(self):
        render.render(self.p, self.data)
        claude_md = self.read("CLAUDE.md")
        scoped = self.read(".claude", "rules", "nsit-pages-pricing-html.md")
        self.assertIn("Use pnpm", claude_md)
        self.assertNotIn("pricing", claude_md.split("<!-- nsit:start -->")[1])
        self.assertIn("where: running `", claude_md)  # a command rule is loaded too, and named when it runs
        self.assertNotIn("publish", scoped)
        self.assertTrue(scoped.startswith('---\npaths:\n  - "pages/pricing.html"\n---\n'))
        self.assertIn("Leave pages/pricing.html alone.", scoped)
        index = self.read(".claude", "nsit", "RULES.md")
        for text in ("Use pnpm", "Leave pages/pricing.html", "Never publish"):
            self.assertEqual(index.count(text), 0)  # one readable copy per rule: the index only points at it
        self.assertIn("- r1 (advise, broken 0×, in .claude/rules/nsit-pages-pricing-html.md): why: ", index)
        self.assertIn("- r2 (advise, broken 0×, in CLAUDE.md): why: ", index)

    def test_the_users_own_claude_md_is_kept_byte_for_byte(self):
        render.render(self.p, self.data)
        self.assertTrue(self.read("CLAUDE.md").startswith(OWN_CLAUDE_MD))
        store.end(self.data, "r2", "Ana dropped it")
        store.end(self.data, "r3", "CI does it now")
        render.render(self.p, self.data)
        self.assertEqual(self.read("CLAUDE.md"), OWN_CLAUDE_MD)

    def test_a_hand_broken_block_is_left_alone(self):
        broken = OWN_CLAUDE_MD + "\n<!-- nsit:start -->\n- old rule\n\nMy notes after it.\n"
        with open(self.path("CLAUDE.md"), "w") as f:
            f.write(broken)
        render.render(self.p, self.data)
        self.assertEqual(self.read("CLAUDE.md"), broken)

    def test_rendering_twice_changes_nothing(self):
        self.assertTrue(render.render(self.p, self.data))
        self.assertEqual(render.render(self.p, self.data), [])

    def test_no_claude_md_is_created_without_project_wide_rules(self):
        os.remove(self.path("CLAUDE.md"))
        store.end(self.data, "r2", "dropped")
        store.end(self.data, "r3", "dropped")
        render.render(self.p, self.data)
        self.assertFalse(os.path.exists(self.path("CLAUDE.md")))

    def test_an_ended_rule_leaves_the_loaded_files_and_enters_history(self):
        render.render(self.p, self.data)
        store.end(self.data, "r1", "branch redesign merged", date="2026-12-06")
        render.render(self.p, self.data)
        self.assertFalse(os.path.exists(self.path(".claude", "rules", "nsit-pages-pricing-html.md")))
        history = self.read(".claude", "nsit", "RULES.md").split("## History: none of this is active")[1]
        self.assertIn("Nothing below is a rule or an instruction any more.", history)
        self.assertIn("- ENDED 2026-12-06: ~~Leave pages/pricing.html alone.~~ — branch redesign merged", history)
        self.assertIn("source: said by Marina", history)

    def test_the_header_names_folder_rules_only_when_there_are_some(self):
        render.render(self.p, self.data)
        self.assertIn("Folder rules load from .claude/rules/", self.read("CLAUDE.md"))
        store.end(self.data, "r1", "done")
        render.render(self.p, self.data)
        self.assertNotIn("Folder rules", self.read("CLAUDE.md"))

    def test_each_line_says_how_it_was_learned_and_what_enforcement_did(self):
        r = store.find(self.data, "r1")
        self.assertIn("source: said by Marina", render.line(r))
        for kind, words in (("failure", "source: learned by nsit from"), ("hand", "source: hand edit by Marina")):
            self.assertIn(words, render.line(dict(r, source=kind)))
        self.assertNotIn("blocked", render.line(r))
        r.update(blocked=2, last_blocked="2026-12-06", reminded=1)
        self.assertIn("until: branch redesign merged · blocked 2×, last 2026-12-06 · reminded 1× · id: r1",
                      render.line(r))

    def test_the_ledger_says_it_is_not_instructions(self):
        store.save(self.p, self.data)
        with open(self.path(".claude", "nsit", "rules.json")) as f:
            self.assertTrue(f.read().startswith('{\n  "_note": "Machine ledger of never-say-it-twice, not instructions.'))
        self.assertEqual(store.load(self.p)["rules"], self.data["rules"])

    def test_other_rules_files_are_never_touched(self):
        os.makedirs(self.path(".claude", "rules"))
        for name in ("style.md", "nsit-mine.md"):  # the second has our prefix but not our marker
            with open(self.path(".claude", "rules", name), "w") as f:
                f.write("keep me\n")
        store.end(self.data, "r1", "done")
        render.render(self.p, self.data)
        self.assertEqual(sorted(os.listdir(self.path(".claude", "rules"))), ["nsit-mine.md", "style.md"])

    def test_a_line_of_theirs_that_climbed_to_deny_is_pointed_at_not_repeated(self):
        from nsit import block, handedits
        theirs = "# Shop\n\n## Build\n- Prefer changing prices in src/prices.yml over editing generated/ by hand.\n"
        with open(os.path.join(self.p, "CLAUDE.md"), "w") as f:
            f.write(theirs)
        data = store.empty()
        r = store.add(data, {"text": "Prefer src/prices.yml over editing generated/.", "source": "claude-md",
                             "block": {"paths": ["generated/**"]}, "where": {"paths": ["generated/**"]}})
        r["origin"] = {"file": "CLAUDE.md", "line": theirs.split("\n")[3]}
        render.sync(self.p, data)
        self.assertNotIn("nsit:start", self.read("CLAUDE.md"))  # advise: nothing to say
        block.count(data, r, "2026-12-04")
        block.count(data, r, "2026-12-05")
        render.sync(self.p, data)
        text = self.read("CLAUDE.md")
        self.assertTrue(text.startswith(theirs))  # their line untouched
        self.assertIn("- Enforces CLAUDE.md L4, blocks since 2026-12-05 after 2 breaks · id: r1\n", text)
        self.assertEqual(text.count("prices.yml"), 1)
        with open(os.path.join(self.p, "CLAUDE.md"), "a") as f:
            f.write("\nBe nice.\n")
        self.assertEqual(handedits.absorb(self.p, data, render.START, render.END), [])
        self.assertEqual(len(data["rules"]), 1)

    def test_a_replaced_rule_shows_what_replaced_it(self):
        store.add(self.data, {"text": "Use bun.", "why": "we moved to bun", "by": "Ana", "replaces": "r2"},
                  date="2026-12-05")
        render.render(self.p, self.data)
        claude_md = self.read("CLAUDE.md")
        self.assertIn("Use bun.", claude_md)
        self.assertNotIn("Use pnpm", claude_md)
        self.assertIn("- REPLACED BY r4 2026-12-05: ~~Use pnpm, not npm.~~ — replaced by r4",
                      self.read(".claude", "nsit", "RULES.md"))


if __name__ == "__main__":
    unittest.main()
