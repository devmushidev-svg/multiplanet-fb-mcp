// Los agentes: cada uno es un planetita con su oficio. La cabeza es el planeta; el cuerpo, el uniforme.
import { CanvasTexture, Color, Group, Mesh, MeshStandardMaterial, SRGBColorSpace } from "three";
import { aro, bola, brillo, caja, capsula, cilindro, cono, lote, torno } from "./piezas.js";

const TINTA = "#231c3d";

/** La superficie del planeta, pintada a mano en un lienzo. */
function piel(base, pintar) {
  const l = document.createElement("canvas");
  l.width = 512; l.height = 256;
  const x = l.getContext("2d");
  x.fillStyle = base; x.fillRect(0, 0, 512, 256);
  pintar?.(x);
  const t = new CanvasTexture(l);
  t.colorSpace = SRGBColorSpace;
  return t;
}
const mancha = (x, color, puntos) => {
  x.fillStyle = color;
  for (const [cx, cy, rx, ry, g = 0] of puntos) for (const dx of [-512, 0, 512]) {
    x.beginPath(); x.ellipse(cx + dx, cy, rx, ry, g, 0, 7); x.fill();
  }
};
const franja = (x, color, y, alto, onda = 6, fase = 0) => {
  x.fillStyle = color; x.beginPath(); x.moveTo(0, y);
  for (let i = 0; i <= 512; i += 8) x.lineTo(i, y + Math.sin(i / 512 * Math.PI * 4 + fase) * onda);
  for (let i = 512; i >= 0; i -= 8) x.lineTo(i, y + alto + Math.sin(i / 512 * Math.PI * 4 + fase + 1) * onda);
  x.fill();
};

// La cara mira hacia +z; en el lienzo de una esfera eso cae en x = 384. Ahí se deja limpio.
export const PLANETAS = {
  investigador: {
    base: "#4fc9a0", ropa: "#f3b544", ropa2: "#d9962a",
    pinta: (x) => { mancha(x, "#37ad87", [[90, 70, 60, 34], [230, 170, 70, 40, .3], [150, 210, 50, 22], [490, 60, 38, 20]]); mancha(x, "#7fe0bf", [[60, 150, 30, 14], [260, 60, 40, 16]]); },
    encima(l) { // anillo que hace de ala de sombrero
      l.pon(aro(0.62, 0.07), "#ffd56b", [0, 0.2, 0], [Math.PI / 2 - 0.16, 0.1, 0], [1, 1, 0.45]);
      l.pon(aro(0.76, 0.045), "#f2a93b", [0, 0.2, 0], [Math.PI / 2 - 0.16, 0.1, 0], [1, 1, 0.45]);
    },
  },
  redactor: {
    base: "#4f8df5", ropa: "#fdf3e1", ropa2: "#e9d9bb",
    pinta: (x) => { franja(x, "#8fbcff", 30, 22, 7); franja(x, "#3b74da", 92, 14, 5, 2); franja(x, "#8fbcff", 196, 26, 8, 1); mancha(x, "#ffffff", [[90, 60, 34, 9], [120, 68, 30, 8], [220, 190, 40, 10], [500, 44, 34, 8]]); },
    encima(l) { // lápiz detrás de la oreja
      l.pon(cilindro(0.045, 0.045, 0.62, 6), "#ffc22e", [0.5, 0.18, 0.02], [1.05, 0, 0.25]);
      l.pon(cono(0.045, 0.12, 6), "#f5d9b0", [0.418, 0.36, 0.335], [1.05, 0, 0.25]);
      l.pon(cilindro(0.047, 0.047, 0.08, 6), "#ff7d6b", [0.585, 0.01, -0.285], [1.05, 0, 0.25]);
      l.pon(capsula(0.05, 0.16), "#8fbcff", [0, 0.55, 0], [0, 0, 0.3]);
    },
  },
  imagenes: {
    base: "#ff8fb4", ropa: "#ffffff", ropa2: "#54c4e8",
    pinta: (x) => { mancha(x, "#ffd1e0", [[80, 80, 60, 30], [220, 190, 60, 26]]); mancha(x, "#ffc22e", [[150, 120, 26, 24], [470, 210, 26, 18]]); mancha(x, "#5a6cf0", [[250, 90, 24, 20], [60, 180, 22, 20]]); mancha(x, "#4fc9a0", [[180, 50, 20, 16], [500, 90, 14, 16]]); },
    encima(l) { // boina
      l.pon(torno([[.28, -.06], [.4, -.05], [.46, .02], [.42, .1], [.22, .19], [0, .2]]), "#5a3fc0", [-0.08, 0.46, -0.04], [-0.12, 0, 0.26]);
      l.pon(capsula(0.028, 0.08), "#5a3fc0", [-0.14, 0.69, -0.05], [0, 0, 0.26]);
    },
  },
  critico: {
    base: "#f26b4e", ropa: "#2f3472", ropa2: "#e8ebff",
    pinta: (x) => { mancha(x, "#d9512f", [[70, 80, 26, 24], [160, 170, 38, 34], [250, 70, 20, 18], [210, 215, 22, 14], [505, 200, 22, 16], [470, 40, 18, 10]]); mancha(x, "#ff8f73", [[74, 84, 18, 16], [166, 177, 27, 23], [252, 73, 13, 11]]); },
    encima(l) { // lentes redondos y cejas de "a ver…"
      for (const s of [-1, 1]) {
        l.pon(aro(0.148, 0.026), TINTA, [s * 0.18, 0.05, 0.49], [0, s * 0.3, 0]);
        l.pon(capsula(0.027, 0.13), "#8a2a14", [s * 0.19, 0.27, 0.44], [0.2, s * 0.35, Math.PI / 2 + s * 0.28]);
      }
      l.pon(capsula(0.022, 0.05), TINTA, [0, 0.07, 0.535], [0, 0, Math.PI / 2]);
    },
  },
  video: {
    base: "#8b6bf2", ropa: "#ff6f61", ropa2: "#d94f43",
    pinta: (x) => { franja(x, "#6f4edb", 20, 30, 9); franja(x, "#a98fff", 150, 16, 8, 1.4); franja(x, "#6f4edb", 200, 30, 9, 2); mancha(x, "#c9b8ff", [[80, 100, 12, 12], [180, 80, 7, 7], [240, 130, 9, 9], [120, 175, 6, 6]]); },
    encima(l) { // audífonos
      l.pon(aro(0.6, 0.05, Math.PI), "#231c3d", [0, 0.02, 0]);
      for (const s of [-1, 1]) {
        l.pon(cilindro(0.2, 0.2, 0.13), "#ffc22e", [s * 0.56, 0, 0], [0, 0, Math.PI / 2]);
        l.pon(cilindro(0.17, 0.17, 0.2), "#231c3d", [s * 0.55, 0, 0], [0, 0, Math.PI / 2]);
      }
    },
  },
  analista: {
    base: "#ffc94a", ropa: "#35b28c", ropa2: "#ff6f61",
    pinta: (x) => { franja(x, "#ffe08c", 24, 26, 5); franja(x, "#f0a02e", 70, 16, 4, 1); franja(x, "#ffe08c", 176, 18, 5, 2); franja(x, "#e88b25", 206, 20, 5, 3); mancha(x, "#e36f3c", [[170, 130, 40, 22], [170, 130, 40, 22]]); mancha(x, "#f59a5b", [[172, 128, 24, 11]]); },
    encima(l) { // copete de hojitas y corbatín
      for (const [r, y] of [[-.5, 0], [0, 0.04], [.5, 0]]) l.pon(torno([[0, 0], [.07, .1], [.055, .2], [0, .28]], 10), "#35b28c", [Math.sin(-r) * .04, 0.5 + y, 0], [0, 0, -r], [1, 1, .5]);
    },
  },
  atencion: {
    base: "#a5d94c", ropa: "#ff7f6a", ropa2: "#fff1da",
    pinta: (x) => { franja(x, "#c6ec7d", 34, 20, 6); franja(x, "#83bd31", 168, 18, 6, 1.6); franja(x, "#c6ec7d", 208, 14, 5, 2.4); mancha(x, "#83bd31", [[70, 90, 34, 18], [240, 80, 28, 14]]); mancha(x, "#ffffff", [[84, 58, 26, 8], [500, 60, 28, 8]]); },
    encima(l) { // diadema con micrófono
      l.pon(aro(0.57, 0.035, Math.PI), "#231c3d", [0, 0.02, -.04]);
      l.pon(cilindro(0.15, 0.15, 0.1), "#4f8df5", [0.545, 0, -.03], [0, 0, Math.PI / 2]).pon(cilindro(0.1, 0.1, 0.14), "#231c3d", [0.55, 0, -.03], [0, 0, Math.PI / 2]);
      l.pon(capsula(0.022, 0.3), "#231c3d", [0.46, -.17, 0.26], [1.15, 0, .5]).pon(bola(0.055, 14), "#ffc22e", [0.33, -.24, 0.42]);
    },
  },
};

export function agente(rol, { sentado = true } = {}) {
  const p = PLANETAS[rol], raiz = new Group(), cuerpo = new Group(), cabeza = new Group();
  raiz.name = rol;
  // cuerpo
  const c = lote();
  c.pon(torno([[0, 0], [.3, .01], [.37, .1], [.36, .3], [.27, .55], [.16, .68], [0, .7]]), p.ropa, [0, 0, 0], [0, 0, 0], [1, 1, .82]);
  if (rol === "critico") { c.pon(caja(.2, .4, .05, .02), p.ropa2, [0, .42, .245], [-.28, 0, 0]); c.pon(cono(.06, .3, 4), "#f26b4e", [0, .4, .275], [Math.PI - .28, .78, 0]); }
  if (rol === "imagenes") { c.pon(torno([[.3, 0], [.385, .1], [.375, .3], [.33, .42]], 24), p.ropa2, [0, 0, .012], [0, 0, 0], [1, 1, .83]); for (const [x, y, k] of [[-.12, .25, "#ffc22e"], [.1, .15, "#ff6f61"], [.14, .32, "#5a3fc0"]]) c.pon(bola(.045, 10), k, [x, y, .3], [0, 0, 0], [1, 1, .4]); }
  if (rol === "analista") for (const s of [-1, 1]) c.pon(cono(.085, .15, 14), p.ropa2, [s * .075, .6, .2], [0, 0, s * Math.PI / 2], [1, 1, .6]);
  if (rol === "investigador") { c.pon(caja(.07, .7, .05, .02), "#8a5a2b", [0, .34, .24], [-.2, 0, .6]); c.pon(caja(.2, .16, .1, .03), "#8a5a2b", [.24, .12, .24], [0, .4, 0]); }
  if (rol === "redactor") { c.pon(torno([[.17, 0], [.235, .03], [.22, .1], [.14, .12]], 24), "#ff6f61", [0, .56, 0]); c.pon(caja(.1, .3, .05, .02), "#ff6f61", [.1, .42, .25], [-.25, 0, .1]); }
  if (rol === "video") { c.pon(aro(.17, .03), p.ropa2, [0, .6, 0], [Math.PI / 2, 0, 0]); c.pon(caja(.26, .13, .05, .03), p.ropa2, [0, .2, .3], [-.05, 0, 0]); }
  if (rol === "atencion") { c.pon(torno([[.345, .04], [.385, .12], [.375, .3], [.32, .44]], 24), p.ropa2, [0, 0, .012], [0, 0, 0], [1, 1, .83]); c.pon(caja(.2, .12, .04, .02), "#ff7f6a", [0, .24, .315], [-.1, 0, 0]); }
  if (!sentado) for (const s of [-1, 1]) c.pon(capsula(.1, .1), TINTA, [s * .15, -.07, .02]).pon(bola(.13, 14), TINTA, [s * .15, -.17, .07], [0, 0, 0], [1, .65, 1.35]);
  cuerpo.add(c.malla());
  // cabeza
  const planeta = new Mesh(bola(0.52, 40), new MeshStandardMaterial({ map: piel(p.base, p.pinta), roughness: 0.62 }));
  planeta.rotation.y = -Math.PI; // la cara cae sobre la parte limpia del lienzo
  planeta.castShadow = true;
  const extra = lote();
  p.encima(extra);
  const cache = new Color(p.base).lerp(new Color("#ff3d5e"), .38);
  for (const s of [-1, 1]) extra.pon(bola(.07, 12), cache, [s * .32, -.09, .395], [0, s * .65, 0], [1.15, .72, .3]);
  cabeza.add(planeta, extra.malla(brillo));
  const ojos = new Group();
  const o = lote(), b = lote();
  for (const s of [-1, 1]) {
    o.pon(bola(.072, 16), TINTA, [s * .18, 0, 0], [0, 0, 0], [.86, 1.12, .42]);
    b.pon(bola(.024, 8), "#ffffff", [s * .18 + .022, .034, .028], [0, 0, 0], [1, 1, .4]);
  }
  ojos.add(o.malla(brillo, false), b.malla(brillo, false));
  ojos.position.set(0, .05, .487);
  const boca = lote().pon(aro(.062, .017, Math.PI, 14), TINTA, [0, 0, 0], [0, 0, Math.PI]).malla(brillo, false);
  boca.position.set(0, -.075, .513);
  cabeza.add(ojos, boca);
  cabeza.position.y = 1.08;
  // brazos
  const brazos = [-1, 1].map((s) => {
    const g = new Group();
    const color = rol === "imagenes" ? "#ffffff" : p.ropa;
    g.add(lote().pon(capsula(.085, .22), color, [0, -.15, 0]).pon(bola(.1, 14), p.base, [0, -.34, 0]).malla());
    g.position.set(s * .29, .54, .02);
    g.rotation.z = s * .28;
    cuerpo.add(g);
    return g;
  });
  cuerpo.add(cabeza);
  raiz.add(cuerpo);
  return Object.assign(raiz, { partes: { cuerpo, cabeza, ojos, boca, brazos, planeta }, rol });
}
