# Comparador de firmware

[[01-Requirements/Firmware-Comparator-v0.1|Requisitos]] · [[08-Development/Auditoria-Comparator|Informe para revisión]]

## Comparar archivos

1. Abra **Comparador de firmware** en la barra lateral. Si al inicio aparece un aviso sobre MiniPro, puede cerrarlo y trabajar con archivos locales sin programador.
2. Use **Abrir A…** y **Abrir B…** para elegir archivos binarios regulares. El lector compara bytes sin interpretar formatos ni exigir una extensión. El puntero sobre el nombre permite revisar la ruta. Pulse **Comparar**.
3. Compruebe los nombres, las longitudes y el SHA-256 de cada lado. El primer offset es cero. La columna izquierda indica el offset hexadecimal de la fila. A continuación se muestran 16 posiciones por lado. El desplazamiento es común. El subrayado marca diferencias, el azul la posición seleccionada y `--` un byte ausente. No hay relleno ni realineación.
4. Use **Anterior** y **Siguiente**. Active **Bloques** para recorrer inicios de intervalos contiguos. El contador de diferencias cuenta bytes, no bits. Un bloque puede atravesar filas. Si una fuente cambia, vuelva a comparar antes de exportar.
5. Con **Exportar JSON…**, elija un nombre nuevo. No se reemplaza un archivo existente. El informe puede ocupar más espacio que los BIN con cambios alternantes. Un fichero vacío frente a uno con contenido registra todos los bytes presentes como diferencias. Dos ficheros vacíos producen un aviso especial.

## Adquirir una serie

Seleccione una memoria compatible en **Programación de chips** y vuelva al comparador. Revise el nombre junto a **Solo lectura**. Elija de 2 a 10 lecturas. El valor inicial es 3. **Leer en carpeta…** abre el selector de destino. Al aceptar comienza la adquisición. No cambie de chip ni use el programador desde otra aplicación durante la sesión. La reserva solo cubre esta instancia.

Se comprueban el perfil del programador, el ejecutable y las bases de datos. Se usa el flujo binario de lectura predeterminado de MiniPro sin omitir errores de ID. No se escriben ni se borran chips desde esta página. El búfer de programación y la identificación MAME quedan separados. Se comprueba la longitud cuando el perfil declara una cantidad positiva en bytes reconocible. No se infieren bancos ni direcciones físicas. Un flujo vacío de hardware no es válido.

Cada sesión crea un directorio privado `capture-…` dentro del elegido. Los archivos `read-01.bin`, `read-02.bin`, etc. son muestras separadas incluso si coinciden. No hay eliminación automática. Los archivos `.part` son parciales o no confirmados y se excluyen. Conserve la carpeta y el informe juntos. Destino recomendado: almacenamiento local privado con enlaces duros y sincronización de directorios. Los nombres de archivo del informe pueden revelar información. Revíselo antes de compartirlo.

**Cancelar** impide iniciar otra lectura. La lectura activa puede tardar en terminar. No se fuerza la terminación de MiniPro. Una solicitud de cierre durante el trabajo pide detenerlo y mantiene la ventana abierta. Cuando finalice puede cerrar de nuevo. Tras cancelar una adquisición pulse **Revisar lecturas** para analizar lo conservado y generar un informe incompleto. Tras un error se analizan automáticamente los BIN confirmados. Un proceso USB bloqueado puede prolongar la espera sin límite.

La primera muestra es la referencia de la serie. Use el selector de parejas para examinar otras combinaciones. Las posiciones variables se cuentan una vez aunque varias muestras difieran. Coincidir no demuestra que el contenido sea el de fábrica. Un chip mal identificado puede dar lecturas repetibles. Una diferencia tampoco identifica por sí misma la causa ni la muestra correcta.

## Contrato del informe

JSON versión 1. Los ordinales empiezan en 1 y los offsets en 0. Los campos técnicos no se traducen.

| Campo | Significado |
|---|---|
| schema_version, session | Versión del formato, versión de la aplicación y estado de ejecución. Para hardware se incluyen modelo, perfil, firmware, versión de MiniPro si está disponible, cantidades, bytes esperados o null, huellas y categoría de error si procede. |
| sources | Nombre base, ordinal, tamaño y SHA-256 de cada fuente válida. Sin rutas absolutas añadidas, contenido binario ni serie completa del programador. |
| verdict | equal, different, empty, incomplete o hash_conflict. La igualdad se refiere exclusivamente a las entradas comparadas. |
| variable_count, hash_conflict | Número de posiciones variables únicas y aviso de contradicción entre digest y comparación binaria. |
| reference, comparisons | Pares de la primera muestra frente a las demás. Si se seleccionó una pareja adicional, se incluye también. Cada elemento da reference, ordinal, count, blocks y ranges_inclusive con pares [inicio, fin]. |

## Decisiones técnicas aplicadas

La autorización de implementación permitió usar las recomendaciones D1–D10 como decisiones técnicas de esta entrega. No se atribuye al propietario una votación separada de cada alternativa. Se eligió una página dentro de la ventana existente, datos de sesión propios y comparación por posición. El cálculo exhaustivo por bloques de 64 KiB evita mantener capturas completas en RAM. Cada índice conserva en disco temporal las máscaras comprimidas y en memoria recuentos, posiciones por fragmento y huellas. El consumo crece con el número de fragmentos y muestras. La vista solo solicita una ventana de 16 filas.

La salida incremental opcional de MiniproAPI.read evita una copia completa por captura y mantiene el contrato de lectura normal. ProcessInvoker drena los dos canales aun si el destino falla. El límite de diagnóstico de la lectura incremental es 4 MiB. Se evita registrar stdout. Antes de emitir un informe se verifican de nuevo las fuentes y se publica mediante enlace exclusivo tras sincronizar el temporal. Un fichero o directorio en red puede introducir latencia en las consultas de la vista. No se certifica recuperación tras fallo eléctrico.

No se añadieron dependencias. El paquete recompila GNU gettext e incluye los módulos Python automáticamente. Las pruebas gráficas requieren una pantalla GTK. Para el banco manual aislado use `python3 -m tests.benchmark_comparator` desde el repositorio en una sesión de prueba con espacio temporal suficiente.
