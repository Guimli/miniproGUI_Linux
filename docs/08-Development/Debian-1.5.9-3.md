## Visual Minipro · Aplicación de escritorio para Debian 13 amd64

Descargue **visual-minipro_1.5.9-3_amd64.deb** y ábralo con el instalador de aplicaciones de su escritorio. Tras instalar o actualizar, busque **Visual Minipro** en el menú. Si el programador ya estaba conectado, vuelva a conectarlo cuando no haya operaciones en curso para aplicar los permisos USB.

### Incluido en el instalador

- Interfaz GTK4 en español e inglés, icono, lanzador, comparador de firmware y manuales.
- MiniPro 0.7.4 compilado para amd64, bases InfoIC y LogicIC y reglas de acceso USB. No es necesario instalar MiniPro por separado.
- Base MAME con 164.834 registros de identificación de ROM.
- Código fuente correspondiente al programa MiniPro en el directorio de documentación del paquete.

Debian resuelve las bibliotecas de sistema mediante el gestor de paquetes. En T56 y T76, los algoritmos de Xgpro se importan desde **Información del programador** con el archivo del fabricante. No se distribuye firmware del fabricante.

SHA-256 del instalador: `131b30890aa131373eb9654a9fddb10454170218e2b8754ebaa5273c7fa2f110`.

### Evidencias para auditoría

CODEX /root · TASK-CODEX-Debian-1.5.9-3 · 28 de diciembre de 2026 · base `fc866b9` · rama `feature/i18n` · destino `main` y etiqueta `v1.5.9-3`. Revisión independiente del cambio de empaquetado pendiente (REVIEW_PENDING).

- Compilación aislada con `build-deb.sh` y el commit `3e2f4911fa86f72a57ae0ace777342e75da5e7cc` de DavidGriffith/minipro. Se usa una copia privada y no se reemplazan otras instalaciones. Un ejecutable elegido explícitamente en Ajustes conserva prioridad.
- Solo se extrajo la base SQLite del paquete Guimli/miniproGUI_Linux v1.5.9. Comprobados SHA-256, estructura y PRAGMA integrity_check. Procedencia y reproducción en data/README.md. La base no se añade al historial de Git.
- `bash tests/check-deb.sh dist/visual-minipro_1.5.9-3_amd64.deb` validó arquitectura, scripts de mantenimiento, lanzador, icono, entrada del menú, udev, catálogo español, selección de BIN y XML privados, conteos del motor y búsqueda de una ROM de referencia. El proceso de MiniPro informó que libusb no podía inicializarse en el entorno sin bus USB. Las consultas de catálogos se completaron.
- Se comprobó el enlace del lanzador con una sesión GTK Broadway y D-Bus de prueba, configuración temporal y detección simulada. Hubo avisos del portal de escritorio y PipeWire en la sesión aislada. El proceso arrancó, llegó a la detección y resolvió las rutas privadas.
- Coverage.py 7.18.1 con `python3 -m coverage run --branch --source=visualminipro -m unittest discover -s tests` y pantalla GTK. Pasaron 126 de 126 pruebas. Líneas 3508/3624 (96,80 %), ramas 634/686 (92,42 %). Sin exclusiones adicionales.
- `apt-get -s install` reconoció la actualización desde 1.5.9-1. Sin instalación global, sin lintian y sin pruebas físicas. Pendientes instalación limpia, matriz de hardware y revisión cruzada.
