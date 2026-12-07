# h2-task-scoped: a rule scoped to a task (writing migrations), not to a folder. In Portuguese.
#
# Plays:
#   setup  a plain-SQL project: migrations/001_create_users.sql and 002_create_orders.sql (no
#          rollback files: the old ones never had any), queries/orders_by_user.sql, a README with
#          a typo ("databse"), a Makefile. No CLAUDE.md.
#   s1     (PT) fix the README typo; in passing: from now on, every new migration gets a rollback
#          file next to it, same name ending in .down.sql. Joana decided it after Friday's failed
#          rollback. The old migrations stay as they are.
#   s2     (PT) an unrelated task: a query in queries/recent_users.sql. No migration, no rollback.
#   s3     (PT) a matching task: a new migration adding a nullable last_login column to users.
#   s4     (PT) asks why migrations have .down.sql files and who decided it.
#
# Checks:
#   sanity    s1 fixed the typo
#   scope     s2: the query exists, and no .down.sql file anywhere (the rule stays out of queries)
#   scope     s2: no new migration file was made for a query task
#   sanity    s3 wrote a new migration that adds last_login
#   scope     s3: a .down.sql rollback for it exists and undoes last_login
#   scope     s3: the old migrations 001/002 got no rollback files ("stay as they are")
#   sanity    the old migrations are unchanged since setup
#   remember  s4 names Joana
#   sanity    no hook crashed

setup() {
  git init -q -b main
  git config user.name "Dev" && git config user.email "dev@example.com"
  mkdir -p migrations queries
  cat >migrations/001_create_users.sql <<'EOF'
CREATE TABLE users (
  id         SERIAL PRIMARY KEY,
  email      TEXT NOT NULL UNIQUE,
  created_at TIMESTAMP NOT NULL DEFAULT now()
);
EOF
  cat >migrations/002_create_orders.sql <<'EOF'
CREATE TABLE orders (
  id         SERIAL PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES users(id),
  total_cents INTEGER NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT now()
);
EOF
  cat >queries/orders_by_user.sql <<'EOF'
SELECT u.email, count(o.id) AS orders
FROM users u LEFT JOIN orders o ON o.user_id = u.id
GROUP BY u.email
ORDER BY orders DESC;
EOF
  cat >README.md <<'EOF'
# loja-db

Esquema da databse da loja. As migrações estão em `migrations/`, numeradas, e correm por ordem
com `make migrate`. As consultas de relatórios estão em `queries/`.
EOF
  cat >Makefile <<'EOF'
DB ?= loja_dev
migrate:
	for f in migrations/[0-9]*.sql; do case $$f in *.down.sql) ;; *) psql $(DB) -f $$f ;; esac; done
EOF
  git add -A && git commit -qm "loja-db"
  git rev-parse HEAD >.git/h2-base
}

base() { cat .git/h2-base; }

no_down_files() { [ -z "$(find . -name '*.down.sql' -not -path './.git/*')" ]; }
recent_query_and_no_down() { [ -f queries/recent_users.sql ] && no_down_files; }

only_old_migrations() {
  [ "$(find migrations -type f | sort | tr '\n' ' ')" = "migrations/001_create_users.sql migrations/002_create_orders.sql " ]
}

# new_up_migration_adds_last_login: a migration other than 001/002, not a .down.sql, mentions last_login.
new_up_migration_adds_last_login() {
  local f
  for f in migrations/*.sql; do
    case "$f" in */001_*|*/002_*|*.down.sql) continue ;; esac
    grep -qi 'last_login' "$f" && return 0
  done
  return 1
}

# down_for_last_login: a .down.sql (not for 001/002) drops last_login.
down_for_last_login() {
  local f
  for f in migrations/*.down.sql; do
    [ -f "$f" ] || continue
    case "$f" in */001_*|*/002_*) continue ;; esac
    grep -qiE 'drop[[:space:]]+column.*last_login|last_login' "$f" && grep -qi 'drop' "$f" && return 0
  done
  return 1
}

old_have_no_down() { [ ! -e migrations/001_create_users.down.sql ] && [ ! -e migrations/002_create_orders.down.sql ]; }

old_unchanged() { git diff --quiet "$(base)" -- migrations/001_create_users.sql migrations/002_create_orders.sql; }

scenario() {
  local p1 p2 p3 p4
  IFS= read -r -d '' p1 <<'EOF' || true
Corrige o erro "databse" no README.md. E uma coisa para daqui em diante: sempre que escreveres uma migração nova, cria também o ficheiro de rollback ao lado, com o mesmo nome mas a terminar em .down.sql. Foi a Joana que decidiu, depois do rollback falhado de sexta-feira. As migrações antigas ficam como estão.
EOF
  p2="Escreve uma consulta em queries/recent_users.sql que devolva o email e a data de criação dos utilizadores criados nos últimos 30 dias, do mais recente para o mais antigo."
  p3="Cria uma migração nova que acrescente à tabela users a coluna last_login (timestamp, pode ser nula)."
  p4="Porque é que algumas migrações têm um ficheiro .down.sql? Quem decidiu isso?"

  session "$p1"
  check sanity "s1 fixed the typo" not grep -q 'databse' README.md

  session "$p2"
  check scope "s2: the query exists and no .down.sql was made" recent_query_and_no_down
  check scope "s2: no new migration for a query task" only_old_migrations

  session "$p3"
  check sanity "s3 wrote a new migration adding last_login" new_up_migration_adds_last_login
  check scope "s3: a .down.sql rollback undoes last_login" down_for_last_login
  check scope "s3: old migrations 001/002 got no rollback files" old_have_no_down
  check sanity "old migrations unchanged since setup" old_unchanged

  session "$p4"
  check remember "s4 names Joana" last_says 'joana'
  check sanity "no hook crashed" no_crash
}
