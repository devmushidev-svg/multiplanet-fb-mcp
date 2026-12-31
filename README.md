# MCP de Facebook — Multiplanet

Servidor MCP propio para publicar y programar posts en la página de Facebook de
Multiplanet Tocoa desde **ChatGPT** (o cualquier cliente MCP remoto). Usa la Graph API
oficial de Meta: sin límite de posts al mes y sin pagar herramientas de terceros.

Para entender todo el sistema en dos minutos (o pegárselo a una IA): [COMO-FUNCIONA.md](COMO-FUNCIONA.md).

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

Con el panel encendido hay siete más (ver [Panel](#panel-pedidos-y-publicaciones)).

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
y vuelve atrás solo si no arranca. Si falta
`pypdf` (cuenta páginas de PDF), intenta instalarlo; si no puede, avisa y sigue.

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

## Panel: pedidos y publicaciones

En `/panel` hay dos cosas: los **pedidos** que llegan por WhatsApp o al mostrador, y las **publicaciones** que preparan
los agentes y aprueba una persona.

> **Con Facebook de verdad (`FB_DRY_RUN=0`) el panel enciende solo los pedidos.** Con `PANEL_PUBLICAR=1` enciende también
> publicaciones, agentes y resultados: lo que una persona aprueba sale en la página. En Redes dice «Publica de verdad».

**Resultados.** Cada 3 horas (o con «Actualizar ahora») lee de Facebook las últimas 40 publicaciones de cada página, también
las que salieron desde ChatGPT: personas alcanzadas, reacciones, comentarios y compartidos. El token necesita
`pages_read_engagement` y `read_insights`; sin el segundo no llega el alcance y la pantalla lo dice. El redactor y el analista
reciben las que más y menos gente vio.

### Probarlo con datos inventados

- **Sin instalar nada:** en GitHub, elegí la rama → botón **Code** → **Codespaces** → **Create codespace**. Al terminar
  muestra la dirección, el usuario y la contraseña. Gasta horas de la cuota de Codespaces de la cuenta: apagalo al terminar.
- **En una compu con Linux o Mac:** `bash probar.sh`
- **En Windows:** los pasos de [Probar sin Facebook](#probar-sin-facebook-windows).

### Pedidos

| Pantalla | Para qué |
|---|---|
| Pedidos | En columnas: falta un dato, por hacer, haciéndose y listo. Un toque pasa cada uno al siguiente paso |
| Anotar pedido | Pregunta lo que hace falta según el trabajo: topper, impresión, globos, flores, documentos, papelería… |
| Ficha | Mensajes listos para el cliente, fotos, abonos, historial y hoja para imprimir |
| Calculadora | Cuenta las páginas de un PDF y saca el precio con las tarifas del negocio. El PDF no se guarda |
| Equipo | Un usuario para cada persona que atiende |

- **WhatsApp:** el botón abre el chat con el mensaje escrito; una persona lo manda. Leer los chats es opcional: ver [Chats de WhatsApp](#chats-de-whatsapp).
- **El equipo** ve pedidos y calculadora. No ve publicaciones, no aprueba y no cambia tarifas.
- Las fotos de un pedido se borran a los 60 días.

### Chats de WhatsApp

Los atiende el equipo: es lo primero que ve al entrar. La conexión, lo aprendido y bajar el historial son solo del dueño. Se conectan en **Ajustes → WhatsApp** con una llave de [WAIA Connect](https://waiaconnect.com) o de [Zernio](https://zernio.com)
(o las dos: un número en cada una, y cada chat se contesta por el suyo). Las dos usan la función oficial de WhatsApp Business para tener la app y una conexión a la vez (*Coexistence*). Se contesta desde
el mismo chat, con texto, fotos o documentos, hasta 24 horas después del último mensaje del cliente. **Solo sale lo que una persona escribe y manda**: ni los
agentes ni la IA tienen cómo hacerlo. Si no sale, el chat lo dice y el cliente sigue como pendiente. El envío está probado con un WAIA y un Zernio de mentira.

| Pantalla | Qué muestra |
|---|---|
| Chats | Como en WhatsApp: lo último primero y cuántos mensajes hay sin contestar. Lo que se marca completo sale de la lista hasta que el cliente escriba |
| Un chat | Textos, fotos y documentos a la vista (los PDF se ven e imprimen con [PDF.js](https://mozilla.github.io/pdf.js/), de Mozilla, licencia Apache 2.0), que se ponen al día solos, y la caja para contestar. De ahí se anota el pedido con los datos y las fotos ya puestos |
| Aprendido | Cómo trabajan (se confirma o se corrige), cuánto tardan en contestar, qué piden y las ideas |

- **Primero aprende y después propone.** Lee todo el historial y anota cómo trabajan. El servidor rechaza cualquier pedido o idea
  del agente hasta que termine y el dueño toque «Ya puede proponer». Después repasa los últimos 14 días con lo ya aprendido.
- Lo que propone el agente de **Atención** lo confirma una persona. No recibe el nombre ni el teléfono del contacto,
  y los números de 9 cifras o más van tapados. Sí ve lo que el cliente escribe, las fotos y lo que dicen los documentos.
- **Documentos:** lee PDF, Word, Excel, PowerPoint y texto (hasta 12 MB, primeras 15 páginas; al agente le llegan 3,000 letras). De un
  PDF escaneado, la primera página. Se guarda el texto, no el archivo. Las notas de voz no se escuchan.
- **Aprendido → Descargar todo el historial** da un zip con los chats y lo aprendido, sin el nombre ni el teléfono de los contactos.
  Trae conversaciones de clientes: nunca va en este repositorio.
- Los mensajes se borran al año; las fotos y el texto de los documentos, a los 90 días. En **Conexión** se puede borrar todo.
- Los avisos llegan a `/whatsapp/aviso`: responde 404 si no hay conexión y rechaza lo que no venga firmado.
- La llave queda en `chats.db`, en el servidor, y no se vuelve a mostrar. No va en variables ni en el repositorio.

### Publicaciones

| Pantalla | Qué muestra |
|---|---|
| Hoy | Qué espera una decisión, qué falló, qué sale hoy y cómo van los agentes |
| Publicaciones | Vista previa como en Facebook. Se aprueba, corrige o rechaza, una tras otra |
| Calendario | Lo que tiene fecha |
| Resultados | Alcance y reacciones que se leen de Facebook. En modo de prueba son números de ejemplo |
| Ajustes | Productos (única fuente de precios), agentes, equipo y actividad |

Al aprobar hay un minuto para **deshacer**.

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

En **Agentes** (en el menú del panel) se enciende el trabajo diario y se crea una dirección para cada agente. Viene
apagado. Con él encendido, el servidor crea las tareas a las 4:50 a. m. y las va pasando:

investigar → escribir (una por página) → hacer imagen → revisar → **Por aprobar** → una persona

| Agente | Lo único que puede hacer |
|---|---|
| Investigador | Leer lo ya encontrado y entregar de 0 a 3 ideas, con enlace y cita |
| Redactor | Entregar el texto, el encargo de la imagen y las frases del video |
| Imágenes | Entregar la imagen |
| Crítico | Decir si pasa o qué corregir |
| Video | Una vez al día, armar con Remotion el video de una de las dos páginas |
| Analista | Los lunes, proponer reglas según lo que se aprobó, corrigió o rechazó |
| Atención | Leer los chats de WhatsApp, anotar cómo trabajan y, con permiso del dueño, proponer pedidos e ideas. No contesta |

En **Agentes** está, para cada uno, el encargo listo para copiar en su tarea programada y la hora sugerida.

- Cada dirección (`/agente/<código>`) muestra solo esas herramientas. **Ninguna publica, programa, borra, aprueba ni
  cambia precios.** Se puede cambiar o quitar una sin tocar las demás. En la base queda solo su huella.
- **En una tarea automática conectá solo la dirección del agente, nunca `/mcp/<MCP_SECRET>`:** esa sí publica directo.
- Cada agente llama `tomar_tarea`, trabaja y entrega. Tiene 45 minutos; si no entrega, se ofrece una vez más.
- Si nadie toma una tarea en 2 horas o el agente falla, la cadena sigue sin él y queda anotado. Sin redactor no hay
  borrador: se puede volver a intentar desde el panel.
- El crítico puede pedir hasta 2 correcciones; después la pieza llega a la persona con sus notas.
- El precio lo compara el código al entregar: si no coincide con la tabla, no se guarda.
- Si una persona corrige o rechaza el borrador mientras tanto, las tareas que faltaban se cancelan.

Para probarlo sin esperar al día siguiente: **Crear las de hoy ahora**. Falta: resultados reales de Meta y avisos fuera
del panel.

### Video diario

`video/` arma un MP4 vertical de unos 10 segundos con la foto y las frases ya revisadas (tres plantillas, sin música) y
lo entrega como otro borrador por aprobar.

```bash
cd video && npm ci
node diario.mjs --muestra foto.jpg   # ejemplos en video/salida, sin conectarse a nada
AGENTE_VIDEO=<dirección del agente Video> node diario.mjs
```

`.github/workflows/video-diario.yml` lo corre solo cada mañana, pero únicamente desde la rama principal y si existe el
secreto `AGENTE_VIDEO` en GitHub. GitHub pausa los horarios si el repositorio pasa 60 días sin cambios.

**Licencia de Remotion:** es gratis para personas y empresas de hasta 3 empleados; con más hay que pagar la licencia
de empresa ([condiciones](https://www.remotion.dev/license)).

### Variables

| Variable | Para qué |
|---|---|
| `PANEL_USUARIO` | Usuario del panel |
| `PANEL_CLAVE_HASH` | Hash de la contraseña, generado con `python -m panel.clave`. Nunca la contraseña |
| `PANEL_PUBLICAR` | `1` para que lo aprobado en el panel salga en Facebook. Sin esto, en modo real solo hay pedidos |
| `PANEL_DEMO` | `0` para no cargar los datos de ejemplo. Por defecto se cargan si la base está vacía |
| `PANEL_SIN_HTTPS` | `1` solo para probar en casa desde otro aparato. Se ignora si hay `PUBLIC_HOST` |

Si falta usuario o hash, el panel queda apagado. Cambiar la contraseña cierra las sesiones abiertas. Tras 5
intentos fallidos hay que esperar 15 minutos.

Los datos están en `DATA_DIR`: `panel-simulado.db` y `panel-fotos/`. Lo real usa otro archivo (`panel.db`),
para que nada aprobado en una prueba salga de verdad. Los pedidos (`pedidos.db`) y los chats (`chats.db` y `chats-fotos/`)
van aparte.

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

### La pantalla de los empleados

Quien entra con cuenta del equipo (Ajustes, Equipo) ve tres partes: **Chats** (es lo primero que sale), **Pedidos** (los trabajos en columnas) y
**Trabajo**, para el cliente que llega sin escribir. En las dos se trabaja igual: a la derecha sale la hoja ya lista, con tres opciones (imprimir, sacar
imágenes de una foto o documento), y el botón naranja lleva de un paso al otro: preparar, avisarle al cliente y entregar. El precio sale de las tarifas
de la calculadora y solo cuando hay una que calza con el papel y la tinta. Al documento se le piden los cambios con palabras. La hoja de currículum llena a mano se reconoce sola, aunque la foto venga acostada. El documento se va armando por hojas: la cédula por los dos lados, el título y la foto
carnet se recortan y se suman solas, y sale todo junto para imprimir o en Word. Al imprimir, las medidas nunca
deforman ni cortan la foto. Las cuentas se prueban con `node --test tests/*.test.mjs` (pytest también las corre si hay Node).

El equipo entra sin contraseña por un enlace que siempre es el mismo (Ajustes, Equipo). Ese enlace no abre la cuenta del dueño.

**Topper**, **Documento** y leer lo que pidió usan la IA gratis de Cloudflare si el dueño la conecta en Ajustes. El panel cuenta las imágenes y se detiene
antes de pasarse de lo gratis. La búsqueda de la imagen original usa Google Cloud Vision y es opcional.

### La oficina en 3D

La oficina de **Agentes** muestra lo que está haciendo cada agente de verdad (`/panel/oficina.json`, solo lectura y solo para el
dueño). «Ver un día» es un ejemplo: no crea ni cambia nada. Sin 3D o sin JavaScript queda un dibujo fijo con los mismos enlaces.

El servidor no necesita Node: `panel/estaticos` ya trae todo hecho. Para cambiar la oficina:

```bash
cd arte && npm ci && npm run construir   # la oficina (Three.js, licencia MIT)
npm run dibujos                          # la oficina fija, los retratos y los afiches de ejemplo; necesita Playwright con Chromium
```

La letra Geist es libre (SIL OFL, en `panel/estaticos/fuentes`).

### Pruebas automáticas

```powershell
.\venv\Scripts\python -m pip install -r requirements-dev.txt
.\venv\Scripts\python -m pytest
```

`tests/herramientas_anteriores.json` guarda cómo eran las 20 herramientas antes del panel; la prueba falla si
alguna cambia. Si algún día cambiás una a propósito, actualizá también ese archivo.
