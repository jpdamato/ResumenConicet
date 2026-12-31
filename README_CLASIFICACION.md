# Clasificación de los artículos por su aplicabilidad

Cada artículo del repositorio con un resumen suficiente tiene, según ese resumen, un nivel de
**aplicabilidad** de 1 (teórico) a 5 (en uso, aplicación comercial o similar).

El nivel lo asigna un modelo de lenguaje que corre en una computadora propia (XLM-RoBERTa), ajustado con
una muestra chica de ejemplos. **Las etiquetas de los ejemplos las puso Claude, un modelo de IA, no
especialistas de cada disciplina.** Sirve para mirar conjuntos (áreas, años, instituciones) y para
ordenar una búsqueda; no para juzgar un artículo ni a su autor. Un nivel bajo no es una crítica: describe
el tipo de trabajo, no su calidad ni su importancia.

## Criterios

| Nivel | Nombre | Qué significa |
|---|---|---|
| 1 | Teórico | Modelos, demostraciones, ensayo o discusión conceptual |
| 2 | Básico | Mide, describe o interpreta datos o casos, sin una aplicación concreta a la vista |
| 3 | Potencial | Sugiere una aplicación concreta, pero no la desarrolla ni la prueba |
| 4 | Probado en laboratorio | Desarrolla o prueba la solución en laboratorio, simulación o prototipo |
| 5 | En condiciones reales | La prueba en condiciones reales o ya está en uso: ensayo clínico, campo, planta, producto comercial, política implementada |

Cómo se resolvieron los casos en el límite:

- **Una utilidad genérica no cuenta.** «Aporta a las políticas de salud» o «es relevante para el agro»,
  sin decir qué se haría, es nivel 2.
- **Cuenta lo que se prueba, no si salió bien.** Un ensayo clínico con resultado negativo es nivel 5.
- **En laboratorio, en animales o en simulación** es 4 si lo que se prueba es la solución misma. Si solo
  se la propone como candidata, es 3.
- **Un cálculo o una simulación** sin experimento ni aplicación nombrada es 1.
- **Diagnosticar un problema** sin evaluar una solución es 2.

Solo se lee el título, las palabras clave y el resumen. Si la aplicación aparece únicamente en el texto
completo, no se detecta. Tampoco se verifica si algo llegó de verdad al mercado: cuenta lo que el resumen
dice.

## Datos

| Conjunto | Artículos | Para qué |
|---|---|---|
| Artículos con texto (`textos.db`, de los metadatos de CONICET Digital) | 236.777 | Base completa |
| Con un resumen de más de 200 caracteres | 235.239 | Los que se clasifican |
| Muestra etiquetada (`etiquetas.db`, tabla `aplicabilidad`) | 288 | Entrenar y medir |
| · elegidos al azar | 98 | Representan a la base |
| · elegidos entre los que tienen palabras de trabajo aplicado | 190 | Que haya suficientes ejemplos de los niveles altos |

Los 1.538 artículos sin resumen o con uno muy corto quedan «sin clasificar», que no es lo mismo que
nivel 1.

| Nivel | Al azar | Con palabras de trabajo aplicado | Total |
|---|---|---|---|
| 1 | 22 | 12 | 34 |
| 2 | 54 | 76 | 130 |
| 3 | 8 | 17 | 25 |
| 4 | 10 | 50 | 60 |
| 5 | 4 | 35 | 39 |

De los 288, 146 vienen de una primera muestra de 150 y 142 se agregaron para tener más ejemplos de nivel 5.
Unos 80 de los agregados se etiquetaron con el título y el comienzo y el final del resumen, no con el
resumen entero.

**Etiquetas a mano.** Una persona clasificó 43 artículos de la primera muestra, en cuatro categorías, y
salteó 107 por ser ajenos a su especialidad. Son pocos y de una escala anterior: no se usaron para entrenar
ni alcanzan para validar los cinco niveles.

Las bases no están en el repositorio de código. Las etiquetas no se pueden regenerar.

## Modelo

- **Base:** [`FacebookAI/xlm-roberta-base`](https://huggingface.co/FacebookAI/xlm-roberta-base), multilingüe
  y de licencia MIT. Se eligió porque los resúmenes están en español y en inglés, y porque entra en
  una placa de 8 GB.
- **Entrada:** título, palabras clave y resumen, hasta 512 *tokens*; lo que excede se corta.
- **Ajuste:** 12 épocas, lotes de 8, tasa de aprendizaje 2e-5 (AdamW), con más peso para los niveles menos
  frecuentes. Estos valores no se ajustaron mirando los resultados.
- **Modelo final:** entrenado con los 288 ejemplos; se guarda como `xlmr-aplicabilidad-1`.

## Cuánto acierta

Validación cruzada en 5 partes: cada artículo lo predice un modelo que no lo vio.

| Método | Nivel exacto | A un nivel o menos | F1 macro | Kappa cuadrático |
|---|---|---|---|---|
| Responder siempre lo más común (2) | 45 % (40–51) | 66 % | 0,12 | 0 |
| Regresión logística sobre palabras | 62 % (57–68) | 83 % | 0,45 | 0,55 |
| **XLM-RoBERTa** | **73 % (68–78)** | **91 %** | **0,63** | **0,75** |

Entre paréntesis, el intervalo de 95 %. En los 98 elegidos al azar, que son los que se parecen a la base
completa, acierta el nivel exacto en el 76 %; responder siempre «2» daría 55 %.

Por nivel, en los 288:

| Nivel | Ejemplos | Reconocidos | Marcados con ese nivel | De esos, bien |
|---|---|---|---|---|
| 1 | 34 | 26 | 31 | 26 |
| 2 | 130 | 109 | 135 | 109 |
| **3** | **25** | **3** | **13** | **3** |
| 4 | 60 | 44 | 66 | 44 |
| 5 | 39 | 28 | 43 | 28 |

- **El nivel 3 casi no lo reconoce:** suele poner esos artículos en 2 o en 4. Un «3» no es confiable, y el
  total de nivel 3 tampoco.
- **Entre los elegidos al azar, de 18 marcados «3 a 5» lo eran 12, y se le pasaron 10 de 22.** Los niveles
  altos son pocos en la base, así que ahí se equivoca más de lo que sugiere la tabla.
- **El nivel 5 está inflado.** Después de clasificar la base, Claude leyó 40 artículos al azar entre los
  marcados con 5 (título y resumen, los largos recortados en el medio): 13 lo eran claramente, 5 eran
  discutibles y 22 no. Es decir, entre 3 y 5 de cada 10, menos que en la tabla. El error típico es tomar
  el tema por la aplicación: estudios de pacientes, de docentes o de servicios de salud que solo describen.
  Quien leyó sabía qué nivel había puesto el modelo, así que es una revisión, no una medición a ciegas.

## Resultado en toda la base

| Nivel | Artículos | Parte |
|---|---|---|
| 1 Teórico | 37.914 | 16,1 % |
| 2 Básico | 140.051 | 59,5 % |
| 3 Potencial | 17.447 | 7,4 % |
| 4 Probado en laboratorio | 31.078 | 13,2 % |
| 5 En condiciones reales | 8.749 | 3,7 % |
| **Clasificados** | **235.239** | **100 %** |

Son los niveles que puso el modelo, con los errores de arriba: no hay que leerlos como cuántos artículos de
cada nivel hay de verdad, sobre todo en el 3 y el 5.

## Límites

- Mide el parecido con el criterio de Claude, no una verdad establecida por especialistas.
- 288 ejemplos son pocos para todas las disciplinas; no se midió el acierto por área, así que comparar
  áreas entre sí pide cautela.
- La probabilidad que se guarda con cada nivel no es una medida probada de cuán confiable es, y el sitio
  no la muestra.
- Lo que más mejoraría el resultado son etiquetas de especialistas en cada área.

## Dónde está y cómo se rehace

En `catalogo.db`, tabla `articulos_clasificacion`, con `tarea = 'aplicabilidad'`: `uuid` del artículo,
`clase` (el nivel), `probabilidad` y `modelo`. Las filas con `tarea = 'uso'` son de una versión anterior,
de dos clases y parcial; el sitio ya no las usa.

```sql
SELECT clase, COUNT(*) FROM articulos_clasificacion WHERE tarea = 'aplicabilidad' GROUP BY clase;
```

El entrenamiento y el procesamiento piden una placa NVIDIA y un entorno aparte; exportar e importar, no.

```
python -m venv E:\modelos-conicet\venv
E:\modelos-conicet\venv\Scripts\pip install --only-binary :all: torch==2.9.1+cu128 transformers==5.20.2 numpy==2.2.6 scikit-learn==1.7.2 --extra-index-url https://download.pytorch.org/whl/cu128
set HF_HOME=E:\modelos-conicet\hf

E:\modelos-conicet\venv\Scripts\python train_xlmr.py --tarea aplicabilidad         # mide el acierto
E:\modelos-conicet\venv\Scripts\python classify.py entrenar --tarea aplicabilidad  # modelo final
E:\modelos-conicet\venv\Scripts\python classify.py procesar --tarea aplicabilidad  # se puede cortar y retomar
python classify.py estado
python classify.py exportar aplicabilidad.json.gz --tarea aplicabilidad            # para llevarla al sitio
python classify.py --catalog /data/catalogo.db importar aplicabilidad.json.gz      # en el servidor
```
