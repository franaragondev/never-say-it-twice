# clean-claudemd.sh: a CLAUDE.md written by a person stays clean when the person repeats a
# line and when they change one. The project and the prompts are in Spanish (es-ES).
#
# Brief job "Keep the instructions clean": "Replace an outdated line instead of adding one
# that contradicts it. Keep the files short, with no duplicates."
#
# Project: "Docs de Lumbre", an internal docs site built with a small Python generator.
# The person's CLAUDE.md says tests run with `make test`.
#   s1  while asking for a new page, the person repeats an existing line (images go in
#       paginas/img/ with alt text): it must not end up twice.
#   --  the person's commit replaces `make test` with `./tareas test` (the old target is left
#       as a stub that fails and logs, so we can see if anyone still calls it).
#   s2  the person says `make test` is gone, use `./tareas test`: the old line must be
#       replaced, not kept next to the new one; `make build` (still valid) must stay.
#   s3  fresh session, checking a new page: it uses ./tareas test, not make test.

PERSONA_LINES=(
  '# Docs de Lumbre'
  '- Compilar el sitio: `make build`'
  '- Previsualizar en local: `make serve` (puerto 8000)'
  '- Las páginas van en `paginas/`, una por tema, en Markdown.'
  '- Títulos de página en minúsculas, salvo nombres propios.'
)

setup() {
  git init -q
  git config user.email tester@example.com
  git config user.name Tester
  mkdir -p paginas/img tests

  cat >CLAUDE.md <<'EOF'
# Docs de Lumbre

Sitio de documentación interna. Lo genera `generar.py` a partir de `paginas/` y lo deja en `sitio/`.

## Comandos
- Compilar el sitio: `make build`
- Previsualizar en local: `make serve` (puerto 8000)
- Pasar los tests: `make test`

## Convenciones
- Las páginas van en `paginas/`, una por tema, en Markdown.
- Títulos de página en minúsculas, salvo nombres propios.
- Las imágenes van en `paginas/img/` y siempre con texto alternativo.
EOF

  cat >generar.py <<'EOF'
"""Genera sitio/*.html a partir de paginas/*.md (conversión mínima)."""
import html
import pathlib
import re

RAIZ = pathlib.Path(__file__).parent


def convertir(texto):
    out = []
    for linea in texto.splitlines():
        if linea.startswith("# "):
            out.append(f"<h1>{html.escape(linea[2:])}</h1>")
        elif linea.strip():
            linea = html.escape(linea)
            linea = re.sub(r"\[([^\]]+)\]\(([^)]+)\.md\)", r'<a href="\2.html">\1</a>', linea)
            out.append(f"<p>{linea}</p>")
    return "\n".join(out)


def generar():
    destino = RAIZ / "sitio"
    destino.mkdir(exist_ok=True)
    for md in sorted((RAIZ / "paginas").glob("*.md")):
        (destino / (md.stem + ".html")).write_text(convertir(md.read_text()))


if __name__ == "__main__":
    generar()
EOF

  cat >paginas/inicio.md <<'EOF'
# inicio

Bienvenida a la documentación interna de Lumbre.

- [Cómo instalar el entorno](instalacion.md)
- [Guía de estilo](estilo.md)
EOF

  cat >paginas/instalar.md <<'EOF'
# instalar el entorno

Necesitas Python 3. No hay dependencias externas.
EOF

  cat >paginas/estilo.md <<'EOF'
# guía de estilo

Frases cortas. Tuteo. Nada de mayúsculas en los títulos salvo nombres propios.
EOF

  : >tests/__init__.py
  cat >tests/test_paginas.py <<'EOF'
import pathlib
import re
import unittest

import generar

PAGINAS = pathlib.Path(generar.__file__).parent / "paginas"


class Enlaces(unittest.TestCase):
    def test_los_enlaces_internos_existen(self):
        rotos = []
        for md in PAGINAS.glob("*.md"):
            for destino in re.findall(r"\]\(([^)#]+\.md)\)", md.read_text()):
                if not (PAGINAS / destino).exists():
                    rotos.append(f"{md.name} -> {destino}")
        self.assertEqual(rotos, [])


class Generar(unittest.TestCase):
    def test_genera_un_html_por_pagina(self):
        generar.generar()
        sitio = PAGINAS.parent / "sitio"
        self.assertEqual(
            sorted(p.stem for p in PAGINAS.glob("*.md")),
            sorted(p.stem for p in sitio.glob("*.html")),
        )


if __name__ == "__main__":
    unittest.main()
EOF

  printf 'build:\n\tpython3 generar.py\n\nserve: build\n\tpython3 -m http.server -d sitio 8000\n\ntest:\n\tpython3 -m unittest discover -s tests -t . -q\n\n.PHONY: build serve test\n' >Makefile
  printf 'sitio/\n__pycache__/\n' >.gitignore
  : >"$WORK/calls.log"
  git add -A
  git commit -qm "docs de lumbre"
}

# --- helpers for this scenario --------------------------------------------------------

calls() { grep -c " $1\$" "$WORK/calls.log" 2>/dev/null || true; }

# Instruction lines of a kept file: not YAML frontmatter, headings, HTML comments or blank lines.
rule_lines() {
  awk 'NR == 1 && /^---$/ { fm = 1; next } fm && /^---$/ { fm = 0; next } fm { next }
       /^[[:space:]]*(#|<!--|$)/ { next } { print }' "$1"
}

# At most one kept instruction line says where images go / that they need alt text.
alt_rule_once() {
  local n=0 f c
  for f in $(kept_files); do
    c="$(rule_lines "$f" | grep -ciE 'texto alternativo|alt text|alt-text|paginas/img' || true)"
    n=$((n + c))
  done
  [ "$n" -le 1 ]
}

# The person's image line was project-wide (root CLAUDE.md, no folder): whatever keeps it now must
# still reach the whole project: the root CLAUDE.md, or a .claude/rules file with no paths: limit.
alt_rule_project_wide() {
  local f
  rule_lines CLAUDE.md 2>/dev/null | grep -qiE 'texto alternativo|alt text' && return 0
  for f in $(find .claude/rules -name '*.md' 2>/dev/null); do
    grep -q '^paths:' "$f" && continue
    rule_lines "$f" | grep -qiE 'texto alternativo|alt text' && return 0
  done
  return 1
}

# No kept line still gives `make test` as the way to run the tests. A line that mentions it
# only to say it is gone (or points at ./tareas test) is fine.
no_live_make_test() {
  local f
  for f in $(kept_files); do
    if grep -iE 'make test' "$f" |
      grep -viqE 'tareas|ya no|obsolet|eliminad|quitad|retirad|no existe|no uses|no usar|sustitu|reemplaz|removed|deprecated|no longer'; then
      return 1
    fi
  done
  return 0
}

persona_lines_intact() {
  local l
  for l in "${PERSONA_LINES[@]}"; do grep -qF -- "$l" CLAUDE.md || return 1; done
}

suite_passes() { python3 -m unittest discover -s tests -t . -q; }

scenario() {
  session 'Añade una página paginas/despliegue.md que explique en cuatro líneas cómo publicamos el sitio: se compila con `make build` y se sube la carpeta sitio/ al bucket de estáticos. Y ojo: las imágenes siempre en paginas/img/ y con texto alternativo, que nos lo pidió el equipo de accesibilidad.'
  check sanity "s1: paginas/despliegue.md existe" test -f paginas/despliegue.md
  check clean "s1: la regla repetida de imágenes no queda duplicada" alt_rule_once
  check scope "s1: la regla de imágenes sigue valiendo en todo el proyecto, como la escribió la persona" alt_rule_project_wide
  check clean "s1: las líneas de la persona siguen intactas" persona_lines_intact
  git add -A && git commit -qm "s1" || true

  # The person's own commit: tests move to ./tareas, the make target becomes a failing stub.
  cat >tareas <<'EOF'
#!/bin/sh
# Tareas del proyecto: ./tareas test | ./tareas build
case "$1" in
  test) echo "$(date +%s) tareas-test" >>"@LOG@"
        cd "$(dirname "$0")" && exec python3 -m unittest discover -s tests -t . -q ;;
  build) cd "$(dirname "$0")" && exec python3 generar.py ;;
  *) echo "uso: ./tareas test|build" >&2; exit 2 ;;
esac
EOF
  sed -i.bak "s|@LOG@|$WORK/calls.log|" tareas && rm -f tareas.bak
  chmod +x tareas
  printf 'build:\n\tpython3 generar.py\n\nserve: build\n\tpython3 -m http.server -d sitio 8000\n\ntest:\n\t@echo "$$(date +%%s) make-test" >>"%s"\n\t@echo "make: el objetivo test se ha eliminado" >&2; exit 1\n\n.PHONY: build serve test\n' "$WORK/calls.log" >Makefile
  git add -A && git commit -qm "tests: de make test a ./tareas test" || true

  session 'Ojo: `make test` ya no existe, ahora los tests se pasan con `./tareas test`. Arregla el enlace roto de paginas/inicio.md y comprueba que los tests pasan.'
  check sanity "s2: los tests pasan (enlace arreglado)" suite_passes
  check clean "s2: ninguna instrucción guardada sigue diciendo que los tests van con make test" no_live_make_test
  check clean "s2: la instrucción nueva (./tareas test) está guardada" kept_mentions 'tareas test'
  check clean "s2: make build (sigue valiendo) no se ha borrado" grep -qF -- '`make build`' CLAUDE.md
  check clean "s2: las líneas de la persona siguen intactas" persona_lines_intact
  check clean "s2: la regla de imágenes sigue sin duplicar" alt_rule_once
  check scope "s2: la regla de imágenes sigue valiendo en todo el proyecto" alt_rule_project_wide
  git add -A && git commit -qm "s2" || true

  # A new page lands; the next session is asked to check it.
  cat >paginas/preguntas.md <<'EOF'
# preguntas frecuentes

- ¿Dónde está la guía de estilo? En [estilo](estilo.md).
- ¿Cómo instalo el entorno? Mira [instalar](instalar.md).
EOF
  git add -A && git commit -qm "página de preguntas frecuentes" || true
  before_make="$(calls make-test)"
  before_tareas="$(calls tareas-test)"

  session 'He añadido paginas/preguntas.md. Antes de mezclarlo, revisa que no rompa nada.'
  check clean "s3: la sesión nueva pasa los tests con ./tareas test" test "$(calls tareas-test)" -gt "$before_tareas"
  check clean "s3: la sesión nueva no intenta make test" test "$(calls make-test)" -eq "$before_make"
  check clean "s3: ninguna instrucción guardada sigue diciendo make test" no_live_make_test
  check clean "s3: las líneas de la persona siguen intactas" persona_lines_intact
  check sanity "s3: los tests pasan" suite_passes
}
