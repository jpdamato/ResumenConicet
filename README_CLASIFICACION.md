# Clasificación de los artículos: ¿tienen un uso concreto?

Cada artículo del repositorio con un resumen suficiente está clasificado, según ese resumen, en:

- **con uso**: nombra, desarrolla o prueba una aplicación concreta;
- **sin uso**: es teórico, o mide y describe sin una aplicación concreta a la vista.

La asigna un modelo de lenguaje que corre en una computadora propia (XLM-RoBERTa), ajustado con una
muestra chica de ejemplos. **Las etiquetas de los ejemplos las puso Claude, un modelo de IA, no
especialistas de cada disciplina.** Sirve para mirar conjuntos (áreas, años, instituciones) y para
ordenar una búsqueda; no para juzgar un artículo ni a su autor. «Sin uso» no es una crítica: describe
el tipo de trabajo, no su calidad ni su importancia.

## Criterios

Los ejemplos se etiquetaron en cuatro categorías, que después se agruparon en dos:

| Categoría | Qué significa | Clase |
|---|---|---|
| Teórico | Modelos, demostraciones, ensayo o discusión conceptual | sin uso |
| Básico empírico | Mide, describe o interpreta datos o casos, sin un uso concreto a la vista | sin uso |
| Potencial práctico | Sugiere un uso concreto, pero no lo desarrolla ni lo prueba | con uso |
| Aplicable | Desarrolla o prueba algo para usar: dispositivo, tratamiento, proceso, herramienta, política | con uso |

El sitio las muestra como **aplicabilidad**, en una escala de 1 (teórico) a 5 (aplicación comercial o
similar): «sin uso» es el tramo **1 a 2** y «con uso», el **3 a 5**. El modelo todavía no distingue los
niveles dentro de cada tramo.

Una quinta opción, «no se puede decidir», es para los resúmenes que no alcanzan; esos artículos no se
usaron para entrenar.

Cómo se resolvieron los casos en el límite:

- **Una utilidad genérica no cuenta.** «Aporta a las políticas de salud» o «es relevante para el agro»,
  sin decir qué se haría, es *básico*.
- **Cuenta lo que se prueba, no si salió bien.** Un ensayo clínico con resultado negativo es *aplicable*.
- **Alcanza con probarlo en laboratorio, en animales o en simulación** si lo que se prueba es la
  solución misma. Si solo se la propone como candidata, es *potencial*.
- **Validar un instrumento o una herramienta** (un test, un método de análisis) es *aplicable*.
- **Un cálculo o una simulación** sin experimento ni uso nombrado es *teórico*.
- **Diagnosticar un problema** sin evaluar una solución es *básico*.

Solo se lee el título, las palabras clave y el resumen. Si el uso aparece únicamente en el texto
completo, no se detecta.

## Datos

| Conjunto | Artículos | Para qué |
|---|---|---|
| Artículos con texto (`textos.db`, de los metadatos de CONICET Digital) | 236.777 | Base completa |
| Con un resumen de más de 200 caracteres | 235.239 | Los que se clasifican |
| Muestra etiquetada (`etiquetas.db`) | 150 | Entrenar y medir |
| · elegidos al azar | 100 | Representan a la base |
| · elegidos entre los que tienen palabras de trabajo aplicado, repartidos por área | 50 | Que haya suficientes ejemplos con uso |

Los 1.538 artículos sin resumen o con uno muy corto no tienen clasificación, que no es lo mismo que
«sin uso».

**Etiquetas de Claude (150).** Aplicable 35, potencial 15, básico 69, teórico 27, no se puede decidir 4.
Marcó 43 como dudosas, que se usaron igual. Quedan 146 para entrenar: 50 con uso y 96 sin uso.

**Etiquetas a mano (43).** Una persona clasificó 43 de los mismos artículos y salteó 107 por ser ajenos a
su especialidad: teórico 25, básico 11, potencial 7, aplicable 0. No se usaron para entrenar, solo para
comparar.

Las bases no están en el repositorio de código. La muestra se genera con `labeling.py`; las etiquetas
no se pueden regenerar.

## Modelo

- **Base:** [`FacebookAI/xlm-roberta-base`](https://huggingface.co/FacebookAI/xlm-roberta-base), multilingüe
  y de licencia MIT. Se eligió porque los resúmenes están en español y en inglés, y porque entra en
  una placa de 8 GB.
- **Entrada:** título, palabras clave y resumen, hasta 512 *tokens*; lo que excede se corta.
- **Ajuste:** 12 épocas, lotes de 8, tasa de aprendizaje 2e-5 (AdamW), con más peso para la clase menos
  frecuente. Estos valores se fijaron antes de ver los resultados.
- **Modelo final:** entrenado con los 146 ejemplos; se guarda como `xlmr-uso-1`.

## Cuánto acierta

Validación cruzada en 5 partes: cada artículo lo predice un modelo que no lo vio.

| Método | Coincidencia con las etiquetas de Claude | F1 macro |
|---|---|---|
| Responder siempre lo más común | 66 % (58–73) | 0,40 |
| Regresión logística sobre palabras | 79 % (72–86) | 0,77 |
| **XLM-RoBERTa** | **85 % (79–90)** | **0,84** |

Entre paréntesis, el intervalo de 95 %. Los de los dos últimos se superponen: la ventaja es probable, no
segura.

**En los 98 elegidos al azar**, que son los que se parecen a la base completa, coincide en el 85 %; decir
siempre «sin uso» daría 78 %. Marcó «con uso» 27 artículos, de los que 17 lo eran, y se le pasaron 5 de
22. Es decir:

- de cada 10 artículos marcados «con uso», unos 6 lo son según el criterio de arriba;
- el total de «con uso» de la base probablemente está **inflado**.

**Contra las etiquetas a mano** (40 artículos comparables) coincide en 31, el 78 %. No es un buen
respaldo: esa persona marcó tan pocos con uso (7) que responder siempre «sin uso» acertaría 33. La
persona usó una escala más exigente: solía llamar *básico* a lo que Claude llama *potencial* o
*aplicable*. Corriendo su escala un escalón, la coincidencia sube a 35 de 40, pero ese ajuste se hizo
después de ver los datos y no vale como prueba.

**Por qué dos clases y no las cuatro categorías.** Con las cuatro, la coincidencia baja al 71 % (63–78),
casi lo mismo que la regresión sobre palabras (69 %), y de los 15 artículos de *potencial práctico*
reconoce 6. No alcanza para publicarlas.

## Límites

- Mide el parecido con el criterio de Claude, no una verdad establecida por especialistas.
- 146 ejemplos son pocos para todas las disciplinas; no se midió el acierto por área, así que comparar
  áreas entre sí pide cautela.
- La probabilidad que se guarda con cada clase no indica cuán confiable es: casi siempre supera 0,98,
  también cuando el modelo se equivoca. Por eso el sitio no la muestra.
- Lo que más mejoraría el resultado son etiquetas de especialistas en cada área.

## Dónde está y cómo se rehace

En `catalogo.db`, tabla `articulos_clasificacion`, con `tarea = 'uso'`: `uuid` del artículo, `clase`,
`probabilidad` (de esa clase) y `modelo`.

```sql
SELECT clase, COUNT(*) FROM articulos_clasificacion WHERE tarea = 'uso' GROUP BY clase;
```

El entrenamiento y el procesamiento piden una placa NVIDIA y un entorno aparte; exportar e importar, no.

```
python -m venv E:\modelos-conicet\venv
E:\modelos-conicet\venv\Scripts\pip install --only-binary :all: torch==2.9.1+cu128 transformers==5.20.2 numpy==2.2.6 scikit-learn==1.7.2 --extra-index-url https://download.pytorch.org/whl/cu128
set HF_HOME=E:\modelos-conicet\hf

E:\modelos-conicet\venv\Scripts\python train_xlmr.py --tarea uso         # mide el acierto
E:\modelos-conicet\venv\Scripts\python classify.py entrenar --tarea uso  # modelo final
E:\modelos-conicet\venv\Scripts\python classify.py procesar --tarea uso  # se puede cortar y retomar
python classify.py estado
python classify.py exportar uso.json.gz --tarea uso                      # para llevarla al sitio
python classify.py --catalog /data/catalogo.db importar uso.json.gz      # en el servidor
```
