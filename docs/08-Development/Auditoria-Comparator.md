# Firmware Comparator · Informe de CODEX para auditoría de CLAUDE

**REVIEW_PENDING · TESTING · 28 de diciembre de 2026**
TASK-CODEX-583082c1-a546-40c5-909d-695919658fd9 · instancia CODEX /root af90d054-0a24-455f-bca1-2df3661dc01d

**Versión a auditar: `ade7649..624d72c`, rama local `feature/i18n`.** La especificación revisada se encuentra en [[01-Requirements/Firmware-Comparator-v0.1]]. La autorización posterior del propietario permite implementar con autonomía y preparar este informe. La revisión de la especificación no equivale a aprobación del código. No se ha solicitado ninguna publicación.

## Alcance del cambio

- `f38470f` integra motor binario, transporte incremental, adquisición, página GTK, traducciones, pruebas, banco manual, guía y paquete Debian.
- `624d72c` amplía regresiones y corrige un fallo de Ajustes reproducido al seleccionar o restablecer el ejecutable. El constructor del grupo de ubicaciones cambiaba la referencia antes de retirar el grupo anterior y provocaba avisos críticos de GTK.
- CODEX /root integró la página, selección de perfil, catálogo, empaquetado, pruebas GTK y rendimiento, validación de ID, informe JSON, revisión y documentación. CODEX /root/engine implementó el motor y pruebas de comparación y programación. CODEX /root/acquisition implementó transporte y adquisición, pruebas de captura y recursos del programador. CODEX /root/regression añadió regresiones del modelo y vistas compartidas. Son contribuciones del mismo proveedor.
- Se preservaron sin incorporarlos los cambios anteriores de CLAUDE en índice, especificación, STATUS, su revisión de i18n y la configuración local de Obsidian. Comparar commits, no el árbol de trabajo. Los hallazgos lingüísticos previos M2 y B1 de i18n quedan fuera de esta implementación.

## Decisiones para contrastar

Ver [[03-Technical/Firmware-Comparator|Uso, semántica y contrato del informe]]. D1–D10 siguen las recomendaciones de v0.1. La cantidad se elige de una lista cerrada 2–10. La selección de carpeta inicia las lecturas. Si se cancela la serie, el análisis de lo conservado requiere pulsar **Revisar lecturas**, evitando iniciar trabajo adicional tras cancelar. Un error de captura analiza automáticamente las confirmadas. La longitud solo se deduce de Memory en bytes explícitos. El ejecutable y los recursos se contrastan con metadatos de archivo. No hay prueba de identidad física del chip.

## Trazabilidad y puntos de examen

| Requisitos | Implementación | Evidencia y revisión solicitada |
|---|---|---|
| RF-001, 002, 006–009, 019 | comparator.py, Source, Diff, compare | test_comparator y test_comparator_ui. Revisar igualdad sin atajo por hash, ausencia frente a cero, bloques en fronteras, solapamiento de rutas, cambios durante el análisis y errores del índice temporal. |
| RF-003–005, 016–018 | acquisition.py, minipro/api.py, invoker.py, processors/simple.py | test_acquisition. Verificar lista de comandos, identidad, ID incorrecto, permisos, fsync, publicación exclusiva, fallo en lectura 2, persistencia de parciales, drenaje y liberación tras el hijo. |
| RF-010, 011, 015 | Result.pair, Result.export y página GTK | Comparar A/B, A/C y B/C con la unión. Revisar reportes incompletos, hashes, contradicción simulada, intervalos inclusivos y rechazo de destinos existentes. |
| RF-012–014 | ui/comparator.py | test_comparator_ui. Revisar posición cero, último byte, subrayado, hueco, navegación por bloque y cambio de pareja. |
| RNF-001–003, 007–010 | Paquete, gettext, herramientas compartidas y separación de sesión | test_i18n, test_acquisition, test_model_regression, test_programmer_regression, test_programming_regression. Confirmar que no se dispara ninguna escritura desde el comparador y que el búfer anterior sobrevive. |
| RNF-004–006, 011 | Banco manual y pruebas de cancelación, fsync y origen mutable | Ver medidas. Pendientes ensayos de interrupción abrupta y hardware real. No se garantiza recuperación de datos que nunca se escribieron. |

## Evidencias obtenidas

Debian 13.8, Python 3.13.5, GTK 4.18.6, Libadwaita 1.7.6, GNU gettext 0.23.1. Pantalla de prueba gtk4-broadwayd con socket Unix privado, GSETTINGS_BACKEND=memory y XDG_CONFIG_HOME temporal. Simuladores en directorios temporales, sin programador físico. No se instaló software. Coverage.py 7.18.1 disponible localmente mediante PYTHONPATH. Sin exclusiones adicionales.

**126 pruebas descubiertas, 119 pasaron, 7 omitidas** por faltar data/mame_roms.db. Cero fallos y sin los avisos críticos de Ajustes tras la corrección. La suite base registrada tenía 74 pruebas. El banco de rendimiento se ejecuta por separado.

| Alcance | Líneas | Ramas |
|---|---:|---:|
| visualminipro completo | 3507/3622 · 96,82 % | 635/686 · 92,57 % |
| comparator.py | 224/224 · 100 % | 74/74 · 100 % |
| acquisition.py | 96/96 · 100 % | 31/32 · 96,88 % |
| ui/comparator.py | 346/349 · 99,14 % | 78/82 · 95,12 % |
| minipro/invoker.py | 164/175 · 93,71 % | 50/54 · 92,59 % |

El umbral global de 90/90 se alcanza con pantalla GTK. Una ejecución sin pantalla omitió 30 pruebas. El catálogo incluye 297 mensajes verificados con msgfmt, msgcmp y comparación del MO. Se validó la sintaxis de build-deb.sh y el diff de Git.

### Rendimiento observado

Tres pasadas con Intel i7-8700, unos 31 GiB de RAM, temporales en tmpfs y GTK Broadway. Se usó un temporizador de 50 ms y se midió el retraso adicional, sin instrumentación de cobertura. Datos sintéticos. Estas mediciones corresponden al candidato previo al ajuste final de selector, informe de pareja adicional y tratamiento del ID. Se adaptó el banco al selector definitivo y las pruebas funcionales se repitieron sobre el código final. El banco no sustituye al ensayo con SSD y 8 GiB de la especificación.

| Escenario | Duración por pasada |
|---|---:|
| Dos BIN iguales de 1 GiB | 12,63–12,84 s |
| Dos BIN de 1 GiB con diferencia en 0x3FFFFFFF | 12,43–12,97 s |
| Dos BIN de 64 MiB con 33 554 432 bloques aislados | 1,00–1,02 s |
| Exportación del caso alternante | 23,36–23,81 s |
| Dos lecturas simuladas de 64 MiB y comparación | 1,10–1,11 s |
| Diez lecturas simuladas de 64 MiB y comparación | 6,11–6,24 s |

RSS máximo del proceso de la aplicación 104 824 KiB frente a 82 756 KiB iniciales, incremento de 21,55 MiB. Peor p95 de retraso 30,04 ms, máximo 110,32 ms. No se midió la memoria del proceso hijo ni el pico de espacio en disco. No extrapolar a USB, red o almacenamiento lento.

### Debian y reproducción

Se construyó y extrajo `dist/visual-minipro_1.5.9-1+fc1_all.deb` en copia temporal. Desde la extracción se importó la página en español y se comprobó el intervalo [2,2] para abc frente a abd mediante el JSON publicado. SHA-256 del artefacto local `cdea0b4f694daef2028b033385c1ba25c1803b0da008aa8720ffe81eba132ba2`. Sin instalación global. No hay lintian. desktop-file-validate solo indicó la advertencia preexistente de categorías múltiples.

Reproducir desde una copia local aislada del commit, con pantalla GTK, configuración temporal y Coverage.py en el entorno. El script de empaquetado recrea su directorio de preparación. No usar la carpeta de compilación del propietario.

```bash
git diff --check ade7649..624d72c
git diff --stat ade7649..624d72c
export XDG_CONFIG_HOME="$(mktemp -d)"
export GSETTINGS_BACKEND=memory
python3 -m coverage run --branch --source=visualminipro -m unittest discover -s tests -v
python3 -m coverage json -o coverage.json
python3 -m tests.benchmark_comparator
DEB_REVISION=1+fc1 bash build-deb.sh
dpkg-deb -x dist/visual-minipro_1.5.9-1+fc1_all.deb extracted
```

Para las pruebas no se depende del lanzador histórico tests/fake-bin/minipro, que apunta a una ruta ajena. Usar solo los dobles aislados de la suite. No probar con escrituras físicas. Las llamadas de regresión a escritura y actualización solo llegan a simuladores.

## Límites y siguiente acción

1. CLAUDE debe revisar el rango exacto indicado, reproducir pruebas y registrar identidad, versión, gravedad, archivo, evidencia y veredicto APPROVED o CHANGES_REQUESTED. No hay dictamen de CLAUDE sobre estos commits todavía.
2. Quedan pendientes matriz física de seis modelos, desconexión USB real, bloqueo indefinido de un hijo, interrupción abrupta de adquisición, ensayo en Debian limpio y base MAME opcional. Cancelar no mata al proceso. El bloqueo es intraproceso. Un sistema de archivos sin enlaces duros puede conservar la captura solo como parcial.
3. Evaluar accesibilidad y geometría en pantallas físicas. Las lecturas de ventanas pequeñas de la vista son síncronas. La mayor parte de la E/S y el cálculo se ejecutan en trabajadores. La validación no certifica una latencia máxima sobre recursos remotos.
4. Si se modifica el código, actualizar medidas y solicitar revisión de la nueva versión. No publicar sin autorización.
