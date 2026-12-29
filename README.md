# MiniProGUI Linux en español

Interfaz gráfica para programadores XGecu en **Debian 13**, desarrollada con Python, GTK4 y Libadwaita. Permite leer y programar memorias, probar circuitos lógicos y comparar archivos de firmware. El nombre que aparece en el menú de aplicaciones es **Visual Minipro**.

**[Descargar el paquete Debian 1.5.9-3](https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish/releases/download/v1.5.9-3/visual-minipro_1.5.9-3_amd64.deb)** · [Todas las versiones](https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish/releases)

**Una sola instalación para Debian 13 en equipos de 64 bits Intel o AMD (amd64).** El paquete incluye la aplicación, MiniPro 0.7.4, las bases de datos de memorias y circuitos lógicos, la base de identificación de ROM de MAME, las traducciones, el icono y las reglas de acceso USB. No tiene que compilar MiniPro ni utilizar la terminal para abrir la aplicación.

## Instalación desde el escritorio

1. Descargue [visual-minipro_1.5.9-3_amd64.deb](https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish/releases/download/v1.5.9-3/visual-minipro_1.5.9-3_amd64.deb).
2. Abra el archivo con el instalador de paquetes de su escritorio. Pulse **Instalar** o **Actualizar** y autorice la operación. Debian puede necesitar conexión a Internet para resolver bibliotecas del sistema, como GTK4, Libadwaita, Python y libusb.
3. Con las operaciones del programador finalizadas, vuelva a conectar el USB para aplicar los permisos. Abra **Visual Minipro** desde el menú de aplicaciones. La comparación de archivos funciona también sin hardware.
4. Si utiliza un **T56 o T76**, importe una vez los [algoritmos de Xgpro](#algoritmos-para-t56-y-t76) correspondientes a su firmware. Los archivos del fabricante se obtienen por separado.

### Comprobación e instalación desde la terminal (opcional)

Descargue también la [suma SHA-256](https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish/releases/download/v1.5.9-3/visual-minipro_1.5.9-3_amd64.deb.sha256) en la misma carpeta. Si el escritorio no tiene instalador gráfico, use APT desde esa carpeta.

```bash
sha256sum --check visual-minipro_1.5.9-3_amd64.deb.sha256 && sudo apt install ./visual-minipro_1.5.9-3_amd64.deb
```

Para desinstalar la aplicación, use `sudo apt remove visual-minipro`. Las preferencias y los algoritmos instalados se guardan en la carpeta personal.

### Elegir el idioma

Al arrancar se detecta el idioma del sistema. En **Ajustes → Idioma** o **Settings → Language** puede elegir el idioma del sistema, inglés o español. Cierre la aplicación y vuelva a abrirla después de terminar cualquier operación en curso.

Si falta una traducción se usa el inglés. Los diagnósticos originales de minipro se conservan y los diálogos del sistema pueden seguir el idioma del escritorio. Consulte la [guía de internacionalización](docs/03-Technical/i18n.md).

## Funciones

| Función | Qué permite hacer |
|---|---|
| Programación de chips | Leer y escribir EEPROM y memorias flash, comprobar el identificador, verificar escrituras y gestionar las opciones de protección. |
| Comparador de firmware | Comparar dos BIN o entre 2 y 10 lecturas consecutivas, consultar SHA-256 y exportar un informe JSON. |
| Visor hexadecimal | Recorrer el contenido del búfer y localizar bytes diferentes entre dos imágenes. |
| Identificación de ROM | Calcular el SHA-1 del búfer y buscar coincidencias en una base MAME local. |
| Búsqueda y favoritos | Filtrar chips por nombre o por fragmentos guardados. |
| Pruebas lógicas | Probar circuitos 74xx y 40xx y localizar fallos por pin. |
| Información del programador | Consultar modelo, firmware, identificadores y avisos. Instalar algoritmos y actualizar el firmware en modelos compatibles. |

## Comparador de firmware

### Comparar dos archivos BIN

1. Abra **Comparador de firmware** en la barra lateral. Si aparece el aviso de que falta minipro, ciérrelo para continuar con los archivos locales.
2. Seleccione los archivos mediante **Abrir A…** y **Abrir B…**. Pulse **Comparar**.
3. Revise las longitudes y los hashes SHA-256. Los bytes diferentes aparecen subrayados. El azul señala la posición actual y `--` indica que falta un byte en ese lado.
4. Use **Anterior** y **Siguiente** para recorrer diferencias. Active **Bloques** para saltar al comienzo de cada intervalo consecutivo.
5. Pulse **Exportar JSON…** y elija un nombre nuevo. Los archivos originales se conservan.

Los desplazamientos empiezan en cero y se refieren al archivo. Se compara cada posición sin rellenar ni realinear los datos. Si una imagen es más larga, los bytes adicionales cuentan como diferencias.

### Comprobar varias lecturas del mismo chip

Seleccione la memoria en **Programación de chips**, vuelva al comparador y compruebe el perfil. Elija de 2 a 10 lecturas, con 3 como valor inicial. Pulse **Leer en carpeta…**. La adquisición comienza al aceptar el destino.

Cada serie crea una carpeta privada con los BIN originales. La primera muestra sirve de referencia y puede seleccionar otras parejas. **Cancelar** impide iniciar la siguiente lectura y espera a que termine la operación en curso. Los archivos parciales se identifican con `.part` y quedan fuera de la comparación. Tras cancelar, pulse **Revisar lecturas** para analizar las muestras conservadas.

El comparador solo lee el chip. La coincidencia entre muestras indica repetibilidad, pero **no demuestra que el firmware sea correcto o auténtico**. Un error sistemático puede reproducirse en todas las adquisiciones. El comparador no cambia el búfer de programación.

Utilice un sistema de archivos local que admita enlaces duros, como ext4, tanto para las capturas como para la exportación JSON. FAT y exFAT no sirven como destino directo. Reserve espacio para las lecturas, los índices temporales y el informe. Si `/tmp` está en tmpfs, los índices pueden consumir memoria RAM adicional.

[Guía del comparador y formato del informe](docs/03-Technical/Firmware-Comparator.md)

## Conectar el programador

La interfaz reconoce **TL866A, TL866CS, TL866II+, T48, T56 y T76**. Las operaciones disponibles dependen del modelo, el chip y los algoritmos instalados.

El lanzador usa una copia privada de [minipro de David Griffith](https://gitlab.com/DavidGriffith/minipro) en `/usr/lib/visual-minipro/bin/minipro`. Las instalaciones existentes del sistema se conservan. Si había configurado otra ruta en **Ajustes → Ejecutable de minipro**, use el botón de restablecer para volver al ejecutable incluido.

Si no aparece el dispositivo, compruebe el cable USB y vuelva a detectar el programador. El paquete instala reglas udev con acceso para la sesión local activa. En sistemas antiguos puede necesitar pertenecer al grupo `plugdev` y volver a iniciar sesión. No ejecute la interfaz como administrador.

### Algoritmos para T56 y T76

Estos programadores necesitan algoritmos externos distribuidos con Xgpro. Si faltan, la aplicación avisa y desactiva las operaciones que los requieren.

1. Consulte la versión del firmware y el paquete recomendado en **Información del programador**.
2. Obtenga del fabricante el archivo de Xgpro correspondiente a su modelo y versión.
3. En **Instalación del paquete de software**, pulse **Seleccionar paquete…** y revise la comprobación SHA-256 cuando esté disponible.
4. Pulse **Instalar…** y lea el diálogo de confirmación. Un paquete con firmware distinto puede provocar una actualización del programador.

**No desconecte el programador durante una actualización.** Un archivo incorrecto o una interrupción puede inutilizarlo. Una suma de comprobación desconocida no acredita que el paquete sea válido.

La aplicación extrae los algoritmos y genera un archivo `algorithm.xml` para cada modelo y versión. Por ejemplo, en el T76 se guarda bajo `~/.local/share/visual-minipro/T76/0x<versión>/`. Se pasa a minipro mediante `--algorithms`. Tras cambiar el firmware, reinstale el paquete correspondiente.

## Identificación de ROM con MAME

Al leer un chip o abrir un archivo en **Programación de chips**, la aplicación calcula el SHA-1 del búfer en segundo plano. La pestaña de MAME muestra las máquinas que utilizan esa ROM, con su descripción, año, fabricante y nombre de archivo. El comparador utiliza SHA-256 de forma independiente.

El instalador publicado incluye `mame_roms.db` con 164.834 registros, procedente del [paquete Linux original](https://github.com/Guimli/miniproGUI_Linux/releases/tag/v1.5.9). Para usar otra versión de [MAME-Embedded-Database](https://github.com/Guimli/MAME-Embedded-Database), elija el archivo en **Ajustes → Base de datos de ROM de MAME**. La búsqueda sigue este orden.

1. Ruta configurada expresamente en Ajustes.
2. `data/mame_roms.db` junto al código o en `/usr/share/visual-minipro/data/` si se incluyó al construir el paquete.
3. `~/MAME-Embedded-Database/mame_roms.db`.
4. `/usr/local/share/minipro/mame_roms.db` y `/usr/share/minipro/mame_roms.db`.

La base SQLite se abre en modo de solo lectura. El índice de `roms.sha1` usa valores binarios de 20 bytes, las descripciones se descomprimen con zlib y el tamaño se obtiene con `1 << size_pow2`. Sin base de datos siguen disponibles las demás funciones.

## Ejecutar desde el código fuente

Este apartado es para desarrollo. Al ejecutar desde el repositorio, la interfaz busca minipro en el sistema o en la ruta configurada. La copia privada se instala con el paquete Debian.

```bash
sudo apt install git python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 libarchive-tools
git clone https://github.com/PunkDevloPer/miniproGUI_Linux_Spanish.git
cd miniproGUI_Linux_Spanish
python3 -m visualminipro
```

Para una instalación de desarrollo, `./install.sh` crea un lanzador en `~/.local/bin` y una entrada de escritorio que apuntan al repositorio. Evite combinarla con el paquete Debian. El lanzador local puede tener prioridad sobre `/usr/bin/visual-minipro`. Si cambia al paquete, retire únicamente los accesos creados por el instalador local después de comprobar su destino.

### Construir el paquete Debian

```bash
sudo apt install build-essential dpkg-dev fakeroot gettext git pkg-config libusb-1.0-0-dev zlib1g-dev xz-utils
git clone https://gitlab.com/DavidGriffith/minipro.git ../minipro
./build-deb.sh
```

El constructor compila desde el commit `3e2f4911fa86f72a57ae0ace777342e75da5e7cc` del repositorio local de minipro. Si ya tiene el clon en otra carpeta, indique `MINIPRO_SRC=/ruta/al/clon ./build-deb.sh`. Se incluye el código fuente de esa revisión en `/usr/share/doc/visual-minipro/minipro-source.tar.xz`. La compilación no instala minipro globalmente.

El resultado queda en `dist/` con la arquitectura nativa de Debian. Se pueden definir `DEB_REVISION` y `MAINTAINER`. El script recompila el catálogo español e incluye MAME si existe `data/mame_roms.db`. Para reproducir la versión completa, siga la [guía de la base MAME](data/README.md) antes de compilar. La opción `--install` instala el paquete generado y `--clean` elimina los directorios de compilación `build/` y `dist/`.

### Pruebas

Ejecute desde la raíz del proyecto con GNU gettext disponible y una sesión gráfica para las pruebas de GTK. Use una configuración temporal para no modificar sus preferencias.

```bash
XDG_CONFIG_HOME="$(mktemp -d)" GSETTINGS_BACKEND=memory python3 -m unittest discover -s tests -v
```

Para comprobar un paquete completo de confianza en un entorno sin hardware conectado, ejecute `bash tests/check-deb.sh dist/visual-minipro_1.5.9-3_amd64.deb` con `desktop-file-utils` y `udev` instalados. La prueba extrae el paquete sin instalarlo.

Las pruebas cubren la interpretación de la salida de minipro, los flujos simulados de lectura y escritura, la interfaz, las traducciones, el comparador y MAME. Las pruebas que requieren la base real se omiten cuando falta. El banco manual `python3 -m tests.benchmark_comparator` emplea archivos sintéticos de hasta 1 GiB y necesita espacio temporal suficiente.

## Arquitectura y compatibilidad

La aplicación adapta a Linux la interfaz de Visual Minipro para macOS. GTK4 se comunica con `MiniproAPI`, que delega en `MiniproInvoker` para ejecutar la herramienta externa. Los trabajos largos se realizan en hilos y las actualizaciones de interfaz se entregan mediante `GLib.idle_add`.

| Recurso | Ubicación o mecanismo |
|---|---|
| Aplicación instalada | `/usr/share/visual-minipro/` |
| Preferencias | `~/.config/visual-minipro/settings.json` |
| Datos del usuario | `~/.local/share/visual-minipro/` |
| Bases de chips | `infoic.xml` y `logicic.xml` en `/usr/share/visual-minipro/minipro/` del paquete |
| Extracción de paquetes | `bsdtar` de `libarchive-tools`, gzip y Base64 |
| Traducciones | GNU gettext, `po/es.po` y catálogo compilado `.mo` |

Las rutas personales respetan `XDG_CONFIG_HOME` y `XDG_DATA_HOME`. La aplicación retira comentarios incompatibles con el analizador XML de Python y guarda en caché los nombres de dispositivos. Detecta primero el programador para evitar la consulta interactiva de `minipro --list` sin hardware.

### Validación y límites conocidos

- El proyecto Linux de origen documenta pruebas de lectura y escritura de EPROM en un T76 físico. La validación del comparador de esta versión se realizó con simuladores de los seis modelos. Queda pendiente su comprobación física por modelo y chip.
- La lista muestra hasta 2.000 resultados. Afine la búsqueda para acceder al resto.
- La opción de base InfoIC antigua requiere `infoic_0.7.4.xml`.
- El bloqueo del programador solo cubre la propia aplicación. No utilice otra herramienta sobre el mismo dispositivo durante una serie. Si el proceso de minipro se bloquea, la cancelación puede tardar indefinidamente.

## Licencia y créditos

Esta adaptación se distribuye bajo [GNU GPL versión 3 exclusivamente](LICENSE). El programa externo minipro tiene su propia licencia GPL-3.0-o-posterior y se ejecuta como proceso independiente.

- [Visual Minipro](https://github.com/moozzyk/MiniproUI), de Pawel Kadluczka, aplicación original para macOS.
- [MiniProGUI Linux](https://github.com/Guimli/miniproGUI_Linux), adaptación original para Linux de Guimli.
- [minipro](https://gitlab.com/DavidGriffith/minipro), de David Griffith, comunicación con los programadores.
- [MAME-Embedded-Database](https://github.com/Guimli/MAME-Embedded-Database), base de ROM e identificación mediante SHA-1.
