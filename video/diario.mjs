// Pregunta al panel si hay videos por hacer, los arma con Remotion y los entrega. Nunca publica: quedan por aprobar.
//
//   AGENTE_VIDEO=<la dirección que da el panel en Agentes → Video> node diario.mjs
//   node diario.mjs --muestra [foto.jpg]     un ejemplo por plantilla en salida/, sin conectarse a nada
//
// La dirección es una llave: no se imprime nunca.
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import { mkdir, mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const aqui = path.dirname(fileURLToPath(import.meta.url));
const browserExecutable = process.env.NAVEGADOR || null; // vacío: Remotion baja el suyo
let paquete;

async function armar(inputProps, salida) {
  paquete ??= bundle({ entryPoint: path.join(aqui, "src/index.jsx"), publicDir: path.join(aqui, "../panel/estaticos/fuentes") });
  const serveUrl = await paquete;
  const comun = { serveUrl, inputProps, browserExecutable, chromeMode: browserExecutable ? "chrome-for-testing" : "headless-shell" };
  const composition = await selectComposition({ ...comun, id: "Publicacion" });
  await renderMedia({ ...comun, composition, codec: "h264", crf: 21, muted: true, outputLocation: salida });
}

// Los emojis dependen de la letra que tenga la máquina: en el video van solo las palabras.
const sinEmojis = (t) => t.replace(/[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}\u{1F3FB}-\u{1F3FF}\u200d\ufe0f]/gu, "").replace(/\s+/g, " ").trim();

async function muestra() {
  const foto = process.argv[3] ? `data:image/jpeg;base64,${await readFile(process.argv[3], "base64")}` : null;
  await mkdir(path.join(aqui, "salida"), { recursive: true });
  for (const [plantilla, pagina, nombre] of [[0, "tocoa", "Multiplanet Tocoa"], [1, "floristeria", "Multiplanet Floristería"], [2, "tocoa", "Multiplanet Tocoa"]]) {
    await armar({ pagina, nombre, plantilla, foto, frases: ["¿Fiesta esta semana?", "Armamos los globos con tus colores"] },
      path.join(aqui, `salida/muestra-${plantilla}.mp4`));
  }
}

async function diario() {
  const base = (process.env.AGENTE_VIDEO ?? "").trim().replace(/\/$/, "");
  if (!base) return console.log("Falta AGENTE_VIDEO: no hay nada que hacer.");
  const u = URL.canParse(base) ? new URL(base) : null;
  if (!u || (u.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(u.hostname))) throw new Error("AGENTE_VIDEO no es una dirección https válida.");

  async function pedir(camino, opciones = {}) {
    let r;
    try {
      r = await fetch(`${base}/${camino}`, { redirect: "error", signal: AbortSignal.timeout(120_000), ...opciones });
    } catch (e) { // el mensaje original podría traer la dirección
      throw new Error(`No pude hablar con el panel (${e.cause?.code ?? e.name}).`);
    }
    if (!r.ok) throw new Error(`El panel contestó ${r.status}: ${(await r.text()).slice(0, 200)}`);
    return r;
  }

  for (let hechos = 0; hechos < 4; hechos++) {
    const r = await pedir("tomar", { method: "POST" });
    if (r.status === 204) return console.log(hechos ? "Listo, no hay más." : "Hoy no hay videos por hacer.");
    const t = await r.json();
    const carpeta = await mkdtemp(path.join(tmpdir(), "video-"));
    try {
      const jpg = Buffer.from(await (await pedir(t.fotos[0])).arrayBuffer());
      const salida = path.join(carpeta, "video.mp4");
      await armar({ pagina: t.pagina, nombre: t.nombre_pagina, plantilla: t.tarea_id, frases: t.frases.map(sinEmojis).filter(Boolean),
        foto: `data:image/jpeg;base64,${jpg.toString("base64")}` }, salida);
      const e = await pedir(`video/${t.tarea_id}`, { method: "PUT", body: await readFile(salida), headers: { "content-type": "video/mp4" } });
      console.log(`Tarea ${t.tarea_id}: ${await e.text()}`);
    } catch (e) {
      process.exitCode = 1;
      const motivo = String(e.message ?? e).split("\n")[0].replaceAll(base, "…").slice(0, 200);
      console.error(`Tarea ${t.tarea_id} falló: ${motivo}`);
      return await pedir(`fallar/${t.tarea_id}`, { method: "POST", body: `No se pudo armar el video: ${motivo}` });
    } finally {
      await rm(carpeta, { recursive: true, force: true });
    }
  }
}

await (process.argv.includes("--muestra") ? muestra() : diario());
