# MCP de Facebook — Multiplanet

Servidor MCP propio para publicar y programar posts en la página de Facebook de
Multiplanet Tocoa desde **ChatGPT** (o cualquier cliente MCP remoto). Usa la Graph API
oficial de Meta: sin límite de posts al mes y sin pagar herramientas de terceros.

## Herramientas

Dos páginas: `tocoa` (por defecto) y `floristeria`. Las herramientas de publicar y listar aceptan `pagina`; el modelo elige `floristeria` si el usuario lo pide o el contenido es floral. Reprogramar/borrar deducen la página por el ID del post. Solo publica cuando el usuario lo pide de forma explícita.

| Herramienta | Para qué |
|---|---|
| `programar_post_con_imagenes` | Publica o programa un post con 1–10 imágenes **adjuntas en el chat de ChatGPT** (`openai/fileParams`). Sin `fecha` publica ya |
| `verificar_imagenes_chat` | Comprueba que llegaron las imágenes del chat (formato, tamaño). No publica nada |
| `publicar_video_chat` / `verificar_video_chat` | Publica o programa un post con **un video adjunto en el chat** (hasta 512 MB, límite de ChatGPT). Sin `fecha` publica ya |
| `publicar_video` | Publica o programa un video de la bandeja (hasta 1 GB) |
| `listar_imagenes` / `ver_imagen` | Fotos y videos subidos a la bandeja desde la página web (los videos no tienen vista previa) |
| `programar_post` / `publicar_ahora` | Post con texto, fotos de la bandeja o un link |
| `listar_programados` / `reprogramar` / `publicar_programado_ya` / `borrar_post` | Administrar la cola |
| `posts_recientes` / `info_pagina` | Consultas |
| `reels_recientes` / `estadisticas_reel` / `resumen_reels` | Estadísticas de Reels (solo lectura): reproducciones, alcance, tiempo visto, retención, reacciones, comentarios+compartidos y seguidores ganados. `resumen_reels` compara los últimos y ordena por fecha, reproducciones, alcance o tiempo visto |

Con el panel encendido hay siete más (ver [Panel de publicaciones](#panel-de-publicaciones)).

Páginas web del servidor: `/subir/<MCP_SECRET>` (subir fotos y videos a la bandeja), `/privacidad`
(la exige Meta para el modo Live) y `/salud`.

Límites de Meta: programar entre 10 minutos y 30 días adelante; Reels y Stories no se
pueden programar por la API. Los videos se suben como post de video normal (MP4, MOV, WEBM o
AVI; hasta 1 GB y 20 minutos), uno por post y sin mezclar con fotos; Facebook tarda unos
minutos en procesarlos. `MAX_MB_VIDEO` baja el tope si hace falta.

## Despliegue actual

- VM de Azure `vcbot` (grupo `VCBOT-RG`, Ubuntu 24.04), junto al bot de Discord.
- Código en `/opt/fbmcp`, servicio systemd `fbmcp`, Caddy hace HTTPS y proxy a `127.0.0.1:8000`.
- Configuración en `/opt/fbmcp/.env` (**nunca** en el repo): `MCP_SECRET`, `FB_PAGE_ID`,
  `FB_PAGE_TOKEN`, `FB_PAGE_ID_FLORISTERIA`, `FB_PAGE_TOKEN_FLORISTERIA` (opcionales), `FB_GRAPH_VERSION`, `PUBLIC_HOST`, `HOST`, `PORT`, `DATA_DIR`, `ZONA_HORARIA`.

### Actualizar la VM después de un push

Desde Azure Cloud Shell:

```bash
az vm run-command invoke -g VCBOT-RG -n vcbot --command-id RunShellScript \
  --scripts "curl -fsSL https://raw.githubusercontent.com/devmushidev-svg/multiplanet-fb-mcp/main/deploy/actualizar.sh | sh" \
  --query "value[0].message" -o tsv
```

`deploy/actualizar.sh` baja `server.py` y `panel/` juntos desde `main`, los prueba en modo simulado
con el venv real (con y sin panel), guarda un respaldo en `/opt/fbmcp/respaldo.*`, reinicia solo `fbmcp`
y vuelve atrás solo si no arranca. No instala dependencias nuevas; el panel no agrega ninguna.

### Instalar en una VM nueva

```bash
sudo DOMINIO=tu-dominio.cloudapp.azure.com sh deploy/instalar-vm.sh
```

Abrí los puertos 80 y 443 y ponele una etiqueta DNS a la IP pública. También hay
`Dockerfile` + `docker-compose.yml` + `Caddyfile` si preferís Docker.

## Token de Meta

1. App en developers.facebook.com con el caso de uso **"Administrar todos los aspectos de tu página"**
   y los permisos `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`
   (estadísticas de Reels) y `business_management` (necesario si la página pertenece a un portfolio comercial).
2. URL de privacidad: `https://TU_DOMINIO/privacidad`. **Pasar la app a Live**: en modo
   desarrollo los posts solo los ven quienes tienen rol en la app.
3. `python obtener_token.py` convierte el token corto del Graph API Explorer en un token de
   página que no vence (Meta igual pide reautorizar el acceso a datos cada ~90 días).

## Conectar en ChatGPT

Complementos → Agregar → **Agregar servidor MCP personalizado** → URL
`https://TU_DOMINIO/mcp/<MCP_SECRET>`, autenticación **Sin autenticación**.

**La URL lleva el secreto: quien la tenga puede publicar en la página. No la compartas.**
Si se filtra, cambiá `MCP_SECRET` en `.env` y reiniciá `fbmcp`.

## Panel de publicaciones

Claude y ChatGPT dejan borradores, una persona los aprueba en `/panel` y el servidor publica, sin IA en ese paso.

> **Esta versión solo funciona en modo simulado** (`FB_DRY_RUN=1`). En modo real el panel queda apagado y
> el resto del servidor sigue igual.

| Vista | Qué muestra |
|---|---|
| Hoy | Qué falta aprobar, qué falló, el trabajo de hoy y la última tarea terminada de cada agente |
| Borradores | Foto, texto y página. Se aprueba, corrige o rechaza |
| Calendario | Lo que tiene fecha, por mes |
| Resultados | Alcance y reacciones. Por ahora solo números de ejemplo: falta traerlos de Meta |
| Actividad | Qué hizo cada agente, cada persona y el servidor |

Arriba está **Productos**: la única fuente de precios. Se edita solo en el panel, nunca por MCP.

### Reglas

- Estados: borrador, pendiente, aprobado, publicando, publicado, fallido, desconocido y rechazado.
- La aprobación vale para la versión exacta que se vio. Corregir crea otra versión y la deja pendiente.
- Cada publicación tiene una clave única (borrador, versión y página): un doble toque no publica dos veces.
- Si Facebook no confirma, queda en **desconocido** y nunca se reintenta solo. Una persona mira la página y
  marca si salió. Un **fallido** se puede volver a intentar, con otra aprobación.
- Un precio del texto que no coincide con un producto ligado, o una oferta vencida, impide aprobar. Se revisa
  otra vez justo antes de publicar. Ante la duda se marca (por ejemplo «antes L 500, ahora L 350»).
  **No lee precios dentro de las fotos.**
- Si el servidor estuvo apagado más de 2 horas después de la hora programada, el borrador vuelve a pendiente.

### Herramientas MCP del panel

`crear_borrador`, `crear_borrador_con_imagenes_chat` (adjuntos de ChatGPT), `corregir_borrador`, `leer_borrador`,
`listar_borradores`, `listar_productos` y `registrar_actividad`. **Ninguna aprueba.**

Las herramientas anteriores (`publicar_ahora`, `programar_post`…) siguen publicando directo cuando se les
pide: no pasan por el panel. Una foto pegada en el chat de Claude no llega al servidor: subila antes a la
bandeja o agregala desde **Corregir**.

### Trabajo diario de los agentes

En **Agentes** (arriba en el panel) se enciende el trabajo diario y se crea una dirección para cada agente. Viene
apagado. Con él encendido, el servidor crea las tareas a las 4:50 a. m. y las va pasando:

investigar → escribir (una por página) → hacer imagen → revisar → **Por aprobar** → una persona

| Agente | Lo único que puede hacer |
|---|---|
| Investigador | Leer lo ya encontrado y entregar de 0 a 3 ideas, con enlace y cita |
| Redactor | Entregar el texto y el encargo de la imagen |
| Imágenes | Entregar la imagen |
| Crítico | Decir si pasa o qué corregir |

- Cada dirección (`/agente/<código>`) muestra solo esas herramientas. **Ninguna publica, programa, borra, aprueba ni
  cambia precios.** Se puede cambiar o quitar una sin tocar las demás. En la base queda solo su huella.
- **En una tarea automática conectá solo la dirección del agente, nunca `/mcp/<MCP_SECRET>`:** esa sí publica directo.
- Cada agente llama `tomar_tarea`, trabaja y entrega. Tiene 45 minutos; si no entrega, se ofrece una vez más.
- Si nadie toma una tarea en 2 horas o el agente falla, la cadena sigue sin él y queda anotado. Sin redactor no hay
  borrador: se puede volver a intentar desde el panel.
- El crítico puede pedir hasta 2 correcciones; después la pieza llega a la persona con sus notas.
- El precio lo compara el código al entregar: si no coincide con la tabla, no se guarda.
- Si una persona corrige o rechaza el borrador mientras tanto, las tareas que faltaban se cancelan.

Para probarlo sin esperar al día siguiente: **Crear las de hoy ahora**. Falta: agentes de video y de resultados, y
avisos fuera del panel.

### Variables

| Variable | Para qué |
|---|---|
| `PANEL_USUARIO` | Usuario del panel |
| `PANEL_CLAVE_HASH` | Hash de la contraseña, generado con `python -m panel.clave`. Nunca la contraseña |
| `PANEL_DEMO` | `0` para no cargar los datos de ejemplo. Por defecto se cargan si la base está vacía |
| `PANEL_SIN_HTTPS` | `1` solo para probar en casa desde otro aparato. Se ignora si hay `PUBLIC_HOST` |

Si falta usuario o hash, el panel queda apagado. Cambiar la contraseña cierra las sesiones abiertas. Tras 5
intentos fallidos hay que esperar 15 minutos.

Los datos están en `DATA_DIR`: `panel-simulado.db` y `panel-fotos/`. Lo real usará otro archivo (`panel.db`),
para que nada aprobado en una prueba salga de verdad. Para sumar WhatsApp, agregá otra entrada al final de
`MIGRACIONES` en `panel/datos.py`; `actividad` ya puede apuntar a otros tipos de registro.

## Probar sin Facebook (Windows)

Hace falta Python 3.11 o más nuevo. En PowerShell, dentro de la carpeta del repo:

```powershell
py -m venv venv
.\venv\Scripts\python -m pip install -r requirements.txt
.\venv\Scripts\python -m panel.clave
```

El último comando pide una contraseña y muestra una línea `PANEL_CLAVE_HASH=scrypt:...`. Copiá lo que va
después del `=` y pegalo aquí:

```powershell
$env:PANEL_CLAVE_HASH = "scrypt:..."
$env:PANEL_USUARIO = "mario"
$env:MCP_SECRET = "una_clave_larga_de_al_menos_24_letras"
$env:FB_DRY_RUN = "1"
.\venv\Scripts\python server.py
```

Abrí <http://localhost:8000/panel> en Chrome o Edge. Se apaga con `Ctrl+C`. Para empezar de cero, borrá la
carpeta `data`.

**Desde el celular, en el mismo wifi:** antes de arrancar agregá `$env:PANEL_SIN_HTTPS = "1"`, buscá la IP de la
compu con `ipconfig` y abrí `http://ESA_IP:8000/panel`. Sin HTTPS la contraseña viaja sin cifrar: usá una de prueba.

En Linux o Mac es igual, con `python3 -m venv venv`, `venv/bin/python` y `export VARIABLE=valor`.

### Pruebas automáticas

```powershell
.\venv\Scripts\python -m pip install -r requirements-dev.txt
.\venv\Scripts\python -m pytest
```

`tests/herramientas_anteriores.json` guarda cómo eran las 20 herramientas antes del panel; la prueba falla si
alguna cambia. Si algún día cambiás una a propósito, actualizá también ese archivo.
