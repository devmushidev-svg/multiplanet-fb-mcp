#!/bin/sh
# Actualiza server.py y panel/ desde main. Prueba lo nuevo antes de tocar nada y vuelve atrás si no arranca.
set -eu

base="${FBMCP_BASE:-/opt/fbmcp}"
paquete="${FBMCP_PAQUETE:-https://codeload.github.com/devmushidev-svg/multiplanet-fb-mcp/tar.gz/refs/heads/main}"
python="$base/venv/bin/python"
nuevo=$(mktemp -d "$base/.nuevo.XXXXXX")
sandbox=$(mktemp -d)
trap 'rm -rf "$nuevo" "$sandbox"' EXIT

# Un solo archivo con todo el repo: server.py y panel/ nunca quedan de versiones distintas.
curl -fsSL --max-time 120 "$paquete" -o "$nuevo/paquete.tar.gz"
mkdir "$nuevo/codigo"
tar -xzf "$nuevo/paquete.tar.gz" -C "$nuevo/codigo" --strip-components=1
codigo="$nuevo/codigo"
[ -s "$codigo/server.py" ] && [ -s "$codigo/panel/__init__.py" ] || {
    echo "La descarga desde GitHub está incompleta. No se cambió nada." >&2; exit 1; }

# Lo único nuevo es pypdf (contar páginas). Si no se puede instalar, lo demás funciona igual.
"$python" -c "import pypdf" 2>/dev/null || "$python" -m pip install -q --disable-pip-version-check "pypdf>=5,<8" ||
    echo "Aviso: no se instaló pypdf. La calculadora no va a contar los PDF sola." >&2

# Validar el candidato con el venv real y un entorno de prueba separado: sin panel y con panel.
for modo in sin-panel con-panel; do
    mkdir "$sandbox/$modo"
    if ! (cd "$sandbox" && env -i PATH=/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 \
        FB_DRY_RUN=1 MCP_SECRET=secreto-local-para-preflight \
        DATA_DIR="$sandbox/$modo" "$python" - "$codigo" "$modo") <<'PY'
import asyncio
import importlib.metadata
import os
import sys

codigo, modo = sys.argv[1:]
sys.path.insert(0, codigo)
if modo == "con-panel":
    from panel.acceso import crear_hash
    os.environ.update(PANEL_USUARIO="prueba", PANEL_CLAVE_HASH=crear_hash("clave-del-preflight"))
import server

assert server.__file__.startswith(codigo), server.__file__
tools = {tool.name: tool for tool in asyncio.run(server.mcp.list_tools())}
for name in ("programar_post_con_imagenes", "verificar_imagenes_chat"):
    tool = tools[name]
    assert tool.meta["openai/fileParams"] == ["imagenes"]
    assert tool.inputSchema["properties"]["imagenes"]["maxItems"] == 10
assert tools["verificar_imagenes_chat"].annotations.readOnlyHint
for name in ("publicar_video_chat", "verificar_video_chat"):
    assert tools[name].meta["openai/fileParams"] == ["video"]
assert "publicar_video" in tools
assert (server.PANEL is not None) == (modo == "con-panel")
assert ("crear_borrador" in tools) == (modo == "con-panel")
print("SDK MCP", importlib.metadata.version("mcp"), modo, "bien")
PY
    then
        echo "Falló la comprobación ($modo) con el venv de fbmcp. No se cambió nada." >&2
        exit 1
    fi
done

respaldo=$(mktemp -d "$base/respaldo.XXXXXX")
cp -p "$base/server.py" "$respaldo/"
[ ! -d "$base/panel" ] || cp -Rp "$base/panel" "$respaldo/"

poner() {  # copia server.py y panel/ (si hay) desde la carpeta $1; dentro de un `if`, set -e no aplica
    rm -rf "$base/panel" || return 1
    if [ -d "$1/panel" ]; then
        cp -R "$1/panel" "$base/panel" &&
        chown -R --reference="$respaldo/server.py" "$base/panel" || return 1
    fi
    cp "$1/server.py" "$base/.server.py.nuevo" &&
    chown --reference="$respaldo/server.py" "$base/.server.py.nuevo" &&
    chmod --reference="$respaldo/server.py" "$base/.server.py.nuevo" &&
    mv -f "$base/.server.py.nuevo" "$base/server.py"
}

salud() {
    for intento in 1 2 3 4 5 6 7 8 9 10; do
        if systemctl is-active --quiet fbmcp &&
           curl --max-time 2 -fsS http://127.0.0.1:8000/salud; then
            printf '\n'
            return 0
        fi
        sleep 1
    done
    return 1
}

if poner "$codigo" && systemctl restart fbmcp && salud; then
    echo "fbmcp activo. Respaldo: $respaldo"
else
    echo "Falló el arranque. Restaurando desde $respaldo." >&2
    poner "$respaldo"
    systemctl restart fbmcp
    salud
    exit 1
fi
