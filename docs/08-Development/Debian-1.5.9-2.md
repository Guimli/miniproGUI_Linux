## Visual Minipro en español para Debian 13

- Interfaz en español e inglés con detección automática y selector en **Ajustes → Idioma**.
- Comparación de dos archivos BIN o de 2 a 10 lecturas consecutivas con SHA-256, vista hexadecimal sincronizada, navegación por diferencias y exportación JSON.
- Conservación de originales por sesión. La coincidencia entre lecturas indica repetibilidad y no certifica el firmware.

Descargue los dos archivos adjuntos en la misma carpeta. Compruebe la suma antes de instalar.

```bash
sha256sum --check visual-minipro_1.5.9-2_all.deb.sha256
sudo apt install ./visual-minipro_1.5.9-2_all.deb
```

SHA-256 del paquete: `d594d24f8b2826873610a411adcd435259ff42bc5cc759420360fabdf1be3403`.

El comparador de archivos funciona sin programador. Para acceder al hardware se necesita minipro por separado. La base MAME y los algoritmos de Xgpro no se incluyen. Para guardar lecturas e informes utilice un sistema de archivos local compatible con enlaces duros.

### Verificación de la entrega

CODEX · 28 de diciembre de 2026 · base `a90289d` · etiqueta prevista `v1.5.9-2`. Se actualizan el README en español y los metadatos de empaquetado. Sin cambios en el código Python.

En Debian 13 se construyó con `DEB_REVISION=2 ./build-deb.sh`, se extrajo con `dpkg-deb -x` y se comprobaron el catálogo, el README, la comparación de BIN y el informe JSON. Con GTK Broadway y Coverage.py 7.18.1, `python3 -m coverage run --branch --source=visualminipro -m unittest discover -s tests` registró 119 pruebas superadas y 7 omitidas por falta de la base MAME. Cobertura global del 96,82 % de líneas y 92,57 % de ramas.

El comparador se probó con programadores simulados. Quedan pendientes las pruebas físicas, una instalación limpia, lintian y la revisión cruzada de los cambios de documentación y empaquetado (REVIEW_PENDING).
