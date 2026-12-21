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

   La primera vez arma `textos.db` (resúmenes e índice de texto completo). Por ahora no tiene
   autenticación: no usar `--host 0.0.0.0` en una red compartida.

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

Las bases (`conicet.db`, `catalogo.db`, `textos.db`) y las listas descargadas no se suben al
repositorio: se generan con los comandos de arriba. `catalogo.db` guarda la verificación hecha a
mano; conviene respaldarla aparte.
