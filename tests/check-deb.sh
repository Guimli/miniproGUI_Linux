#!/bin/bash
# Ensayo del paquete completo en un entorno de prueba sin programadores USB.
set -euo pipefail
deb=${1:?Indique la ruta al paquete .deb de confianza}
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
test "$(dpkg-deb -f "$deb" Architecture)" = "$(dpkg --print-architecture)"
dpkg-deb -x "$deb" "$root"
dpkg-deb -e "$deb" "$root/control"
for script in postinst prerm postrm; do sh -n "$root/control/$script"; done
desktop="$root/usr/share/applications/visual-minipro.desktop"
desktop-file-validate "$desktop"
grep -qx 'Terminal=false' "$desktop"
grep -qx 'Exec=visual-minipro' "$desktop"
test -s "$root/usr/share/icons/hicolor/scalable/apps/visual-minipro.svg"
udevadm verify "$root/usr/lib/udev/rules.d/60-visual-minipro.rules"
tar -tJf "$root/usr/share/doc/visual-minipro/minipro-source.tar.xz" minipro/src/main.c
export XDG_CONFIG_HOME="$root/config" LANGUAGE=es
"$root/usr/bin/visual-minipro" --help >"$root/help"
grep -q visual-minipro "$root/help"
cd "$root/usr/share/visual-minipro"
export MINIPRO_HOME="$PWD/minipro"
export PATH="$root/usr/lib/visual-minipro/bin:/usr/bin:/bin"
python3 -I - <<'PY'
import subprocess
import sys
from pathlib import Path

app = Path.cwd()
sys.path.insert(0, str(app))
from visualminipro import i18n
from visualminipro.minipro import find_minipro
from visualminipro.utils import find_database, find_by_sha1, logicic_path, resolve_infoic_path

i18n.configure("auto")
assert i18n._("Firmware Comparator") == "Comparador de firmware"
assert resolve_infoic_path(None) == app / "minipro/infoic.xml"
assert logicic_path() == app / "minipro/logicic.xml"
assert find_database() == app / "data/mame_roms.db"
assert any(m.machine_name == "polepos" for m in find_by_sha1(
    find_database(), "52342572940489175607BBF5B6CFD05EE9B0F004"))
engine = app.parents[1] / "lib/visual-minipro/bin/minipro"
assert Path(find_minipro()) == engine
result = subprocess.run([engine, "--version"], capture_output=True, timeout=20, check=True)
assert b"T76:" in result.stderr and b"Logic:" in result.stderr
print("OK: MiniPro privado, XML, MAME, lanzador, reglas USB y traducciones")
PY
