# Base MAME del paquete de escritorio

La versión 1.5.9-3 incluye la base SQLite del [paquete de Guimli v1.5.9](https://github.com/Guimli/miniproGUI_Linux/releases/tag/v1.5.9), generada con [MAME-Embedded-Database](https://github.com/Guimli/MAME-Embedded-Database). Contiene metadatos de identificación, no imágenes de ROM. La aplicación la abre en modo de solo lectura.

Para preparar la misma base al compilar desde el repositorio, descargue el paquete original en un directorio temporal y verifíquelo antes de extraer el archivo. Desde la raíz de este proyecto, con Bash, ejecute lo siguiente.

```bash
(
    set -euo pipefail
    archivo=/ruta/al/visual-minipro_1.5.9-1_all.deb
    echo "edf86fdae2a27272bd9cc7304f7972b57736f4c2a20f8e3222336af07fbcfc3e  $archivo" | sha256sum -c
    temporal=$(mktemp)
    trap 'rm -f "$temporal"' EXIT
    dpkg-deb --fsys-tarfile "$archivo" | tar -xO ./usr/share/visual-minipro/data/mame_roms.db > "$temporal"
    echo "b1c7ea7aa42d0d84e713f8dbfcb866d982b96b97b8719fd42ae0c2351ce1dac8  $temporal" | sha256sum -c
    cp -n "$temporal" data/mame_roms.db
)
```

Sustituya la ruta por la del archivo descargado. Si ya existe una base local, se conserva. También puede usar otra versión compatible generada por el proyecto original. La base queda fuera del historial de Git. Si se omite, el constructor avisa y las demás funciones siguen disponibles.
