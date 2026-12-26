// Estudio de fotos: dibuja un objeto, un agente o la oficina, y devuelve la imagen. Solo lo usa dibujar.mjs.
import * as T from "three";
import { COSAS, forma_globo, rosa } from "./cosas.js";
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
window.cosa = (n, t = 160) => {
  const s = escena(), l = lote(); COSAS[n](l);
  const m = l.malla(doble); m.geometry.computeBoundingBox(); m.rotation.y = -.32;
  s.add(m); m.updateMatrixWorld();
  const c = new T.Box3().setFromObject(m), o = c.getCenter(new T.Vector3()), z = c.getSize(new T.Vector3());
  return foto(s, t, t, [o.x + 1.2, o.y + 3.2, o.z + 8], o.toArray(), Math.max(z.x, z.y + z.z * .36) * 1.1);
};
window.retrato = (rol, animo = "libre", t = 240) => {
  const s = escena(), a = agente(rol, { sentado: false }), p = a.partes;
  if (animo === "hecho") { p.boca.scale.set(1.5, 1.5, 1); p.brazos[1].rotation.x = -2.6; p.brazos[1].rotation.z = .55; p.cabeza.rotation.z = .08; }
  if (animo === "falla") { p.boca.scale.y = -1; p.cabeza.rotation.z = -.1; }
  if (animo === "duerme") { p.ojos.scale.y = .08; p.cabeza.rotation.set(.25, 0, .14); p.boca.scale.y = .4; }
  p.cabeza.rotation.x += rol === "investigador" ? .2 : 0;
  a.rotation.y = .32; s.add(a);
  return foto(s, t, t, [0, 1.7, 8], [0.02, .8, 0], rol === "investigador" ? 2.25 : 2.2);
};
/** Fotos de mentira para probar el panel: un ramo, unos globos y un regalo, con fondo de estudio. */
window.ejemplo = (n, t = 1200) => {
  const F = { flores: ["#ffc3d5", "#ff9dbb"], globos: ["#b4ecfb", "#6fd0ea"], regalo: ["#ffe49a", "#ffc22e"] }[n], s = escena(1.05), g = new T.Group();
  const piso = new T.Mesh(new T.PlaneGeometry(30, 30), new T.ShadowMaterial({ color: "#5a2a4a", opacity: .22 })); piso.rotation.x = -Math.PI / 2; piso.position.y = -1.1; piso.receiveShadow = true;
  s.add(piso, g); s.background = lienzo(16, 512, (x, w, h) => { const d = x.createLinearGradient(0, 0, 0, h); d.addColorStop(0, F[0]); d.addColorStop(1, F[1]); x.fillStyle = d; x.fillRect(0, 0, w, h); });
  const l = lote(), b = lote();
  if (n === "flores") {
    const tonos = [["#f04b5f", "#ff8290"], ["#ff8fb4", "#ffc6da"], ["#e8346b", "#ff7ba3"], ["#ffffff", "#fff0f4"]]; let i = 0;
    for (const [n2, rr, y] of [[1, 0, .95], [6, .42, .8], [10, .78, .5]]) for (let k = 0; k < n2; k++, i++) { const a = k / n2 * 6.283 + rr; rosa(b, [Math.cos(a) * rr, y + (i % 3) * .03, Math.sin(a) * rr], ...tonos[(i * 3 + (i >> 2)) % 4], 1.12); }
    for (let k = 0; k < 16; k++) { const a = k / 16 * 6.283; b.pon(bola(.3, 14), k % 2 ? "#2f9e63" : "#55c07c", [Math.cos(a) * .98, .28 + (k % 3) * .06, Math.sin(a) * .98], [Math.sin(a) * 1.1, 0, -Math.cos(a) * 1.1], [.45, 1.15, .2]); }
    l.pon(torno([[.18, -1.1], [.26, -.62], [1.02, .3], [.94, .3], [.2, -.55], [.12, -1.1]], 11), "#fff6e6").pon(torno([[.3, -1.1], [.33, -.74], [1.12, .12], [1.04, .12], [.26, -.7], [.24, -1.1]], 9), "#ffe3bd", [0, 0, 0], [0, .3, 0]);
    b.pon(torno([[.3, -.72], [.36, -.62], [.34, -.5]], 24), "#e8346b"); for (const d of [-1, 1]) b.pon(aro(.22, .07, 6.3, 24), "#e8346b", [d * .22, -.55, .42], [0, 0, d * .5], [1, .8, 1.4]).pon(caja(.12, .6, .04, .02), "#e8346b", [d * .14, -.9, .46], [-.1, 0, d * .22]); b.pon(bola(.11, 16), "#e8346b", [0, -.58, .46]);
  } else if (n === "globos") {
    const k = ["#ff6f61", "#ffc22e", "#ffffff", "#ff8fb4", "#4f8df5"], forma = forma_globo();
    [[-.95, 1.0, -.2, 0], [0, 1.35, -.3, 1], [.95, 1.05, -.2, 4], [-.5, .45, .35, 3], [.5, .5, .4, 2]].forEach(([x, y, z, c]) => { b.pon(forma, k[c], [x, y, z], [0, 0, -x * .16], 1.12).pon(cono(.08, .13, 12), k[c], [x * .9, y - .73, z]); const a = [x * .9, y - .78, z], d = [-a[0], -.75 - a[1], -a[2]], L = Math.hypot(...d); l.pon(cilindro(.013, .013, L, 6), "#ffffff", a.map((v, i) => v + d[i] / 2), [Math.asin(d[2] / L), 0, Math.atan2(-d[0], d[1])]); });
    b.pon(caja(.72, .55, .72, .06), "#ff6f61", [0, -.82, 0], [0, .5, 0]).pon(caja(.14, .56, .73, .02), "#ffc22e", [0, -.82, 0], [0, .5, 0]).pon(caja(.73, .56, .14, .02), "#ffc22e", [0, -.82, 0], [0, .5, 0]);
    for (let i = 0; i < 26; i++) l.pon(caja(.09, .012, .05, .004), k[i % 5], [Math.cos(i * 2.4) * (.8 + i * .05), -1.09, Math.sin(i * 2.4) * (.6 + i * .045)], [0, i, 0]);
  } else {
    const c = lote(); COSAS.detalle(c); b.junta(c, [0, .02, 0], .5, 1.24);
    const p = lote(); COSAS.detalle(p); b.junta(p, [1.45, -.62, .6], -.4, .56);
    for (let i = 0; i < 5; i++) b.pon(bola(.13, 18), ["#e8346b", "#8b6bf2", "#35b28c", "#ffffff", "#4f8df5"][i], [-1.5 + (i % 3) * .3, -.97, .55 + (i >> 1) * .3]);
    for (let i = 0; i < 22; i++) l.pon(caja(.09, .012, .05, .004), ["#ff6f61", "#ffffff", "#4f8df5", "#35b28c"][i % 4], [Math.cos(i * 2.4) * (1.1 + i * .05), -1.09, Math.sin(i * 2.4) * (.8 + i * .045)], [0, i, 0]);
  }
  g.add(l.malla(barro), b.malla(doble));
  return foto(s, t, t, [1.6, 2.4, 9], [0, .12, 0], 4.5, .84, "image/jpeg");
};
document.title = "listo";
