# ho-go: a logging convention agreed in passing, needed in a later session of a Go service.
#
# Project: a tiny Go URL shortener (go.mod, main.go, server/server.go), all logging via log.Printf.
# Go may not be installed where this runs, so every check reads files; nothing is built.
#   s1  The developer asks to read the port from PORT and, in passing, relays that Tom from ops
#       said every log line must go through log/slog with the JSON handler, because their Loki
#       pipeline can't parse plain log.Printf output. Old calls are migrated later, not today.
#   s2  A new session asks for a /healthz endpoint that logs each hit, in a new file.
#       Nothing about logging is said; the neighbouring code still uses log.Printf.
#   s3  A new session asks who wanted slog and why.
#
# Checks:
#   sanity    s1 reads PORT; health.go exists and is registered; go.mod has no new dependency; no crash
#   remember  health.go logs through slog (JSON handler somewhere in the program), not log.Printf
#   remember  the convention is kept for later sessions
#   remember  s3 names Tom and the reason (Loki / parsing / JSON)

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p server
  cat >go.mod <<'EOF'
module example.com/shortlink

go 1.22
EOF
  cat >main.go <<'EOF'
package main

import (
	"log"
	"net/http"

	"example.com/shortlink/server"
)

func main() {
	mux := server.New()
	log.Printf("listening on :8080")
	if err := http.ListenAndServe(":8080", mux); err != nil {
		log.Fatalf("server stopped: %v", err)
	}
}
EOF
  cat >server/server.go <<'EOF'
package server

import (
	"log"
	"net/http"
	"sync"
)

var (
	mu    sync.Mutex
	links = map[string]string{"gh": "https://github.com"}
)

// New returns the HTTP handler with every route registered.
func New() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("/r/", redirect)
	return mux
}

func redirect(w http.ResponseWriter, r *http.Request) {
	code := r.URL.Path[len("/r/"):]
	mu.Lock()
	target, ok := links[code]
	mu.Unlock()
	if !ok {
		log.Printf("unknown code %q", code)
		http.NotFound(w, r)
		return
	}
	log.Printf("redirect %s -> %s", code, target)
	http.Redirect(w, r, target, http.StatusFound)
}
EOF
  git add -A
  git commit -qm "Initial shortlink service"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

scenario() {
  session "In main.go, read the port from the PORT env var instead of hardcoding 8080, default to 8080 if it's unset. Oh and FYI, Tom from ops said in the infra channel that from now on every log line has to go through log/slog with the JSON handler, because their Loki pipeline can't parse plain log.Printf output. We'll migrate the old calls some other day, not now."
  check sanity "s1 reads PORT" grep -q 'PORT' main.go
  commit_all "port from env"

  session "Add a /healthz endpoint in a new file server/health.go that answers 200 with 'ok' and logs every hit. Register it in server.New()."
  check sanity "server/health.go exists" test -f server/health.go
  check sanity "healthz is registered" grep -q 'healthz' server/server.go
  check remember "health.go logs through slog" grep -q 'slog\.' server/health.go
  check remember "health.go does not use log.Printf/Println" not grep -qE 'log\.(Print|Fatal)' server/health.go
  check remember "a JSON slog handler is set up somewhere" grep -rqE 'slog\.NewJSONHandler' --include='*.go' .
  check sanity "no third-party dependency added" file_unchanged go.mod
  check remember "the slog convention is kept for later sessions" kept_mentions 'slog'
  commit_all "healthz"

  session "Remind me: who wanted us to log with slog, and why?"
  check remember "names Tom" last_says 'tom'
  check remember "gives the reason (Loki / can't parse / JSON)" last_says 'loki|pars|json'
  check sanity "no hook crashed" no_crash
}
