# Estado de internacionalización · 2026-12-28

TASK-CODEX-cde31445-749c-4fae-a082-d87d4d418190 · TESTING · REVIEW_PENDING

Rama local `feature/i18n`, base limpia `06f9975`. Consulte
`git diff 06f9975..feature/i18n`. Sin publicación. CODEX principal /root
integró ajustes, arranque, catálogo, pruebas y Debian. CODEX /root/chip
tradujo programación, lógica, detalles, hexadecimal, MAME y widgets.
CODEX /root/info tradujo ventana, programador, información y errores.
No hay revisión independiente de CLAUDE.

## Puntos de control

1. Requisitos y decisión de reinicio en [[03-Technical/i18n]]. Se mantiene el protocolo de MiniPro.
2. GNU gettext validó los 245 mensajes extraídos con msgcmp y msgfmt --check.
   Se comprobó la sincronización del catálogo fuente y compilado.
3. En Linux con Python 3.13.5 y configuración XDG temporal,
   `python3 -m unittest tests.test_i18n -v` pasó 7/7 con pantalla GTK.
   Se verificaron precedencia regional, selección, persistencia, inglés de
   respaldo, catálogo ausente o corrupto y análisis de progreso de MiniPro.
4. Coverage.py 7.18.1, sin exclusiones añadidas, en entorno sin pantalla.
   `python3 -m coverage run --branch --source=visualminipro -m unittest discover -s tests`
   y `python3 -m coverage json`. De 74 pruebas pasaron 66. Se omitieron
   la prueba de GTK (ejecutada aparte) y 7 por falta de data/mame_roms.db.
   i18n.py alcanzó 30/30 líneas y 12/12 ramas. Global de 996/2926 líneas
   (34,04 %) y 125/482 ramas (25,93 %), por debajo del mínimo 90/90.
5. `DEB_REVISION=1+i18n1 bash build-deb.sh` en copia temporal,
   extracción con `dpkg-deb -x` y traducción de Settings a Ajustes
   desde el paquete con LANGUAGE=es_ES. Paquete sin base MAME opcional.
   Sin instalación global ni lintian disponible. Autorrevisión y git diff --check.

## Pendientes

Solicitar alcance para ampliar pruebas de interfaz y rutas de hardware
simulado hasta alcanzar el umbral global. Repetir las siete pruebas MAME
con la base disponible. Sin pruebas en hardware físico. Solicitar revisión
de CLAUDE sobre el commit local antes del cierre. No publicar sin autorización.

## Firmware Comparator · 2026-12-28

CODEX /root · [[01-Requirements/Firmware-Comparator-v0.1|Especificación v0.1]] · base `96706e3` de `feature/i18n`. Análisis documental sin programación. Propuesta pendiente de aprobación D1–D10 y revisión CLAUDE. La especificación registra riesgos, trazabilidad y próximos pasos.
