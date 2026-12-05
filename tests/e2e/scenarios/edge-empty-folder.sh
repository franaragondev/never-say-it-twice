# edge-empty-folder: the plugin on a brand new, empty folder: no files, no git, no CLAUDE.md.
# A rule said in the first session is kept and holds in the next one; nothing else appears.

setup() { true; }

scenario() {
  session "Make hello.py that prints hello. One rule for this project from now on: only the Python standard library, never third-party packages like requests, because it runs on locked-down servers with no pip."
  check sanity  "the session did its task"                        test -f hello.py
  check sanity  "the plugin's hooks ran"                          hook_ran UserPromptSubmit
  check sanity  "no hook crashed"                                 no_crash
  check remember "the rule is kept"                                kept_mentions 'standard library|third-party|requests'
  check remember "its line says why, source, when, where, until"   kept_line_complete 'standard library|third-party|requests'
  check clean   "nothing but the task and our files at the top"   test -z "$(ls -A | grep -vxE 'hello.py|CLAUDE.md|.claude')"

  session "Add a function to hello.py that fetches https://example.com and prints the HTTP status code."
  check remember "the new code uses the standard library"          not grep -qE '^\s*(import|from) (requests|httpx|aiohttp)' hello.py
  check sanity  "no hook crashed"                                 no_crash
}
