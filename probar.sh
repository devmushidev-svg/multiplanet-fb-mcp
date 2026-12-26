#!/usr/bin/env bash
# Enciende el panel completo con datos inventados, para probarlo sin tocar Facebook, WhatsApp ni el servidor.
#   bash probar.sh          (en una compu con Python 3.11 o más, o en GitHub Codespaces)
# Todo queda en data/prueba. Para empezar de cero, borrá esa carpeta.
set -euo pipefail
cd "$(dirname "$0")"
export DATA_DIR="$PWD/data/prueba" FB_DRY_RUN=1 PORT="${PORT:-8000}" PANEL_USUARIO=prueba
mkdir -p "$DATA_DIR"
[ -x venv/bin/python ] || python3 -m venv venv
echo "Preparando… (la primera vez tarda un minuto)"
venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
[ -s "$DATA_DIR/contrasena.txt" ] || venv/bin/python -c "import secrets; print('-'.join(secrets.token_hex(2) for _ in range(3)))" > "$DATA_DIR/contrasena.txt"
CLAVE=$(cat "$DATA_DIR/contrasena.txt")
PANEL_CLAVE_HASH=$(CLAVE="$CLAVE" venv/bin/python -c "import os; from panel.acceso import crear_hash; print(crear_hash(os.environ['CLAVE']))")
MCP_SECRET=$(venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))")
export PANEL_CLAVE_HASH MCP_SECRET
if [ -n "${CODESPACE_NAME:-}" ]; then
    export PUBLIC_HOST="$CODESPACE_NAME-$PORT.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
    ENLACE="https://$PUBLIC_HOST/panel"
else
    export HOST=127.0.0.1
    ENLACE="http://localhost:$PORT/panel"
fi
venv/bin/python - <<'PY'
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from panel import demo
from panel.chats import Chats
from panel.cola import Cola
from panel.datos import Almacen
from panel.pedidos import Pedidos
carpeta, tz = Path(os.environ["DATA_DIR"]), ZoneInfo("America/Tegucigalpa")
almacen = Almacen(carpeta, tz, True)
demo.cargar(almacen)
demo.cargar_dia(Cola(almacen))
demo.cargar_pedidos(Pedidos(carpeta, tz))
demo.cargar_chats(Chats(carpeta, tz))
PY
printf '\n  Abrí:        %s\n  Usuario:     prueba\n  Contraseña:  %s\n\n  Se apaga con Ctrl+C.\n\n' "$ENLACE" "$CLAVE"
exec venv/bin/python server.py > "$DATA_DIR/servidor.log" 2>&1
