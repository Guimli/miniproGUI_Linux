# Firmware Comparator · Especificación de requisitos v0.1

**Borrador para evaluación del propietario · 28 de diciembre de 2026 · CODEX**

Base inspeccionada en `feature/i18n`, commit `96706e3`. Análisis estático local. Este documento no aprueba diseño, límites, comportamiento predeterminado ni implementación. Los objetivos proceden del encargo. Los criterios son propuestas de verificación. Las referencias D indican elecciones pendientes, incluidos los valores numéricos de prueba.

## 1. Objetivo y límites

Un técnico debe poder responder qué bytes cambian entre dos imágenes y si varias adquisiciones del mismo chip, con la misma configuración declarada, entregan los mismos datos. Debe conservar la evidencia para repetir la comparación independientemente del hardware.

**Una coincidencia demuestra igualdad de las muestras comparadas.** Incluso diez lecturas iguales pueden reproducir el mismo error sistemático de selección, direccionamiento o contacto. No certifican originalidad, autenticidad, integridad respecto a fábrica ni funcionamiento. Una discrepancia tampoco identifica su causa. La identidad física del chip depende de la custodia del operador.

Alcance solicitado: BIN, adquisición consecutiva de solo lectura, SHA-256, comparación exhaustiva, vista hexadecimal, navegación e informes. No se presupone permiso para escribir, borrar, desproteger, actualizar firmware, corregir por mayoría, reconstruir datos, interpretar formatos de fabricante ni subir muestras a servicios externos.

### Semántica candidata para validar los requisitos

- Un offset es un índice de byte desde cero en el flujo entregado. No implica una dirección física, banco, palabra, zona de fusibles ni región NAND. La última posición de un archivo de longitud L > 0 es L−1.
- En la propuesta D2 se comparan posiciones iguales. Hay diferencia con dos valores distintos o con un byte presente en un solo lado. La ausencia se representa separada de 00 y FF. No se insertan rellenos ni se realinean secuencias.
- D es el número de posiciones diferentes en la unión de ambas longitudes. Un bloque es un intervalo maximal inclusivo [inicio, fin] de posiciones diferentes. Su longitud es fin−inicio+1. La suma de longitudes debe ser D. Ninguna frontera interna de procesamiento divide un bloque.
- Para N lecturas, la propuesta D3 separa el número de diferencias por pareja del número de posiciones únicas variables. Una posición que cambia en dos parejas cuenta una sola vez en el resumen de la sesión.
- Separar **ejecución** (completa, cancelada o fallida), **comparación** (sin diferencias, con diferencias o sin evidencia suficiente) y **longitud esperada** (verificada, incompatible o desconocida). Una serie incompleta nunca recibe el veredicto global «N lecturas consistentes». Conservar las discrepancias ya verificadas y el denominador real.

## 2. Arquitectura observada y límites de reutilización

Rutas relativas a `visualminipro/` salvo indicación contraria.

| Punto inspeccionado | Comportamiento actual | Consecuencia para el comparador |
|---|---|---|
| `ui/window.py`, PAGES, MainWindow.refresh | Navegación con Gtk.Stack, páginas compartiendo MiniproModel y detección al inicio o bajo demanda | Reutilizar navegación y estado detectado. La detección global puede mostrar avisos incluso en trabajo sin hardware. No condicionar la comparación local a su éxito. |
| `ui/chip_programming.py`, _on_open_file, _on_save_file, _start_read | Gtk.FileDialog y Path.read_bytes/write_bytes en la devolución del diálogo. La lectura del chip se delega a un trabajador y acaba en set_buffer | Reutilizar diálogos, selección y progreso. Evitar E/S masiva en GTK, sobrescritura y sustitución del búfer activo. |
| `ui/model.py`, set_buffer, analyze_buffer_blocking | Un único bytes y su procedencia. Reemplazarlo invalida SHA-1, consulta MAME y emite señales | Mantener entradas y sesión independientes. SHA-256 no sustituye al SHA-1 de identificación MAME. |
| `minipro/api.py`, MiniproAPI.read | Construye argumentos separados `--device … --read - --infoic …`. Admite `--algorithms` y, opcionalmente, `--no_id_error`. Retorna bytes | Conservar dialecto y resolución de recursos. No heredar sin revisión la opción de ignorar el ID ni invocar los métodos de escritura. |
| `minipro/invoker.py`, find_minipro, MiniproInvoker, ProcessInvoker | Resuelve ejecutable configurado o PATH y comprueba dialecto. Popen, selectores y fragmentos de 65 536 bytes. Acumula ambas salidas y las concatena. stderr da progreso y se filtra ruido libusb | No hay destino incremental ni cancelación pública. El límite de 20 s del sondeo no limita la lectura. select y wait pueden esperar indefinidamente. El bloqueo de resolución protege la caché, no reserva el dispositivo. |
| `minipro/processors/simple.py`, utils.py, `minipro/errors.py` | ReadProcessor aplica ensure_no_error y exige código cero. Reconoce entre otros errores de E/S, ID y programador ausente. El progreso se interpreta por fragmentos | Reutilizar clasificación. Cero no valida longitud. El 100 % del progreso no confirma éxito. Una excepción no entrega los bytes parciales al llamador. |
| `minipro/processors/device_details.py`, `minipro/model.py`, `utils/infoic.py`, `utils/algorithm_xml.py` | Memory llega como texto. Hay seis modelos reconocidos. T56 y T76 dependen de algoritmos externos | No inferir longitud universal de una etiqueta ni asumir todas las regiones. Validar por combinación programador, dispositivo y recurso. |
| `ui/tasks.py`, `ui/widgets.py` | run_async inicia hilo daemon. GLib.idle_add entrega éxito/error y on_main_thread comunica progreso. Existen ProgressDialog y error_dialog | Reutilizar despacho. Cerrar la ventana no garantiza el cierre del hijo ni la persistencia. Se requiere gestión explícita de sesión y callbacks tardíos. |
| `ui/hex_view.py` | HexLineModel y Gio.ListModel generan bajo demanda filas de 16 bytes como cadenas sobre bytes completos | Reutilizar geometría y virtualización. Faltan acceso por ventanas, sincronización entre lados y atributos por byte. |
| `i18n.py`, `ui/app.py`, `ui/settings_page.py`, `utils/settings.py`, `po/es.po` | Selección auto/en/es persistida, aplicada al iniciar antes de importar páginas. Inglés de respaldo. build-deb.sh recompila MO | Usar mensajes traducibles completos y formatos con parámetros. Mantener claves de datos, hashes y diagnósticos originales independientes del idioma. |
| `tests/test_processors.py`, `tests/test_i18n.py`, `tests/fake_minipro.py` | Pruebas de procesadores y catálogo. El simulador produce 32 KiB deterministas. `tests/fake-bin/minipro` usa una ruta absoluta ajena al repositorio actual | Base para pruebas aisladas. Faltan secuencias variables, bloqueos y fallos. Verificar identidad del simulador y bloquear la prueba si falla, sin recurrir al ejecutable real. |

**Riesgo observado.** InvocationResult.__repr__ decodifica stdout antes de acortarlo a 500 caracteres. ProcessInvoker registra el resultado a nivel INFO. Puede exponer fragmentos y aumentar el pico de RAM. No se ha revisado ningún volcado real. La corrección transversal requiere autorización independiente.

### Separación de responsabilidades propuesta, sin decisión arquitectónica

La página GTK presentaría dos fuentes seleccionables y el estado. Una sesión coordinaría adquisiciones, almacenamiento y exclusión. Un comparador independiente de GTK y USB recorrería fuentes de solo lectura y produciría hashes, rangos y recuentos. Vista e informe consumirían el mismo resultado. El adaptador de MiniPro conservaría el análisis de errores. No se fija una API, una clase, un nuevo proceso ni un formato de almacenamiento interno. D7 y D8 requieren aprobación antes de alterar componentes comunes.

## 3. Requisitos funcionales y aceptación

Todos los criterios describen pruebas futuras. Los valores propuestos no son resultados medidos.

| ID | Requisito | Criterio observable |
|---|---|---|
| RF-001 | Importar dos BIN locales independientes, sin programador | Sin CLI disponible, abrir A y B con rutas que incluyan espacios y tildes. Mostrar ambos nombres y tamaños exactos. Rechazar directorio o archivo ilegible con causa, conservando el otro lado. |
| RF-002 | Proteger los originales y el búfer de programación | Antes y después de importar, comparar, cancelar y exportar, contenido, longitud y fecha de modificación de A y B sin cambios. Cero cambios en búfer activo, procedencia y análisis MAME. Rechazar destinos que sean alias de una entrada, incluidos enlaces duros y simbólicos. |
| RF-003 | Configurar una serie de N lecturas (D1) | Con rango candidato 2–10, aceptar 2, 3 y 10. Rechazar vacío, 1, 11 y fracciones antes de invocar hardware. Mostrar N y chip antes de iniciar. |
| RF-004 | Adquirir secuencialmente con parámetros estables | Para N=3 observar tres invocaciones de lectura no solapadas, mismo dispositivo, programador identificado cuando sea posible, opciones, InfoIC y algoritmos. Cambio detectable de identidad o recurso detiene la serie. Un fallo de ID no se omite automáticamente. |
| RF-005 | Conservar cada adquisición original (D4) | Para tres muestras, incluso idénticas, obtener tres BIN diferenciados por sesión y ordinal, recuperables tras cerrar la aplicación. Confirmar persistencia antes de iniciar la siguiente. Ante colisión o falta de espacio no sobrescribir ni continuar. Identificar bytes parciales recuperables y excluirlos del conjunto válido. |
| RF-006 | Calcular SHA-256 sobre cada flujo completo | Por cada entrada válida producir 64 dígitos hexadecimales coincidentes con sha256sum independiente. Para los tres bytes ASCII abc exigir ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad. No transformar saltos de línea ni añadir cabeceras. |
| RF-007 | Comparar todos los bytes, también cuando coincidan los hashes | Con tamaños iguales verificar todo el intervalo. Con diferencia al principio y al final informar ambas. En prueba con proveedor de digest simulado constante, dos contenidos distintos siguen dando diferencias. Una contradicción interna impide declarar consistencia. |
| RF-008 | Tratar tamaños desiguales y vacíos (D2) | Propuesta: dos BIN vacíos dan cero diferencias y aviso «sin datos». Vacío frente a 3 bytes da tres ausencias. Para longitudes 2 y 5 con prefijo común, D=3, offsets 2–4. Invertir entradas solo intercambia lados. Una adquisición vacía no es una lectura válida. |
| RF-009 | Identificar offsets, valores y bloques consecutivos | Para diferencias en 0, 15, 16, 17 y 31 obtener D=5 y tres bloques [0,0], [15,17], [31,31]. Mostrar el valor exacto de cada lado o ausencia. Sin truncamiento a 32 bits dentro del rango admitido. |
| RF-010 | Comparar automáticamente la serie (D3) | Para N válidas, sin acción adicional, detectar toda posición variable y las muestras que difieren de la referencia. Con A=B≠C señalar C respecto de A sin atribuir culpabilidad. Con A≠B=C identificar también que B y C coinciden entre sí si se selecciona esa pareja. |
| RF-011 | Diferenciar consistencia, anomalía y evidencia insuficiente | Para N/N válidas iguales indicar consistencia entre adquisiciones y advertencia de alcance. Para cualquier discrepancia indicar posición variable. Para 2/3 tras error nunca indicar éxito global. Si falta longitud fiable mostrar «longitud sin verificar». Si se conoce y no coincide, marcar inválida. |
| RF-012 | Visualizar dos vistas hexadecimales sincronizadas | Seleccionar cualquier pareja disponible. En desplazamiento, salto y redimensionado, las primeras filas visibles comparten offset. Mostrar 16 posiciones por fila en propuesta inicial, con huecos solo fuera de datos. |
| RF-013 | Resaltar diferencias accesibles | Para todas las posiciones de RF-009 marcar ambos lados, incluido el ausente. Ningún byte igual marcado. Al desactivar color debe distinguirse el estado con marcador o texto accesible. |
| RF-014 | Navegar entre diferencias y bloques | Con RF-009 recorrer hacia delante 0,15,16,17,31 y hacia atrás el orden inverso. En modo bloque, saltar a 0,15,31. Mostrar posición actual y total. Sin diferencias, controles inactivos. |
| RF-015 | Exportar resultados reproducibles (D5) | Reabrir informe sin GTK. Verificar versión de esquema, estado, tamaños, SHA-256, ordinales, configuración disponible, referencia, recuentos, intervalos y errores. Reconstruir todos los offsets desde rangos sin pérdida. Fallo de escritura no deja informe final aparentemente válido ni altera un archivo existente. |
| RF-016 | Mostrar avance y permitir cancelación segura (D6) | Mostrar fase y ordinal i/N. Tras solicitar parada no lanzar otra lectura. No publicar éxito, perder adquisiciones previas ni liberar el dispositivo con el hijo vivo. Cancelar comparación o exportación no modifica las fuentes. Repetir la solicitud es inocuo. |
| RF-017 | Gestionar desconexión, errores y datos parciales | Simular ausencia, salida no cero, error de E/S, ID incorrecto, truncamiento y desconexión en lectura 2/3. Informar fase, ordinal, causa disponible y muestras conservadas. Cero lecturas posteriores bajo política propuesta. No etiquetar cualquier error genérico como desconexión confirmada. |
| RF-018 | Evitar concurrencia incompatible y cierre inseguro (D8) | Durante una serie intentar otra lectura, actualización, escritura y detección desde la misma aplicación. Cero comandos competidores sobre el programador. Al cerrar, esperar o cancelar según D6. Tras finalizar no aceptar eventos tardíos de la sesión anterior. |
| RF-019 | Detectar pérdida de estabilidad de los datos | Sustituir, truncar o modificar una fuente durante comparación y antes de exportar. Detectar cambios observables de identidad, longitud o contenido. Bloquear resultados obsoletos y solicitar nueva comparación. No garantizar detección de alteración transitoria indetectable. |

## 4. Requisitos no funcionales y aceptación

| ID | Requisito | Verificación propuesta |
|---|---|---|
| RNF-001 | Debian 13, Python, GTK4 y Libadwaita | En Debian 13 limpio ejecutar desde fuentes y desde el .deb, con y sin CLI. En ambos formatos completar comparación y exportación. La falta de hardware impide únicamente adquirir. |
| RNF-002 | Compatibilidad de adquisición | Matriz TL866A, TL866CS, TL866II+, T48, T56 y T76. Para cada modelo reconocido probar resolución, argumentos, éxito y error simulados. Certificar por separado solo combinaciones medidas con hardware y una memoria compatible conocida, al menos dos lecturas por combinación. Marcar las demás «sin validar». |
| RNF-003 | Solo lectura en hardware | Auditar el 100 % de invocaciones originadas en el módulo en éxito, fallo y cancelación. Solo identificación, consultas necesarias y lectura. Cero escrituras, borrados, cambios de protección, actualización de firmware o ejecución de argumentos arbitrarios. Sin reutilizar acciones de escritura de la página de programación. |
| RNF-004 | Capacidad de respuesta (D9) | Durante carga, hash, comparación, adquisición simulada y exportación, temporizador GTK de 50 ms. En tres pasadas por escenario, retraso adicional p95 ≤100 ms y máximo ≤500 ms por pasada. Registrar también duración total. |
| RNF-005 | RAM y almacenamiento acotados (D9) | En el banco propuesto, incremento máximo de RSS de la aplicación ≤256 MiB frente al reposo por ejecución, incluyendo índices y vista. Medir aparte hijo y disco. Repetir con N=2 y N=10. Nunca cargar N imágenes completas en RAM. Falta de espacio detiene el trabajo explícitamente. |
| RNF-006 | Determinismo | Tres ejecuciones por muestra, dos idiomas y dos tamaños de fragmento dan iguales hashes, offsets, bloques, orden y veredicto. Comparar campos técnicos excluyendo identificadores, horas y rutas de sesión. |
| RNF-007 | Mantenibilidad y separación | Todas las pruebas del comparador binario y cálculo de hashes se ejecutan sin importar GTK ni lanzar MiniPro. Una misma salida de comparación alimenta vista e informe. Revisar dependencias y verificar igualdad entre ambos. |
| RNF-008 | Internacionalización | Todos los mensajes propios nuevos se extraen con gettext, sin traducciones españolas vacías o dudosas. msgcmp y msgfmt --check pasan. Probar auto, es, en y ausencia de catálogo. Los campos técnicos exportados no cambian de idioma. |
| RNF-009 | Regresión y cobertura | Comparar suites en base y candidato con idéntico entorno. Cero fallos nuevos u omisiones añadidas sin justificar. Cubrir apertura, programación simulada, MAME, lógica, ajustes y empaquetado. Medir líneas y ramas con Coverage.py, mínimo 90 % en ambas según norma del proyecto, informando también módulo y total separados. |
| RNF-010 | Confidencialidad y custodia (D4, D5) | Usar muestra con marcador reconocible. Cero contenido BIN en logs, transmisiones de red o informes ordinarios. Sin números de serie completos ni rutas absolutas por defecto según propuesta. Comprobar que archivos de sesión nuevos no sean legibles por otros usuarios en sistema POSIX local. |
| RNF-011 | Tolerancia a interrupciones | Interrumpir un simulador durante la tercera lectura y durante la publicación del informe. Al volver a abrir, las dos muestras confirmadas conservan hashes y orden. Ningún parcial se confunde con un resultado válido. No se promete recuperar bytes nunca recibidos o no escritos por falta de espacio. |

**Banco provisional D9.** Debian 13 x86-64, 4 núcleos lógicos, 8 GiB de RAM y SSD local. Registrar CPU, versiones, espacio, caché y carga. Probar dos BIN de 1 GiB idénticos y con cambios dispersos, más dos de 64 MiB alternando bytes distintos e iguales (33 554 432 bloques aislados). Adquisiciones simuladas de 64 MiB por muestra. Dimensionar disco para N × tamaño, temporales, índice e informe antes de iniciar. El caso alternante es costoso incluso con lectura incremental. Si no cabe el informe, fallar explícitamente y preservar el resultado. No hay promesa de rendimiento USB ni de soporte físico para esos tamaños.

## 5. Casos de uso

**CU-01 · Comparar dos BIN sin hardware.** El operador selecciona dos archivos locales. El sistema valida, obtiene tamaños y hashes y compara. El operador recorre las diferencias y exporta. Si una entrada cambia, el resultado queda invalidado. RF-001, 002, 006–009, 012–015, 019.

**CU-02 · Evaluar repetibilidad.** Con el mismo chip bajo custodia del operador, seleccionar perfil, N y destino. Validar recursos, disponibilidad y espacio estimado. Realizar una lectura, verificar su estado, conservarla y repetir. Mostrar N obtenidas sobre N solicitadas, consistencia y límites de la conclusión. RF-003–011, 016–018.

**CU-03 · Investigar una discrepancia.** Seleccionar dos adquisiciones, ir al primer bloque y alternar parejas sin nueva lectura. Consultar valores y ausencias, exportar el informe y contrastar los hashes con los BIN guardados. RF-005–015, 019.

**CU-04 · Detener o recuperar.** Ante cancelación, cierre o pérdida del programador, impedir nuevas operaciones, resolver el proceso activo, conservar muestras y marcar parciales. Comunicar qué se completó. Una nueva serie requiere acción explícita. RF-005, 011, 015–018 y RNF-011.

## 6. Matriz de pruebas de aceptación

Notación hexadecimal. Las pruebas hardware se simulan primero. Los resultados esperados presuponen las recomendaciones de la sección 9.

| Caso | Entrada o estímulo | Oráculo | Trazabilidad |
|---|---|---|---|
| PA-01 | A=B=00 7F 80 FF | SHA-256 iguales, D=0, cero bloques, navegación desactivada | RF-001, 006, 007, 014 |
| PA-02 | 00 01 02 frente a 00 FF 02 | D=1, [1,1], valores 01/FF. Repetir en primer y último byte | RF-007, 009, 013 |
| PA-03 | Cambios en 15–17 y 65 535–65 537 | D=6, dos bloques, sin cortes en fila ni fragmento. Recorrido reversible | RF-009, 012–014 |
| PA-04 | 01 02 frente a 01 FF 00 FF | D=3, [1,3], una sustitución y dos ausencias. Invertir A/B | RF-008, 009 |
| PA-05 | Vacío/vacío, vacío/00 y captura vacía con salida cero | D=0 con aviso, D=1 y captura inválida respectivamente | RF-008, 011 |
| PA-06 | Tres veces 00 FF | Tres BIN independientes, un digest común, cero posiciones variables, advertencia de alcance | RF-003–006, 010, 011 |
| PA-07 | A=00 00, B=01 00, C=01 FF | A/B=1, A/C=2, B/C=1. Dos posiciones únicas variables, sin mayoría certificada | RF-009–011, 012 |
| PA-08 | Salida no cero con stdout parcial en 2/3 y variante de 3 bytes cuando se esperan 4 | Primera válida intacta, segunda inválida, tercera no iniciada, informe incompleto | RF-005, 011, 015, 017 |
| PA-09 | Simular desconexión después de indicar 100 % y antes del fin del proceso | Sin falso éxito. Recurso ocupado hasta recoger el proceso. Nueva serie solo por petición | RF-016–018 |
| PA-10 | Cancelar durante hash, lectura 2/3, entre lecturas y exportación. Repetir con hijo que no responde | Respuesta visible según D6, ninguna lectura posterior, sin huérfano al declarar parada, destinos previos intactos | RF-002, 016–018 |
| PA-11 | Banco D9. Cambiar solo el último byte de 1 GiB | Offset 0x3FFFFFFF. Medir también caso alternante completo, RSS, disco y latencia | RF-009, 014, RNF-004–006 |
| PA-12 | Destino alias de A, disco lleno, entrada modificada y cierre durante guardado | Rechazo o fallo sin sustitución, conservando originales y resultados confirmados | RF-002, 005, 015, 019, RNF-011 |
| PA-13 | Abrir BIN sin CLI y repetir en español e inglés desde .deb | Igual resultado técnico, interfaz traducida, ningún acceso al chip por comparar archivos | RNF-001, 003, 006, 008 |
| PA-14 | Simulador por modelo, conflicto con acciones de otra página y marcador en stdout | Sin comandos simultáneos o destructivos ni muestra en logs | RNF-002, 003, 010, RF-018 |

## 7. Riesgos y dependencias

| Riesgo | Impacto | Control o condición para avanzar |
|---|---|---|
| Lecturas idénticas pero sistemáticamente incorrectas, zonas omitidas o chip cambiado sin detectar | Alto | Mostrar perfil y alcance del flujo. Custodia del operador. No atribuir validez de fábrica ni identidad física a un digest. |
| Proceso bloqueado o cancelación brusca en USB | Alto | D6. Ensayar primero con simulador. Sin garantía de seguridad de una terminación forzada sin validación específica. |
| Otra página o instancia utiliza el mismo programador | Alto | D8. Probar exclusión local. Documentar que otra aplicación externa puede no respetar la reserva. |
| Captura completa en RAM, decodificación para logs e índice patológico | Alto | D7 y D9. Medir antes de comprometer tamaños. Tratar exposición de logs antes de usar muestras sensibles. |
| Error de archivo, alias de ruta o disco lleno | Alto | Creación exclusiva, estados parciales, comprobación del contenido guardado y publicación final solo tras confirmar el éxito. |
| Variaciones del dialecto, algoritmos o traducción de stderr | Medio | Mantener separada la traducción de interfaz. Registrar versión y recursos, probar con capturas representativas por dispositivo. |

**Dependencias disponibles en el diseño actual.** El paquete raíz declara Python ≥3.9, python3-gi ≥3.42, GTK ≥4.10, Libadwaita ≥1.5 y libarchive-tools. La extracción de paquetes de fabricante corresponde al flujo existente. GNU gettext se usa para compilación y pruebas. Para comparación local bastarían en principio biblioteca estándar de Python, incluido hashlib, y la interfaz existente. No se propone instalar nada.

**Para adquisición.** Ejecutable compatible de minipro, permisos USB, programador y chip compatibles, InfoIC y recursos de algoritmos cuando proceda. SQLite/MAME no son requisitos del comparador. El inventario del código no acredita compatibilidad física. La cobertura global documentada en [[08-Development/STATUS]] es inferior al umbral. Hay que volver a medir la línea base antes del desarrollo. La v0.1 no autoriza ampliar el alcance para corregir deuda heredada.

## 8. Propuesta de MVP y entregas verificables

**Recomendación sujeta a aprobación D10.** Un MVP integrado en dos hitos. El primero por sí solo no satisface la verificación mediante lecturas múltiples.

1. **A · Comparación local.** RF-001, 002, 006–009, 012–015, 019 y cancelación de tareas locales de RF-016. Validar CU-01 y PA-01–05, 11–13 en lo aplicable. Sin dependencia del ejecutable ni del dispositivo. Acota el riesgo antes de cambiar el transporte.
2. **B · Adquisición verificable.** Incorporar RF-003–005, 010, 011, 016–018 y reutilizar el núcleo de A. Cumplir CU-02–04, resto de PA y todos los RNF aplicables. No dar por aceptado el conjunto hasta verificar aislamiento, conservación, cancelación y matriz de compatibilidad acordada.

Fuera de esta recomendación inicial quedan alineación por inserciones, formatos HEX/S-record, generación de una imagen por consenso, reintentos desatendidos y formatos adicionales de informe. Incluirlos exigiría aprobación. La incertidumbre principal para estimar esfuerzo es el control del proceso y la validación real por modelo.

## 9. Decisiones pendientes del propietario

Las preferencias técnicas siguientes no constituyen requisitos aprobados.

| ID | Opciones y contrapartidas | Recomendación técnica |
|---|---|---|
| D1 · Cantidad y errores | 2 reduce tiempo pero no permite observar una tercera muestra. 3 aporta otra observación con mayor coste. Sin máximo aumenta riesgo de agotar disco. Reintentar automáticamente puede ocultar fallos intermitentes. | Proponer 3, admitir 2–10, detener al primer error de adquisición y conservarlo. Continuar ante diferencias entre muestras válidas para completar la serie. |
| D2 · Direcciones y vacíos | Offset de archivo es reproducible. Alineación por contenido facilita estudiar inserciones pero altera la correspondencia física. Rechazar vacíos evita ambigüedad y limita diagnóstico. | Comparar por offset desde cero, admitir BIN vacíos con aviso y rechazar capturas vacías. Si la longitud esperada se desconoce, permitir comparación con aviso explícito. |
| D3 · Referencia | Primera contra las demás requiere N−1 comparaciones. Todas las parejas requieren N(N−1)/2 y aportan más detalle. Consenso puede ocultar errores correlacionados. | Primera como referencia de presentación, unión de posiciones variables y cualquier pareja bajo demanda. Sin generar firmware corregido. |
| D4 · Custodia | Directorio elegido da control y exige prever permisos. Almacén automático simplifica inicio pero puede retener datos sensibles inadvertidamente. Descartar parciales elimina evidencia. | Directorio local elegido antes de adquirir, sesión privada, ordinales inmutables para el módulo y parciales identificados. Sin limpieza automática. Confirmar política de retención. |
| D5 · Informe | JSON admite metadatos y rangos sin pérdida. CSV facilita hojas de cálculo pero fragmenta sesiones. HTML facilita lectura con mayor volumen y complejidad. | JSON versionado con rangos inclusivos, hashes, estado, versión de herramienta y parámetros disponibles. Omitir valores BIN, rutas y serie completa. Permitir informe incompleto rotulado. |
| D6 · Cancelación | Parar entre lecturas minimiza riesgo USB y puede tardar. Interrumpir el hijo reduce espera pero requiere validar recuperación. Un temporizador fijo confunde lecturas lentas con bloqueo. | Acusar solicitud en ≤500 ms, impedir trabajo nuevo y detener tareas locales en ≤2 s en banco D9. En hardware esperar cierre de lectura activa y conservarla si finaliza válida. Sin plazo garantizado ni terminación forzada para un hijo bloqueado. Aprobar si basta o exigir interrupción validada antes del MVP. |
| D7 · Transporte | Usar read actual por turno evita cambios comunes, pero no acota el pico por muestra, no conserva parciales en error y registra salida. Extender transporte incremental aumenta superficie de regresión. | Evaluar salida incremental con destino privado, control de proceso y diagnóstico acotado, manteniendo contrato existente. Requiere autorización de arquitectura y tratamiento separado del registro común. |
| D8 · Integración y exclusión | Pestaña interna aprovecha la navegación. Ventana separada permite más espacio, pero complica coordinación. Reserva solo en la página no protege de operaciones simultáneas. | Página integrada con sesión independiente y exclusión común dentro de la aplicación. Evaluar reserva cooperativa entre instancias si forma parte del alcance. |
| D9 · Escala y recursos | Índice completo en RAM agiliza saltos pero crece con bloques. Índice en disco o por ventanas reduce RAM con más E/S. Límites menores simplifican la primera entrega. | Aprobar el banco de la sección 4 como objetivo provisional, medir el peor caso y revisar límites antes de comprometerlos. No truncar diferencias en silencio. |
| D10 · Alcance y validación | Entrega solo local temprana reduce riesgo pero deja pendiente la adquisición. MVP conjunto permite el flujo completo y exige matriz de hardware disponible. | Dos hitos y aceptación conjunta. Confirmar modelos, chips y regiones disponibles para ensayo físico, además de simulación para los seis modelos. |

## 10. Control documental y siguiente paso

TASK-CODEX-583082c1-a546-40c5-909d-695919658fd9. Autor CODEX /root. Estado de requisitos **propuesto**, revisión cruzada **REVIEW_PENDING**. Sin decisiones aprobadas ni ADR de implementación. Evidencia de esta fase: inspección de fuentes, paquete, pruebas y documentación de la base citada. Solo cambia documentación. No se ejecutaron operaciones de hardware, pruebas funcionales ni mediciones de rendimiento o cobertura en esta fase.

Próximo paso: revisar D1–D10, especialmente D4, D6, D7 y D8. Registrar los acuerdos y actualizar los criterios antes de autorizar cambios de código. La revisión de CLAUDE queda pendiente sobre la versión concreta del documento.
