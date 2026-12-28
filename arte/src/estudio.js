// Estudio de fotos: dibuja un objeto, un agente o la oficina, y devuelve la imagen. Solo lo usa dibujar.mjs.
import * as T from "three";
import { agente } from "./gente.js";
import { lienzo } from "./cuarto.js";
import { barro, brillo, caja, cilindro, bola, lote, torno, aro, cono } from "./piezas.js";

const doble = brillo.clone(); doble.side = T.DoubleSide;
const r = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
r.shadowMap.enabled = true; r.shadowMap.type = T.PCFSoftShadowMap; r.toneMapping = T.NeutralToneMapping; r.toneMappingExposure = 1.08;

function escena(suave = 1) {
  const s = new T.Scene();
  s.add(new T.HemisphereLight("#fffaf2", "#ffbfa0", 2.1 * suave));
  const sol = new T.DirectionalLight("#fff1d6", 2.6); sol.position.set(4, 7, 6); sol.castShadow = true; sol.shadow.mapSize.set(2048, 2048); sol.shadow.normalBias = .03; sol.shadow.bias = -.0004; sol.shadow.radius = 6;
  Object.assign(sol.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: .1, far: 30 }); s.add(sol);
  const lado = new T.DirectionalLight("#bfe6ff", .7); lado.position.set(-6, 2, 3); s.add(lado);
  return s;
}
function foto(s, w, h, desde, mira, ancho, calidad = .9, tipo = "image/webp") {
  r.setPixelRatio(1); r.setSize(w * 2, h * 2);
  const a = w / h, c = new T.OrthographicCamera(-ancho / 2, ancho / 2, ancho / 2 / a, -ancho / 2 / a, .1, 60);
  c.position.set(...desde); c.lookAt(...mira); r.render(s, c);
  const l = document.createElement("canvas"); l.width = w; l.height = h; const x = l.getContext("2d"); x.imageSmoothingQuality = "high"; x.drawImage(r.domElement, 0, 0, w, h);
  return l.toDataURL(tipo, calidad);
}
window.retrato = (rol, animo = "libre", t = 240) => {
  const s = escena(), a = agente(rol, { sentado: false }), p = a.partes;
  if (animo === "hecho") { p.boca.scale.set(1.5, 1.5, 1); p.brazos[1].rotation.x = -2.6; p.brazos[1].rotation.z = .55; p.cabeza.rotation.z = .08; }
  if (animo === "falla") { p.boca.scale.y = -1; p.cabeza.rotation.z = -.1; }
  if (animo === "duerme") { p.ojos.scale.y = .08; p.cabeza.rotation.set(.25, 0, .14); p.boca.scale.y = .4; }
  p.cabeza.rotation.x += rol === "investigador" ? .2 : 0;
  a.rotation.y = .32; s.add(a);
  return foto(s, t, t, [0, 1.7, 8], [0.02, .8, 0], rol === "investigador" ? 2.25 : 2.2);
};
document.title = "listo";
