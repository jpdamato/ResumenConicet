# Resumen CONICET

Herramientas para auditar la producción científica depositada en el repositorio institucional
de CONICET ([CONICET Digital](https://ri.conicet.gov.ar)): descarga de los metadatos, un dashboard
por área, tipo y alcance, autores y grupos de investigación, y la clasificación de los artículos
según los índices de sus revistas.

## Instalación

Python 3.10 o posterior.

```
pip install -r requirements.txt
```

## Uso

1. **Descargar el repositorio** a `conicet.db` (SQLite). Se puede cortar y retomar; los ítems
   repetidos se reemplazan.

   ```
   python dump_database.py --year 2005-2026
   ```

2. **Levantar el servidor** y abrir http://localhost:8000

   ```
   python server.py
   ```

   - `/` dashboard: áreas, disciplinas, tipos, alcance, autores, grupos y ficha de cada uno
     (con la comparación contra la ficha pública de BICyT del autor).
   - `/revistas` artículos por categoría de revista (Alta, Media, Baja, Nula, Sin verificar,
     Vacía), revistas a verificar, índices y sus listas, términos no científicos.

   La primera vez arma `textos.db` (resúmenes e índice de texto completo). Para usarlo desde
   otras máquinas, ver «Usuarios y edición».

3. **Precargar los índices** de las revistas desde listas públicas (DOAJ, MEDLINE, SciELO,
   Wikidata para Web of Science, Scopus y Latindex). También desde la pestaña Índices.

   ```
   python index_lists.py descargar
   python index_lists.py importar archivo.csv --indice "Nombre del índice"
   python index_lists.py web          # páginas web de las revistas (OpenAlex)
   ```

## Archivos

| Archivo | Qué hace |
|---|---|
| `dump_database.py` | Descarga los metadatos del repositorio (API de DSpace) a `conicet.db` |
| `server.py` | Servidor web y API |
| `dashboard.py` | Clasificación de ítems y página del dashboard (`python dashboard.py` genera un HTML estático) |
| `people.py` | Autores y afiliaciones |
| `journals.py` | Revistas, índices, verificación manual y categorías (`catalogo.db`) |
| `index_lists.py` | Listas públicas de índices y páginas web de revistas |
| `catalog_page.py` | Página `/revistas` |
| `texts.py` | Resúmenes y búsqueda de términos (`textos.db`) |
| `bicyt.py` | Producción declarada en BICyT, para compararla con el repositorio |
| `auth.py` | Usuarios que pueden editar y sesiones |
| `slim_database.py` | Copia reducida de `conicet.db` para desplegar |
| `datos.py` | Empaqueta los datos y los descarga al volumen en el primer arranque |
| `Dockerfile`, `docker-entrypoint.sh`, `railway.json` | Despliegue |

Las bases (`conicet.db`, `catalogo.db`, `textos.db`) y las listas descargadas no se suben al
repositorio: se generan con los comandos de arriba. `catalogo.db` guarda la verificación hecha a
mano; conviene respaldarla aparte.

## Usuarios y edición

La lectura es pública; para editar (índices, verificaciones, términos, ISSN, BICyT) hace falta
un usuario. Se configuran con variables de entorno, nunca en el código:

| Variable | Ejemplo | Qué hace |
|---|---|---|
| `EDITORES` | `ana:una clave larga;juan:otra clave` | Usuarios que pueden editar (`usuario:clave`, separados por `;`) |
| `SITIO_PRIVADO` | `1` | Todo el sitio pide usuario, no solo la edición |

Se ingresa con «Ingresar para editar», arriba a la derecha. Sin `EDITORES`, el servidor deja
editar a cualquiera solo si escucha en `127.0.0.1` (uso local, como hasta ahora); si escucha en
la red (`--host 0.0.0.0`), queda en solo lectura.

## Despliegue con Docker (Railway u otro)

La imagen no lleva datos: las bases viven en un volumen montado en `/data`.

1. **Preparar los datos** en tu máquina (la base reducida pesa ~1,3 GB en vez de 3,7 GB):

   ```
   python slim_database.py conicet.db conicet_slim.db
   python datos.py empaquetar datos.tar.gz --conicet conicet_slim.db --catalogo catalogo.db
   ```

   Subí `datos.tar.gz` a algún lugar con un enlace de descarga directa (por ejemplo, un
   *release* de GitHub o un bucket con enlace privado).

2. **Railway**: nuevo proyecto desde este repositorio de GitHub (usa el `Dockerfile` y
   `railway.json`), y en el servicio:
   - un **volumen** montado en `/data` (5 GB alcanzan: base reducida + `textos.db` + catálogo);
   - variables `EDITORES` (y `SITIO_PRIVADO` si querés), y `DATOS_URL` con el enlace del paso 1;
   - memoria: el servidor usa ~1,5 GB.

   En el primer arranque descarga los datos al volumen, arma `textos.db` y recién entonces
   responde (5–10 minutos). En los siguientes arranques usa lo que ya está en el volumen y nunca
   pisa `catalogo.db`, que guarda lo que se edite en el sitio. Railway sirve el sitio por HTTPS.

3. **Con Docker en cualquier servidor**:

   ```
   docker build -t resumen-conicet .
   docker run -d -p 8000:8000 -v datos-conicet:/data \
       -e EDITORES="ana:una clave larga" -e DATOS_URL="https://..." resumen-conicet
   ```

   Ponelo detrás de un proxy con HTTPS (Caddy, nginx) para que las claves no viajen en claro.
