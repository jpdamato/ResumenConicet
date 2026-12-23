#!/bin/sh
# Fetch the data on the first start (if DATOS_URL is set), then run the server.
set -e
python datos.py preparar --dir "$DATA_DIR"
exec python server.py \
    --db "$DATA_DIR/conicet.db" \
    --catalog "$DATA_DIR/catalogo.db" \
    --texts "$DATA_DIR/textos.db" \
    --users "$DATA_DIR/usuarios.db" \
    --host 0.0.0.0 --port "${PORT:-8000}"
