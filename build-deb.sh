#!/bin/bash
# Build an installable .deb for Visual Minipro (Linux port).
#
#   ./build-deb.sh              build the package into dist/
#   ./build-deb.sh --install    build it, then install it with apt
#   ./build-deb.sh --clean      remove build/ and dist/
#
# The package version is read from the application source so the two can never
# drift. Override the Debian revision or maintainer with:
#   DEB_REVISION=3 MAINTAINER="Jane <jane@example.org>" ./build-deb.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$APP_DIR/build"
DIST_DIR="$APP_DIR/dist"

PACKAGE="visual-minipro"
DEB_REVISION="${DEB_REVISION:-3}"
MINIPRO_SRC="${MINIPRO_SRC:-$APP_DIR/../minipro}"
MINIPRO_COMMIT=3e2f4911fa86f72a57ae0ace777342e75da5e7cc
MAINTAINER="${MAINTAINER:-$(id -un)@$(hostname --fqdn 2>/dev/null || hostname)}"
case "$MAINTAINER" in
    *"<"*) ;;                                   # already "Name <email>"
    *) MAINTAINER="Visual Minipro packaging <$MAINTAINER>" ;;
esac

# Where the application lives once installed.
INSTALL_PREFIX="/usr/share/$PACKAGE"

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m warning:\033[0m %s\n' "$*" >&2; }
die()   { printf '\033[1;31m error:\033[0m %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- clean

if [ "${1:-}" = "--clean" ]; then
    rm -rf "$BUILD_DIR" "$DIST_DIR"
    info "Removed build/ and dist/"
    exit 0
fi

command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb not found (install dpkg-dev)"
command -v fakeroot >/dev/null 2>&1 || die "fakeroot not found (sudo apt install fakeroot)"
command -v msgfmt >/dev/null 2>&1 || die "msgfmt not found (install gettext)"

ARCH="$(dpkg --print-architecture)"
git -C "$MINIPRO_SRC" cat-file -e "$MINIPRO_COMMIT^{commit}" 2>/dev/null ||
    die "Falta el código de minipro $MINIPRO_COMMIT. Consulte MINIPRO_SRC en README.md."

# --------------------------------------------------------------- version

VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' \
    "$APP_DIR/visualminipro/minipro/processors/app_info.py")"
[ -n "$VERSION" ] || die "Could not read APP_VERSION from the application source"
FULL_VERSION="${VERSION}-${DEB_REVISION}"

info "Building $PACKAGE $FULL_VERSION"

# ----------------------------------------------------------------- stage

STAGE="$BUILD_DIR/$PACKAGE"
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" \
         "$STAGE$INSTALL_PREFIX" \
         "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" \
         "$STAGE/usr/share/icons/hicolor/scalable/apps" \
         "$STAGE/usr/share/doc/$PACKAGE" \
         "$STAGE/usr/share/man/man1"

info "Staging application files"
# Ship the app only - no tests, no caches, no development helpers.
cp -r "$APP_DIR/visualminipro" "$STAGE$INSTALL_PREFIX/"
mkdir -p "$STAGE$INSTALL_PREFIX/visualminipro/locale/es/LC_MESSAGES"
msgfmt --check --check-format "$APP_DIR/po/es.po" \
    -o "$STAGE$INSTALL_PREFIX/visualminipro/locale/es/LC_MESSAGES/visual-minipro.mo"
find "$STAGE$INSTALL_PREFIX" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$STAGE$INSTALL_PREFIX" -name '*.py[co]' -delete

# Compilar solo la revisión fijada, sin objetos ni cambios del árbol del usuario.
info "Compilando MiniPro para $ARCH"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
SOURCE="$STAGE/usr/share/doc/$PACKAGE/minipro-source.tar.xz"
git -C "$MINIPRO_SRC" archive --prefix=minipro/ "$MINIPRO_COMMIT" | xz -T1 > "$SOURCE"
tar -xJf "$SOURCE" -C "$WORK"
ENGINE="$STAGE/usr/lib/$PACKAGE/bin/minipro"
(
    cd "$WORK/minipro"
    make -j2 minipro SHARE_INSTDIR="$INSTALL_PREFIX/minipro" GIT_BRANCH=master \
        CFLAGS="$(dpkg-buildflags --get CFLAGS)" LDFLAGS="$(dpkg-buildflags --get LDFLAGS)"
    install -Ds -m755 minipro "$ENGINE"
    install -Dm644 infoic.xml logicic.xml -t "$STAGE$INSTALL_PREFIX/minipro"
    install -Dm644 udev/60-minipro.rules "$STAGE/usr/lib/udev/rules.d/60-visual-minipro.rules"
)
NATIVE_DEPS=$(cd "$WORK/minipro" && dpkg-shlibdeps -O "$ENGINE" | sed -n 's/^shlibs:Depends=//p')
[ -n "$NATIVE_DEPS" ] || die "No se pudieron determinar las dependencias de MiniPro."

# The bundled MAME ROM database, if present. It sits beside the Python package
# so that the same relative lookup works in the source tree and once installed.
if [ -f "$APP_DIR/data/mame_roms.db" ]; then
    DB_SIZE="$(du -h "$APP_DIR/data/mame_roms.db" | cut -f1)"
    info "Including MAME database ($DB_SIZE)"
    mkdir -p "$STAGE$INSTALL_PREFIX/data"
    cp "$APP_DIR/data/mame_roms.db" "$STAGE$INSTALL_PREFIX/data/"
else
    warn "data/mame_roms.db not found - the package will ship without it"
fi

# ---------------------------------------------------------------- launcher

# Launcher privado, sin reemplazar otras instalaciones de minipro.
cat > "$STAGE/usr/bin/$PACKAGE" <<'EOF'
#!/bin/sh
set -eu
prefix=$(dirname "$(dirname "$(readlink -f "$0")")")
app="$prefix/share/visual-minipro"
export PATH="$prefix/lib/visual-minipro/bin:/usr/bin:/bin"
export MINIPRO_HOME="$app/minipro"
cd "$MINIPRO_HOME"
exec /usr/bin/python3 -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from visualminipro.ui.app import main; sys.exit(main(sys.argv))' "$app" "$@"
EOF
chmod 755 "$STAGE/usr/bin/$PACKAGE"

# ----------------------------------------------------------------- icon

cat > "$STAGE/usr/share/icons/hicolor/scalable/apps/$PACKAGE.svg" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
  <rect x="16" y="16" width="32" height="32" rx="3" fill="#3584e4"/>
  <rect x="23" y="23" width="18" height="18" rx="2" fill="#1c71d8"/>
  <g fill="#5e5c64">
    <rect x="8"  y="21" width="8" height="4" rx="1"/>
    <rect x="8"  y="30" width="8" height="4" rx="1"/>
    <rect x="8"  y="39" width="8" height="4" rx="1"/>
    <rect x="48" y="21" width="8" height="4" rx="1"/>
    <rect x="48" y="30" width="8" height="4" rx="1"/>
    <rect x="48" y="39" width="8" height="4" rx="1"/>
  </g>
</svg>
EOF

# --------------------------------------------------------------- desktop

sed -e "s|^Exec=.*|Exec=$PACKAGE|" \
    -e "s|^Icon=.*|Icon=$PACKAGE|" \
    "$APP_DIR/visual-minipro.desktop" \
    > "$STAGE/usr/share/applications/$PACKAGE.desktop"

# --------------------------------------------------------------- man page

cat > "$STAGE/usr/share/man/man1/$PACKAGE.1" <<EOF
.TH VISUAL-MINIPRO 1 "$(date -u '+%B %Y')" "$PACKAGE $VERSION" "User Commands"
.SH NAME
visual-minipro \- graphical front-end for XGecu chip programmers
.SH SYNOPSIS
.B visual-minipro
.SH DESCRIPTION
.B visual-minipro
is a GTK4 front-end for the
.BR minipro (1)
command-line tool, supporting the XGecu TL866A/CS, TL866II+, T48, T56 and T76
programmers. It reads and writes EEPROM and flash devices, tests 74xx/40xx
logic ICs, installs the Xgpro algorithm bundles required by the T56 and T76,
and updates programmer firmware.
.PP
After every chip read or file open the buffer is hashed with SHA1 and looked up
in a MAME ROM database, when one is configured, to identify known arcade ROMs.
.SH REQUIREMENTS
The package includes minipro, chip databases and USB access rules.
For T56 and T76, import the matching Xgpro algorithms from Programmer Info.
.SH FILES
.TP
.I ~/.config/$PACKAGE/settings.json
User settings.
.TP
.I ~/.local/share/$PACKAGE/
Generated algorithm databases, keyed by programmer model and firmware version.
.SH SEE ALSO
.BR minipro (1)
EOF
gzip -9n "$STAGE/usr/share/man/man1/$PACKAGE.1"

# ------------------------------------------------------------ doc/copyright

cp "$APP_DIR/README.md" "$STAGE/usr/share/doc/$PACKAGE/"
install -Dm644 "$APP_DIR/data/README.md" "$STAGE/usr/share/doc/$PACKAGE/data/README.md"
install -Dm644 "$APP_DIR/docs/03-Technical/"{Firmware-Comparator,i18n}.md \
    -t "$STAGE/usr/share/doc/$PACKAGE/docs/03-Technical/"

cat > "$STAGE/usr/share/doc/$PACKAGE/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Visual Minipro (Linux port)
Source: https://github.com/moozzyk/MiniproUI
Comment:
 A GTK4 port of Visual Minipro by Pawel Kadluczka, driving the minipro tool by
 David Griffith (https://gitlab.com/DavidGriffith/minipro).
 .
 The two upstreams are not licensed identically. minipro is GPL-3+, but Visual
 Minipro ships the GPL version 3 text with no "or any later version" grant, in
 its LICENSE file, its README or its source headers. This port is a derivative
 of Visual Minipro - it reuses its parsing rules, the T76 algorithm byte
 offsets, the software-bundle checksum table and its test fixtures - so it
 inherits the more restrictive of the two: GPL-3 only.

Files: *
Copyright: 2025-2026 Pawel Kadluczka and the Visual Minipro Linux port contributors
License: GPL-3
 This program is free software: you can redistribute it and/or modify
 it under the terms of the GNU General Public License version 3 as
 published by the Free Software Foundation.
 .
 This program is distributed in the hope that it will be useful,
 but WITHOUT ANY WARRANTY; without even the implied warranty of
 MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 GNU General Public License for more details.
 .
 On Debian systems, the complete text of the GNU General Public License
 version 3 can be found in /usr/share/common-licenses/GPL-3.

Files: usr/lib/visual-minipro/bin/minipro usr/share/visual-minipro/minipro/*
 usr/lib/udev/rules.d/60-visual-minipro.rules usr/share/doc/visual-minipro/minipro-source.tar.xz
Copyright: David Griffith and minipro contributors
License: GPL-3+
 See /usr/share/common-licenses/GPL-3 and the bundled source archive.
Comment: https://gitlab.com/DavidGriffith/minipro
 See the included upstream README for credits for the MIT-licensed logic tests.
EOF

if [ -f "$STAGE$INSTALL_PREFIX/data/mame_roms.db" ]; then
    cat >> "$STAGE/usr/share/doc/$PACKAGE/copyright" <<'EOF'

Files: usr/share/visual-minipro/data/mame_roms.db
Copyright: MAME contributors and Guimli
License: GPL-2
 See /usr/share/common-licenses/GPL-2.
Comment: https://github.com/Guimli/MAME-Embedded-Database
EOF
fi

cat > "$BUILD_DIR/changelog" <<EOF
$PACKAGE ($FULL_VERSION) unstable; urgency=medium

  * Bundle minipro, chip databases and desktop USB access rules.
  * GTK4/libadwaita port of Visual Minipro $VERSION for Linux.
  * Supports TL866A/CS, TL866II+, T48, T56 and T76 programmers.
  * Spanish interface and read-only firmware comparison with SHA-256 and JSON reports.
  * Optional SHA1 and MAME ROM identification in Chip Programming.

 -- $MAINTAINER  $(date -R)
EOF
gzip -9nc "$BUILD_DIR/changelog" > "$STAGE/usr/share/doc/$PACKAGE/changelog.Debian.gz"

# ---------------------------------------------------------------- control

INSTALLED_SIZE="$(du -ks "$STAGE" | cut -f1)"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PACKAGE
Version: $FULL_VERSION
Section: electronics
Priority: optional
Architecture: $ARCH
Depends: $NATIVE_DEPS,
         udev,
         python3 (>= 3.9),
         python3-gi (>= 3.42),
         python3-gi-cairo,
         gir1.2-gtk-4.0 (>= 4.10),
         gir1.2-adw-1 (>= 1.5),
         libarchive-tools
Suggests: sqlite3
Maintainer: $MAINTAINER
Installed-Size: $INSTALLED_SIZE
Homepage: https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish
Description: graphical front-end for XGecu chip programmers
 Visual Minipro is a GTK4/libadwaita application for XGecu programmers
 (TL866A/CS, TL866II+, T48, T56 and T76). It reads and writes EEPROM and flash
 devices, tests 74xx/40xx logic ICs, installs the Xgpro algorithm bundles the
 T56 and T76 require, and updates programmer firmware.
 .
 The interface supports English and Spanish. The firmware comparator checks
 local BIN files or repeated chip readings and exports JSON reports. ROM
 identification uses an optional local MAME database.
 .
 Includes a private minipro executable, InfoIC and LogicIC databases and
 USB rules. T56 and T76 require a separate import of vendor algorithms.
EOF

# --------------------------------------------------------------- maintainer

cat > "$STAGE/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e

if [ "\$1" = "configure" ]; then
    if command -v py3compile >/dev/null 2>&1; then
        py3compile -p $PACKAGE $INSTALL_PREFIX >/dev/null 2>&1 || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
    fi

    if command -v udevadm >/dev/null 2>&1; then
        udevadm control --reload-rules || true
    fi
fi

exit 0
EOF

cat > "$STAGE/DEBIAN/prerm" <<EOF
#!/bin/sh
set -e

if command -v py3clean >/dev/null 2>&1; then
    py3clean -p $PACKAGE >/dev/null 2>&1 || true
fi
find $INSTALL_PREFIX -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true

exit 0
EOF

cat > "$STAGE/DEBIAN/postrm" <<EOF
#!/bin/sh
set -e

if [ "\$1" = "remove" ] || [ "\$1" = "purge" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
    fi
    if command -v udevadm >/dev/null 2>&1; then
        udevadm control --reload-rules || true
    fi
    rmdir $INSTALL_PREFIX 2>/dev/null || true
fi

exit 0
EOF

chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm" "$STAGE/DEBIAN/postrm"

# ------------------------------------------------------------ permissions

info "Normalising permissions"
find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE$INSTALL_PREFIX" -type f -exec chmod 644 {} +
find "$STAGE/usr/share/applications" "$STAGE/usr/share/icons" \
     "$STAGE/usr/share/doc" "$STAGE/usr/share/man" -type f -exec chmod 644 {} +
chmod 755 "$STAGE/usr/bin/$PACKAGE" \
          "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm" "$STAGE/DEBIAN/postrm"

# ----------------------------------------------------------------- build

mkdir -p "$DIST_DIR"
DEB_FILE="$DIST_DIR/${PACKAGE}_${FULL_VERSION}_${ARCH}.deb"

info "Building $DEB_FILE"
fakeroot dpkg-deb --build --root-owner-group "$STAGE" "$DEB_FILE" >/dev/null

if command -v lintian >/dev/null 2>&1; then
    info "Running lintian"
    lintian --no-tag-display-limit "$DEB_FILE" || warn "lintian reported issues (see above)"
else
    warn "lintian is not installed - skipping package checks"
fi

info "Done: $DEB_FILE ($(du -h "$DEB_FILE" | cut -f1))"
echo
echo "Install with:"
echo "  sudo apt install $DEB_FILE"
echo "Remove with:"
echo "  sudo apt remove $PACKAGE"

# --------------------------------------------------------------- install

if [ "${1:-}" = "--install" ]; then
    info "Installing"
    sudo apt install -y "$DEB_FILE"
fi
