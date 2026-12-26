// Los objetos sueltos que se usan como íconos: mismos materiales y luz que la oficina.
import { aro, bola, caja, capsula, cilindro, cono, lote, torno } from "./piezas.js";
import { ExtrudeGeometry, Path, Shape, SphereGeometry, SplineCurve, Vector2 } from "three";

const Q = Math.PI / 2, T = "#231c3d", MANGO = "#ffc22e", CORAL = "#ff6f61", AZUL = "#4f8df5", MENTA = "#35b28c", ROSA = "#ff8fb4", MORADO = "#8b6bf2", CIELO = "#54c4e8", B = "#ffffff", CREMA = "#fff1da", HOJA = "#2f9e63", HOJA2 = "#55c07c";

const estrella = (r, k = .5, n = 5, grosor = .16) => {
  const s = new Shape();
  for (let i = 0; i < n * 2; i++) { const a = i * Math.PI / n + Q, d = i % 2 ? r * k : r; s[i ? "lineTo" : "moveTo"](Math.cos(a) * d, Math.sin(a) * d); }
  s.closePath();
  const g = new ExtrudeGeometry(s, { depth: grosor, bevelEnabled: true, bevelSize: .06, bevelThickness: .06, bevelSegments: 4, steps: 1 });
  g.translate(0, 0, -grosor / 2);
  return g;
};
const palomita = (l, x, y, z, k = B, s = 1) => l.pon(capsula(.07 * s, .22 * s), k, [x - .13 * s, y - .06 * s, z], [0, 0, .78]).pon(capsula(.07 * s, .5 * s), k, [x + .13 * s, y + .04 * s, z], [0, 0, -.7]);

/** Una rosa: cascarones curvos, cada vuelta más abierta. Necesita material de dos caras. */
export function rosa(l, [x, y, z], color, claro, s = 1) {
  const m = lote();
  m.pon(bola(.1, 16), color, [0, .06, 0], [0, 0, 0], [1, 1.3, 1]);
  let v = 0;
  for (const [n, r, desde, hasta, k] of [[3, .13, .35, 1.7, color], [4, .19, .62, 1.9, claro], [5, .255, .86, 2.1, color], [6, .32, 1.08, 2.3, claro]])
    for (let i = 0; i < n; i++) m.pon(new SphereGeometry(r, 14, 9, 0, 6.283 / n * 1.35, desde, hasta - desde), k, [0, .05 - r * .28, 0], [.05 * ((i % 2) * 2 - 1), (v += 6.283 / n) + r * 7, .05], [1, 1.12, 1]);
  m.pon(cono(.16, .3, 10), HOJA, [0, -.34, 0], [Math.PI, 0, 0]);
  l.junta(m, [x, y, z], x * 3 + z, s);
}
export const forma_globo = () => torno(new SplineCurve([[.001, -.63], [.06, -.58], [.26, -.36], [.44, -.05], [.47, .2], [.36, .46], [.18, .59], [.001, .63]].map((p) => new Vector2(...p))).getPoints(40).map((p) => [Math.max(0, p.x), p.y]), 40);
const globo = (l, [x, y, z], color, s = 1, hasta = [0, -1, 0]) => {
  l.pon(forma_globo(), color, [x, y, z], [0, 0, -x * .22], s);
  l.pon(cono(.08, .12, 12), color, [x + -x * .12 * s, y - .66 * s, z]);
  const a = [x - x * .12 * s, y - .7 * s, z], d = hasta.map((v, i) => v - a[i]), largo = Math.hypot(...d);
  l.pon(cilindro(.012, .012, largo, 6), T, a.map((v, i) => v + d[i] / 2), [Math.asin(d[2] / largo), 0, Math.atan2(-d[0], d[1])]);
};
const mono = (l, y, k, s = 1) => { for (const d of [-1, 1]) l.pon(aro(.2 * s, .07 * s, 6.3, 24), k, [d * .2 * s, y + .13 * s, 0], [0, 0, d * .5], [1, .8, 1.3]); l.pon(bola(.1 * s, 16), k, [0, y + .05 * s, 0]); };

export const COSAS = {
  impresion: (l) => l.pon(caja(1.5, .72, 1.05, .14), "#e8ebff", [0, 0, 0]).pon(caja(1.2, .1, .8, .04), CIELO, [0, .38, 0]).pon(caja(1.05, .75, .05, .02), B, [0, .72, -.3], [-.28, 0, 0]).pon(caja(1.1, .14, .06, .03), T, [0, -.06, .52])
    .pon(caja(.95, .04, .7, .015), B, [0, -.12, .78], [.14, 0, 0]).pon(caja(.6, .015, .06, .004), CORAL, [0, -.12, .75], [.14, 0, 0]).pon(caja(.4, .015, .06, .004), MENTA, [-.1, -.145, .93], [.14, 0, 0]).pon(bola(.06, 14), MENTA, [.55, .22, .53], [0, 0, 0], [1, 1, .4]).pon(bola(.06, 14), MANGO, [.38, .22, .53], [0, 0, 0], [1, 1, .4]),
  documento: (l) => { l.pon(caja(1.15, 1.5, .08, .05), "#c9d6ff", [.14, -.04, -.14], [0, 0, -.12]).pon(caja(1.15, 1.5, .08, .05), B, [0, 0, 0], [0, 0, .04]); for (const [y, w, k] of [[.42, .5, AZUL], [.2, .78, "#d5d9ee"], [.02, .78, "#d5d9ee"], [-.16, .6, "#d5d9ee"]]) l.pon(caja(w, .08, .03, .03), k, [-.39 + w / 2, y, .05], [0, 0, .04]); l.pon(cilindro(.2, .2, .08), CORAL, [.32, -.48, .07], [Q, 0, 0]).pon(cilindro(.13, .13, .1), "#ff9c8c", [.32, -.48, .075], [Q, 0, 0]); },
  topper: (l) => { l.pon(cilindro(.85, .85, .1, 40), CIELO, [0, -.78, 0]).pon(cilindro(.72, .72, .55, 40), ROSA, [0, -.45, 0]).pon(cilindro(.74, .7, .14, 40), B, [0, -.2, 0]); for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; l.pon(capsula(.075, .05 + (i % 3) * .07), B, [Math.cos(a) * .69, -.3 - (i % 3) * .03, Math.sin(a) * .69]); if (i % 2) l.pon(bola(.08, 12), CORAL, [Math.cos(a) * .52, -.08, Math.sin(a) * .52]); } l.pon(cilindro(.03, .03, .8, 8), CREMA, [0, .1, 0]).pon(estrella(.48), MANGO, [0, .58, 0]); },
  papeleria: (l) => { l.pon(caja(1.55, 1.05, .14, .08), CREMA, [0, -.12, 0]).pon(caja(1.1, .85, .05, .03), B, [0, .3, -.02], [-.03, 0, 0]).pon(caja(.6, .07, .03, .02), ROSA, [0, .52, .02]).pon(caja(1.55, .74, .1, .06), "#ffe0ae", [0, -.28, .05]); for (const s of [-1, 1]) l.pon(caja(.96, .1, .05, .025), "#ffd08a", [s * .37, .02, .1], [0, 0, s * .62]); l.pon(bola(.17, 20), CORAL, [0, -.24, .13], [0, 0, 0], [1, 1, .45]).pon(estrella(.07, .5, 5, .02), "#ffd1cb", [0, -.24, .2]); l.pon(cilindro(.075, .075, 1.1, 6), MANGO, [.72, -.05, .34], [0, 0, -.5]).pon(cono(.075, .18, 6), CREMA, [.413, -.615, .34], [Math.PI, 0, -.5]).pon(cilindro(.078, .078, .14, 6), ROSA, [1.02, .5, .34], [0, 0, -.5]); },
  detalle: (l) => { l.pon(caja(1.3, 1.0, 1.3, .08), CORAL, [0, -.3, 0]).pon(caja(1.46, .32, 1.46, .08), "#ff8576", [0, .3, 0]).pon(caja(.28, 1.02, 1.32, .02), MANGO, [0, -.3, 0]).pon(caja(1.32, 1.02, .28, .02), MANGO, [0, -.3, 0]).pon(caja(.3, .34, 1.48, .03), MANGO, [0, .3, 0]).pon(caja(1.48, .34, .3, .03), MANGO, [0, .3, 0]); mono(l, .5, MANGO, 1.35); },
  globos: (l) => { globo(l, [-.46, .38, 0], CORAL, .92, [0, -1.05, 0]); globo(l, [.48, .46, -.1], MANGO, .92, [0, -1.05, 0]); globo(l, [.03, .1, .42], CIELO, 1, [0, -1.05, 0]); l.pon(caja(.26, .2, .26, .05), MORADO, [0, -1.08, 0]); },
  flores: (l) => { for (const [x, y, z, k, c] of [[0, .62, 0, CORAL, "#ff9a8e"], [-.42, .42, .12, ROSA, "#ffc2d7"], [.42, .42, .1, ROSA, "#ffc2d7"], [-.12, .3, .42, CORAL, "#ff9a8e"], [.3, .16, .42, MANGO, "#ffdf8c"], [-.4, .3, -.3, MANGO, "#ffdf8c"], [.35, .4, -.3, CORAL, "#ff9a8e"]]) rosa(l, [x, y, z], c, k, 1.2); for (let i = 0; i < 9; i++) { const a = i * .7; l.pon(bola(.2, 14), i % 2 ? HOJA : HOJA2, [Math.cos(a) * .56, .14, Math.sin(a) * .56], [Math.sin(a), 0, -Math.cos(a)], [.5, 1.1, .22]); } l.pon(torno([[.13, -1.05], [.2, -.55], [.62, .16], [.56, .16], [.16, -.5], [.1, -1.05]], 9), CREMA); const m = lote(); mono(m, 0, CORAL, .85); l.junta(m, [0, -.68, .2]); },
  otro: (l) => { l.pon(caja(1.2, 1.1, .7, .06), MENTA, [0, -.25, 0]).pon(aro(.3, .05, Math.PI, 24), "#1f7f63", [0, .28, .2]).pon(aro(.3, .05, Math.PI, 24), "#1f7f63", [0, .28, -.2]).pon(estrella(.3), MANGO, [0, -.25, .4]); },
  calcular: (l) => { l.pon(caja(1.2, 1.6, .26, .14), MORADO).pon(caja(.94, .38, .06, .05), "#d9fbe9", [0, .48, .13]).pon(caja(.4, .1, .03, .02), T, [.2, .46, .165]); [0, 1, 2].forEach((f) => [0, 1, 2].forEach((c) => l.pon(caja(.24, .22, .14, .06), c === 2 ? MANGO : f === 2 && c === 1 ? CORAL : B, [-.33 + c * .33, .1 - f * .31, .13]))); },
  calendario: (l) => { l.pon(caja(1.45, 1.35, .2, .12), B, [0, -.08, 0]).pon(caja(1.45, .42, .24, .12), CORAL, [0, .44, 0]); for (const x of [-.4, .4]) l.pon(capsula(.06, .2), T, [x, .68, .02]); [0, 1, 2].forEach((f) => [0, 1, 2, 3].forEach((c) => l.pon(caja(.19, .17, .05, .04), f === 1 && c === 2 ? MANGO : "#d9defa", [-.44 + c * .293, .06 - f * .25, .1]))); },
  resultados: (l) => { [[-.5, .6, CIELO], [0, 1.0, MANGO], [.5, 1.45, CORAL]].forEach(([x, a, k]) => l.pon(caja(.4, a, .4, .1), k, [x, -.75 + a / 2, 0])); l.pon(caja(1.7, .12, .7, .06), B, [0, -.8, 0]).pon(estrella(.2), "#fff3c4", [-.5, .22, 0]); },
  productos: (l) => {
    const f = new Shape(); f.moveTo(-.52, -.8); f.lineTo(.52, -.8); f.lineTo(.52, .38); f.lineTo(.2, .74); f.lineTo(-.2, .74); f.lineTo(-.52, .38); f.closePath(); const o = new Path(); o.absarc(0, .44, .11, 0, 6.3, true); f.holes.push(o);
    const g = new ExtrudeGeometry(f, { depth: .12, bevelEnabled: true, bevelSize: .07, bevelThickness: .06, bevelSegments: 5 }), m = lote();
    m.pon(g, MANGO, [0, 0, -.06]).pon(caja(.62, .1, .04, .03), "#fff3d0", [0, .02, .13]).pon(caja(.42, .1, .04, .03), "#fff3d0", [-.1, -.2, .13]).pon(bola(.15, 18), CORAL, [.25, -.52, .1], [0, 0, 0], [1, 1, .5]).pon(aro(.28, .03, 6.3, 30), CORAL, [0, .72, .02], [0, 1.2, 0]);
    for (const x of m.geos) l.geos.push(x.rotateZ(-.28));
  },
  actividad: (l) => l.pon(cilindro(.82, .82, .24, 48), AZUL, [0, 0, 0], [Q, 0, 0]).pon(cilindro(.66, .66, .28, 48), B, [0, 0, 0], [Q, 0, 0]).pon(capsula(.045, .34), T, [0, .17, .17]).pon(capsula(.045, .24), CORAL, [.13, -.06, .17], [0, 0, 1.15]).pon(bola(.08, 14), T, [0, 0, .17]).pon(bola(.14, 16), MANGO, [0, .92, 0]),
  publicaciones: (l) => { l.pon(caja(1.35, 1.35, .14, .1), CORAL, [.16, .1, -.18], [0, 0, -.14]).pon(caja(1.35, 1.35, .14, .1), B, [-.05, -.05, 0], [0, 0, .05]).pon(caja(1.13, .92, .05, .05), "#9fe3f5", [-.05, .06, .06], [0, 0, .05]).pon(bola(.15, 18), MANGO, [.24, .28, .09], [0, 0, 0], [1, 1, .3]).pon(bola(.34, 20), MENTA, [-.3, -.24, .06], [0, 0, 0], [1.1, .75, .2]).pon(bola(.26, 20), HOJA2, [.2, -.28, .08], [0, 0, 0], [1.2, .7, .2]).pon(caja(1.2, .2, .1, .03), B, [-.03, -.49, .06], [0, 0, .05]).pon(caja(.5, .07, .03, .03), "#c9cde8", [-.28, -.53, .12], [0, 0, .05]); },
  buscar: (l) => l.pon(aro(.56, .12, 6.3, 40), MORADO, [-.16, .2, 0]).pon(cilindro(.52, .52, .05, 40), "#d8f4fc", [-.16, .2, 0], [Q, 0, 0]).pon(capsula(.13, .6), MANGO, [.52, -.52, 0], [0, 0, .78]).pon(capsula(.05, .2), B, [-.36, .4, .04], [0, 0, -.7]),
  bien: (l) => { const n = 12; for (let i = 0; i < n; i++) { const a = i / n * 6.283; l.pon(bola(.24, 16), MENTA, [Math.cos(a) * .66, Math.sin(a) * .66 + .08, 0], [0, 0, 0], [1, 1, .55]); } l.pon(cilindro(.74, .74, .25, 40), MENTA, [0, .08, 0], [Q, 0, 0]); palomita(l, 0, .1, .16, B, 1.35); },
  ajustes: (l) => { for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; l.pon(caja(.3, .34, .3, .07), AZUL, [Math.cos(a) * .68, Math.sin(a) * .68, 0], [0, 0, a + Q]); } l.pon(cilindro(.64, .64, .32, 40), AZUL, [0, 0, 0], [Q, 0, 0]).pon(cilindro(.3, .3, .36, 32), MANGO, [0, 0, 0], [Q, 0, 0]); },
  chats: (l) => { l.junta(lote().pon(caja(1.3, .92, .34, .16), MANGO).pon(cono(.17, .42, 4), MANGO, [.38, -.52, 0], [0, 0, 2.7], [1, 1, .8]), [.22, .38, -.22], 0); l.junta(lote().pon(caja(1.36, .98, .36, .17), "#35c46f").pon(cono(.18, .46, 4), "#35c46f", [-.4, -.56, 0], [0, 0, -2.7], [1, 1, .8]).pon(bola(.105, 16), B, [-.36, 0, .18], [0, 0, 0], [1, 1, .6]).pon(bola(.105, 16), B, [0, 0, .18], [0, 0, 0], [1, 1, .6]).pon(bola(.105, 16), B, [.36, 0, .18], [0, 0, 0], [1, 1, .6]), [-.14, -.24, .26], 0); },
  regla: (l) => { l.pon(caja(1.25, 1.5, .5, .1), MORADO).pon(caja(1.15, 1.42, .38, .03), B, [.07, 0, 0]).pon(caja(1.25, 1.5, .08, .06), "#a48bff", [0, 0, .24]).pon(estrella(.33), MANGO, [.02, .12, .33]).pon(caja(.6, .09, .04, .03), "#e4dcff", [.02, -.42, .29]).pon(caja(.14, .5, .03, .01), CORAL, [.4, -.78, .1]); },
};
