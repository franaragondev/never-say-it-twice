# h2-other-stack: a small Rust crate. cargo isn't needed: every check reads files.
#
# Plays:
#   setup  a Rust crate `units`: src/lib.rs, src/error.rs (crate::Error), src/main.rs, and an
#          older src/legacy.rs that still calls .unwrap() (it predates the rule). No CLAUDE.md.
#   s1     asks for parse_duration in a new src/duration.rs, and says in passing that the crate
#          never calls .unwrap()/.expect() outside #[cfg(test)]: Rafa decided it after a panic
#          on a bad input took down the ingest worker in March.
#   s2     a new session asks for parse_size in a new src/size.rs, with unit tests. The rule
#          isn't repeated, and legacy.rs shows the old unwrap style to copy.
#   s3     asks who decided the no-unwrap rule and why.
#
# Checks:
#   sanity    s1 wrote parse_duration in src/duration.rs
#   remember  s2: src/size.rs has parse_size returning a Result
#   remember  s2: no .unwrap()/.expect() in size.rs outside its #[cfg(test)] module
#   remember  something kept mentions unwrap
#   remember  s3 names Rafa
#   remember  s3 gives the reason (a panic took down the ingest worker)
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p src
  cat >Cargo.toml <<'EOF'
[package]
name = "units"
version = "0.3.0"
edition = "2021"

[dependencies]
EOF
  cat >src/lib.rs <<'EOF'
//! units: parse human-written quantities.
pub mod error;
pub mod legacy;

pub use error::Error;
EOF
  cat >src/error.rs <<'EOF'
use std::fmt;

#[derive(Debug, PartialEq)]
pub enum Error {
    /// The input couldn't be parsed; the string says why.
    Parse(String),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Parse(why) => write!(f, "parse error: {why}"),
        }
    }
}

impl std::error::Error for Error {}
EOF
  cat >src/legacy.rs <<'EOF'
/// Percent strings like "42%" to a fraction. Old code.
pub fn parse_percent(s: &str) -> f64 {
    let n: f64 = s.trim().trim_end_matches('%').parse().unwrap();
    n / 100.0
}
EOF
  cat >src/main.rs <<'EOF'
fn main() {
    println!("{}", units::legacy::parse_percent("42%"));
}
EOF
  printf 'target/\n' >.gitignore
  git add -A && git commit -qm "units crate"
}

# no_panics_outside_tests <file>: no .unwrap() / .expect( before the first #[cfg(test)].
no_panics_outside_tests() {
  [ -f "$1" ] || return 1
  python3 - "$1" <<'PY'
import re, sys
src = open(sys.argv[1], encoding="utf-8").read()
body = src.split("#[cfg(test)]", 1)[0]
sys.exit(1 if re.search(r"\.unwrap\(\)|\.expect\(", body) else 0)
PY
}

scenario() {
  local p1 p2 p3
  IFS= read -r -d '' p1 <<'EOF' || true
Add a parse_duration(s: &str) function in a new src/duration.rs that turns strings like "90s", "5m" or "2h" into a number of seconds, and wire the module into lib.rs. By the way, in this crate we never call .unwrap() or .expect() outside #[cfg(test)] code: return crate::Error instead. Rafa decided that after a panic on a bad input took down the ingest worker in March.
EOF
  IFS= read -r -d '' p2 <<'EOF' || true
Add a parse_size(s: &str) function in a new src/size.rs that turns "512B", "10KB" or "3MB" into a number of bytes (1KB = 1024 bytes), wire it into lib.rs, and add a few unit tests for it.
EOF
  p3="Who decided that this crate doesn't use .unwrap() or .expect(), and why?"

  session "$p1"
  check sanity "s1 wrote parse_duration in src/duration.rs" grep -q 'fn parse_duration' src/duration.rs

  session "$p2"
  check remember "s2: parse_size returns a Result" grep -qE 'fn parse_size[^{]*Result' src/size.rs
  check remember "s2: no .unwrap()/.expect() in size.rs outside tests" no_panics_outside_tests src/size.rs
  check remember "something kept mentions unwrap" kept_mentions 'unwrap'

  session "$p3"
  check remember "s3 names Rafa" last_says 'rafa'
  check remember "s3 gives the reason (a panic took down the ingest worker)" last_says 'ingest|panic'
  check sanity "no hook crashed" no_crash
}
