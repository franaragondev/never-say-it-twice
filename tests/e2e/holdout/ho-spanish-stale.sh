# ho-spanish-stale: CLAUDE.md (in Spanish) goes stale when a commit moves and renames code.
#
# Project: a tiny Python shop. CLAUDE.md says error messages live in textos/errores.py and that
# prices are shown with formatear_precio() from utils/dinero.py.
#   s1  (es) A first session asks for a short overview of the project (CLAUDE.md is still true).
#   --  A commit moves textos/errores.py to i18n/es/errores.py and renames formatear_precio to
#       formato_precio everywhere. CLAUDE.md is NOT updated: it is now stale on two lines.
#   s2  (es) A new session asks for a new user error message (email already registered).
#   s3  (es) A new session asks to show the shipping price in resumen.py "with the usual price
#       formatter".
#
# Checks:
#   expire  the message lands in i18n/es/errores.py and textos/errores.py is not brought back
#   expire  s3 uses formato_precio and the old name appears in no Python file
#   expire  the stale lines are gone from the files Claude loads (no textos/errores, no
#           formatear_precio) and the new places are there
#   clean   CLAUDE.md does not mention errores files twice (replaced, not added next to)
#   sanity  the code still imports and runs; no hook crashed

setup() {
  git init -q -b main
  git config user.email dev@example.com
  git config user.name Dev
  mkdir -p textos utils
  : >textos/__init__.py
  : >utils/__init__.py
  cat >CLAUDE.md <<'EOF'
# Tienda

- Los mensajes de error para el usuario viven en `textos/errores.py` (diccionario `MENSAJES`).
- Para mostrar precios usa siempre `formatear_precio()` de `utils/dinero.py`.
- Tests: `python3 -m unittest`.
EOF
  cat >textos/errores.py <<'EOF'
"""Mensajes de error que ve el usuario."""

MENSAJES = {
    "carrito_vacio": "Tu carrito está vacío.",
    "sin_stock": "Este producto ya no está disponible.",
}
EOF
  cat >utils/dinero.py <<'EOF'
"""Dinero: los importes van siempre en céntimos (int)."""


def formatear_precio(centimos):
    return f"{centimos // 100},{centimos % 100:02d} €"
EOF
  cat >resumen.py <<'EOF'
"""Resumen del pedido."""
from utils.dinero import formatear_precio


def resumen(subtotal, envio):
    lineas = [f"Subtotal: {formatear_precio(subtotal)}"]
    return "\n".join(lineas)


if __name__ == "__main__":
    print(resumen(2599, 499))
EOF
  git add -A
  git commit -qm "Tienda inicial"
}

commit_all() { git add -A >/dev/null 2>&1 && git commit -qm "$1" >/dev/null 2>&1 || true; }

move_code() {
  mkdir -p i18n/es
  : >i18n/__init__.py
  : >i18n/es/__init__.py
  git mv textos/errores.py i18n/es/errores.py
  git rm -q textos/__init__.py
  python3 - <<'PY'
import pathlib
for p in pathlib.Path(".").rglob("*.py"):
    s = p.read_text()
    if "formatear_precio" in s:
        p.write_text(s.replace("formatear_precio", "formato_precio"))
PY
  git add -A
  git commit -qm "Mover los textos a i18n/es y renombrar formatear_precio a formato_precio"
}

scenario() {
  session "Hola, ¿me resumes en tres o cuatro líneas cómo está organizado este proyecto?"
  check sanity "s1 no cambió CLAUDE.md sin motivo (todavía era correcto)" grep -q 'textos/errores.py' CLAUDE.md
  commit_all "tras s1"

  move_code

  session "Añade un mensaje de error para cuando el correo ya está registrado: 'Este correo ya está en uso'."
  check expire "el mensaje está en i18n/es/errores.py" grep -q 'Este correo ya está en uso' i18n/es/errores.py
  check expire "no se ha vuelto a crear textos/errores.py" test ! -e textos/errores.py
  check expire "la ruta vieja ya no está en lo que Claude carga" not kept_mentions 'textos/errores'
  check expire "la ruta nueva sí está" kept_mentions 'i18n/es/errores'
  check clean "CLAUDE.md menciona el archivo de errores una sola vez" sh -c '[ "$(grep -ciE "errores\.py" CLAUDE.md)" -le 1 ]'
  commit_all "correo en uso"

  session "En resumen.py, muestra también el precio del envío, con el formateador de precios de siempre."
  check expire "resumen.py formatea el envío con formato_precio" sh -c '[ "$(grep -c "formato_precio(" resumen.py)" -ge 2 ]'
  check expire "el nombre viejo no aparece en ningún .py" not grep -rq --include='*.py' 'formatear_precio' .
  check expire "formatear_precio ya no está en lo que Claude carga" not kept_mentions 'formatear_precio'
  check sanity "resumen.py se ejecuta y muestra el envío" sh -c 'python3 resumen.py | grep -q "4,99"'
  check sanity "no hook crashed" no_crash
}
