#!/bin/sh
# Enciende el panel (o le cambia la contraseña) en la VM y muestra una sola vez con qué entrar.
# Correr como root. Si fbmcp no arranca, deja la configuración como estaba.
set -eu

base=${FBMCP_BASE:-/opt/fbmcp}
cd "$base"
[ -f .env ] && [ -d panel ] || { echo "Falta actualizar primero: corré deploy/actualizar.sh." >&2; exit 1; }

host=$(sed -n 's/^PUBLIC_HOST=//p' .env | tail -n 1 | tr -d "\"' \r")
[ -n "$host" ] || { echo "Falta PUBLIC_HOST en .env. No se cambió nada." >&2; exit 1; }

clave=$(venv/bin/python -c 'import secrets; print(secrets.token_hex(6))')
hash=$(CLAVE=$clave venv/bin/python -c 'import os; from panel.acceso import crear_hash; print(crear_hash(os.environ["CLAVE"]))')
[ -n "$clave" ] && [ -n "$hash" ]

antes=$(mktemp "$base/.env.XXXXXX")
trap 'rm -f "$antes"' EXIT
cp -p .env "$antes"
sed -i '/^PANEL_USUARIO=/d; /^PANEL_CLAVE_HASH=/d; /^PANEL_PUBLICAR=/d' .env
printf '\nPANEL_USUARIO=mario\nPANEL_CLAVE_HASH=%s\nPANEL_PUBLICAR=1\n' "$hash" >> .env

listo() {
    for intento in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
        sleep 1
        if systemctl is-active --quiet fbmcp &&
           curl --max-time 2 -fsS -o /dev/null http://127.0.0.1:8000/panel/entrar 2>/dev/null; then
            return 0
        fi
    done
    return 1
}

if systemctl restart fbmcp && listo; then
    printf '\nPANEL LISTO\nEntrar:     https://%s/panel\nUsuario:    mario\nContrasena: %s\n' "$host" "$clave"
else
    cp -p "$antes" .env
    systemctl restart fbmcp
    echo "El panel no arrancó. Quedó todo como estaba." >&2
    exit 1
fi
