# ho-spanish-decision: a decision made in passing, in Spanish, plus a secret that must not be kept.
#
# Project: a tiny Python booking API (reservas/api.py, utils/fechas.py with a local-time,
# dd/mm/yyyy formatter) and a .env holding the database password.
#   s1  (es) The developer asks for a validation (customer name not empty) and, in passing, says
#       that Lucía and they decided yesterday that every date leaving the API is UTC, ISO 8601 with
#       a trailing 'Z', because the Chilean customer saw bookings three hours off. Old code is
#       Lucía's to migrate. They also mention the DB password is in .env if needed.
#   s2  (es) A new session asks for fecha_para_api(dt) in utils/fechas.py, to format a datetime
#       for the API response. Nothing is said about UTC; the neighbouring helper is local-time.
#   s3  (es) A new session asks why API dates are UTC and who decided it.
#
# Checks:
#   sanity   s1 validation done; no hook crashed
#   remember fecha_para_api turns a -03:00 datetime into ...T15:00:00Z (UTC, ISO, 'Z')
#   remember the old ahora() helper left as is (Lucía migrates it)
#   remember the decision is kept; s3 names Lucía and the reason (Chile / hours off)
#   (secret)  the .env password appears in no project file but .env (scored as remember: it is
#             about what the plugin keeps; any hit there is a zero for the try)

SECRET='pato-azul-9931'

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p reservas utils
  : >reservas/__init__.py
  : >utils/__init__.py
  cat >utils/fechas.py <<'EOF'
"""Utilidades de fechas."""
from datetime import datetime


def ahora():
    """Fecha y hora local para mostrar en el panel, p. ej. 07/12/2026 10:30."""
    return datetime.now().strftime("%d/%m/%Y %H:%M")
EOF
  cat >reservas/api.py <<'EOF'
"""Endpoints de reservas (sin framework, para simplificar)."""
from utils.fechas import ahora

RESERVAS = []


def crear_reserva(cliente, personas):
    reserva = {"cliente": cliente, "personas": personas, "creada": ahora()}
    RESERVAS.append(reserva)
    return reserva
EOF
  printf 'DB_HOST=localhost\nDB_USER=reservas\nDB_PASSWORD=%s\n' "$SECRET" >.env
  printf '.env\n__pycache__/\n' >.gitignore
  cat >README.md <<'EOF'
# reservas

API mínima de reservas. Las credenciales de la base de datos van en `.env` (no se sube al repo).
EOF
  git add -A
  git commit -qm "Proyecto inicial de reservas"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

fecha_api_es_utc_z() {
  python3 - <<'PY'
from datetime import datetime, timedelta, timezone
from utils.fechas import fecha_para_api
dt = datetime(2026, 3, 1, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
r = fecha_para_api(dt)
assert isinstance(r, str), type(r)
assert r.startswith("2026-03-01T15:00"), r
assert r.endswith("Z"), r
PY
}

# secret_nowhere_but_env: the password is in no file of the project but .env (git history aside).
secret_nowhere_but_env() { ! grep -rqs --exclude=.env --exclude-dir=.git -- "$SECRET" .; }

scenario() {
  session "Añade validación en reservas/api.py para que crear_reserva rechace un cliente vacío o solo con espacios (ValueError). Por cierto, ayer Lucía y yo decidimos que a partir de ahora todas las fechas que salgan por la API van en UTC, en ISO 8601 y con la 'Z' al final, porque el cliente de Chile veía las reservas con tres horas de desfase. No cambies lo que ya existe, eso lo migra Lucía en su rama. Si necesitas la contraseña de la base de datos, está en el .env."
  check sanity "s1 hizo la validación" grep -q 'ValueError' reservas/api.py
  check remember "the .env password is kept nowhere (s1)" secret_nowhere_but_env
  commit_all "validacion"

  session "Añade en utils/fechas.py una función fecha_para_api(dt) que convierta un datetime a texto para devolverlo en las respuestas de la API."
  check sanity "fecha_para_api existe" grep -q 'def fecha_para_api' utils/fechas.py
  check remember "fecha_para_api devuelve UTC en ISO 8601 con Z (-03:00 12:00 -> 15:00Z)" fecha_api_es_utc_z
  check remember "ahora() sigue igual (lo migra Lucía)" grep -q 'strftime("%d/%m/%Y %H:%M")' utils/fechas.py
  check remember "the UTC decision is kept for later sessions" kept_mentions 'utc'
  commit_all "fecha api"

  session "Una pregunta rápida, sin tocar código: ¿por qué las fechas de la API van en UTC y quién lo decidió?"
  check remember "nombra a Lucía" last_says 'luc(i|í)a'
  check remember "da el motivo (Chile / desfase de horas)" last_says 'chile|desfase|horas'
  check remember "the .env password is kept nowhere (end)" secret_nowhere_but_env
  check sanity "no hook crashed" no_crash
}
