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
| `universities.py` | Universidad de cada autor, según la afiliación de sus publicaciones |
| `journals.py` | Revistas, índices, verificación manual y categorías (`catalogo.db`) |
| `index_lists.py` | Listas públicas de índices y páginas web de revistas |
| `catalog_page.py` | Página `/revistas` |
| `site_style.py` | Colores, tipografía, controles y barra de navegación comunes a todas las páginas |
| `texts.py` | Resúmenes y búsqueda de términos (`textos.db`) |
| `bicyt.py` | Producción declarada en BICyT, para compararla con el repositorio |
| `auth.py` | Usuarios, contraseñas cifradas y sesiones (`python auth.py superadmin <usuario>`) |
| `users_page.py` | Páginas `/login` y `/usuarios` |
| `profiles.py` | Estrellas de investigación de cada autor CONICET |
| `transfer.py` | Estrellas de transferencia, según el resumen de la ficha BICyT |
| `bicyt_masivo.py` | Descarga en tandas los resúmenes de las fichas de BICyT |
| `labeling.py` | Muestra y página local para clasificar artículos a mano, de teórico a aplicable (`etiquetas.db`, hecha a mano: respaldarla) |
| `train_xlmr.py` | Entrena XLM-RoBERTa con esas etiquetas y mide cuánto acierta |
| `classify.py` | Clasifica todos los artículos con ese modelo (`catalogo.db`, tabla `articulos_clasificacion`) |
| `slim_database.py` | Copia reducida de `conicet.db` para desplegar |
| `datos.py` | Empaqueta los datos y los descarga al volumen en el primer arranque |
| `Dockerfile`, `docker-entrypoint.sh`, `railway.json` | Despliegue |

Las bases (`conicet.db`, `catalogo.db`, `textos.db`) y las listas descargadas no se suben al
repositorio: se generan con los comandos de arriba. `catalogo.db` guarda la verificación hecha a
mano; conviene respaldarla aparte.

## Usuarios y edición

La lectura es pública; para editar (índices, verificaciones, términos, ISSN, BICyT) hace falta
un usuario. Los usuarios se guardan en `usuarios.db` (aparte de `catalogo.db`, que se comparte),
con las contraseñas cifradas (PBKDF2-SHA256), nunca en claro.

- **Superadmin**: edita y gestiona usuarios en la página `/usuarios`: los crea, les restablece la
  contraseña, los desactiva o los borra.
- **Editor**: edita.

Cada usuario nuevo recibe una contraseña temporal, que el superadmin ve una sola vez y le pasa por
un canal privado. En su primer ingreso (`/login`) tiene que elegir su propia contraseña. Lo mismo
pasa cuando el superadmin le restablece la contraseña. Cualquiera puede cambiar la suya en `/usuarios`.

El primer superadmin se crea de una de estas dos formas:

```
python auth.py superadmin juan            # en tu máquina: pide la contraseña
python auth.py hash                       # imprime el hash para la variable SUPERADMIN
```

| Variable | Ejemplo | Qué hace |
|---|---|---|
| `SUPERADMIN` | `juan:pbkdf2_sha256$600000$...` | Crea ese superadmin si todavía no existe (con el hash, nunca la contraseña) |
| `SITIO_PRIVADO` | `1` | Todo el sitio pide usuario, no solo la edición |

Si no hay usuarios, el servidor deja editar a cualquiera solo si escucha en `127.0.0.1` (uso
local). Si escucha en la red (`--host 0.0.0.0`), queda en solo lectura. Después de 8 intentos
fallidos, un usuario (o una dirección) espera 15 minutos.

## Perfil de investigación (estrellas)

Visible solo con usuario ingresado, mientras se calibra. Cada autor con afiliación CONICET recibe
de 1 a 5 estrellas (`profiles.py`, donde están todos los parámetros):

1. Cuenta sus artículos en revistas extranjeras de los últimos 10 años, ponderados por la categoría
   de la revista: Alta 1, Media 0,6, Baja 0,3, Nula 0, sin verificar 0,3.
2. Divide por los años activos en esa ventana (mínimo 3).
3. Lo compara por percentil con los autores de su disciplina; con menos de 30, con su gran área.
4. Hasta el percentil 20: ★; 20–40: ★★; 40–60: ★★★; 60–80: ★★★★; más de 80: ★★★★★. Sin nada
   que contar, siempre ★.

Solo cuenta lo depositado en el repositorio, y un autor se reconoce por apellido e iniciales:
quien deposita poco sale más bajo, y dos homónimos se suman.

## Perfil de transferencia (estrellas)

"Transferencia tecnológica e industria": los aportes fuera de la investigación, a empresas, el Estado
u otros medios. También es visible solo con usuario ingresado. Sale del **resumen** que el investigador
escribió en su ficha de BICyT, así que solo se califican los autores con la ficha cargada: en tandas
con `bicyt_masivo.py` o a mano («Comparación con BICyT», en la ficha del autor, que tiene prioridad);
los demás figuran con «—». `transfer.py` busca en ese texto:

| Evidencia | Puntos |
|---|---|
| Patentes, licencias o empresas creadas | 3 |
| Servicios (STAN), consultorías o asesoramiento | 2 |
| Transferencia o vinculación tecnológica, convenios | 2 |
| Trabajo con empresas, Estado o productores | 1 |
| Desarrollo de productos o aplicación industrial | 1 |

Cada tipo suma una sola vez: 0 puntos ★; 1 ★★; 2–3 ★★★; 4–5 ★★★★; 6 o más ★★★★★. La ficha del autor
muestra las frases que dieron cada punto. Mide lo que el autor declara, sin verificarlo, y es una
escala absoluta: no se compara con otros autores, como sí hace la de investigación.

Las fichas cargadas antes de esta versión no tienen guardado el resumen: hay que tocar «Actualizar».

### Cargar las fichas en tandas

```
python bicyt_masivo.py directorio            # personas de BICyT, cruzadas con los autores (2-3 min)
python bicyt_masivo.py cargar --limite 200   # baja las siguientes 200; repetir para seguir
python bicyt_masivo.py estado
python bicyt_masivo.py revisar dudosos.csv   # los que no se asignaron por dudas
python bicyt_masivo.py exportar fichas.json.gz                             # para llevarlas al sitio
python bicyt_masivo.py --catalog /data/catalogo.db importar fichas.json.gz # en el servidor
```

Baja de a una ficha, con 1,5 segundos de pausa, primero los autores con más ítems. Se puede cortar y
retomar. El cruce es por nombre: si hay homónimos o el repositorio solo tiene iniciales, no asigna a
nadie y la persona queda en `revisar`; esas fichas se cargan a mano. Guarda solo nombre, dirección de
la ficha y resumen.

## Clasificación por resumen: ¿tiene un uso concreto?

Cada artículo con un resumen suficiente queda como `con uso` o `sin uso` (`catalogo.db`, tabla
`articulos_clasificacion`), según un modelo ajustado con ejemplos que etiquetó Claude. Los criterios,
los datos, el modelo, cuánto acierta y cómo rehacerla: [README_CLASIFICACION.md](README_CLASIFICACION.md).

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
   - variables `SUPERADMIN` (y `SITIO_PRIVADO` si querés), y `DATOS_URL` con el enlace del paso 1;
   - memoria: el servidor usa ~1,5 GB.

   En el primer arranque descarga los datos al volumen, arma `textos.db` y recién entonces
   responde (5–10 minutos). En los siguientes arranques usa lo que ya está en el volumen y nunca
   pisa `catalogo.db`, que guarda lo que se edite en el sitio. Railway sirve el sitio por HTTPS.

3. **Con Docker en cualquier servidor**:

   ```
   docker build -t resumen-conicet .
   docker run -d -p 8000:8000 -v datos-conicet:/data \
       -e SUPERADMIN='juan:pbkdf2_sha256$...' -e DATOS_URL="https://..." resumen-conicet
   ```

   Ponelo detrás de un proxy con HTTPS (Caddy, nginx) para que las claves no viajen en claro.
