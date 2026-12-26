// El cuarto: una casita de muñecas abierta. Piso en y=0; paredes en x=0 (izquierda) y z=0 (derecha).
import { CanvasTexture, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, SRGBColorSpace } from "three";
import { aro, bola, brillo, caja, capsula, cilindro, cono, lote, torno } from "./piezas.js";

export const L = 8.6, ALTO = 3.5;          // lado del cuarto y alto de las paredes
const MIEL = "#f0aa52", MIEL2 = "#d98f3a", ROBLE = "#c77f35", CREMA = "#fff1da", NOCHE = "#231c3d", CORAL = "#ff7f6a",
  MENTA = "#35b28c", HOJA = "#2f9e63", HOJA2 = "#55c07c", AZUL = "#4f8df5", MANGO = "#ffc22e", PAPEL = "#ffffff";
const CUARTO = Math.PI / 2;

// Dónde trabaja cada quien: el puesto y hacia dónde mira.
export const PUESTOS = {
  investigador: { x: 3.15, z: 1.0, ry: 0 }, redactor: { x: 5.25, z: 1.0, ry: 0 }, imagenes: { x: 7.35, z: 1.0, ry: 0 },
  analista: { x: 1.0, z: 3.15, ry: CUARTO }, video: { x: 1.0, z: 5.25, ry: CUARTO }, critico: { x: 1.0, z: 7.35, ry: CUARTO },
};
/** Quien atiende no tiene escritorio: está de pie detrás del mostrador de pedidos. */
export const DE_PIE = { atencion: { x: 7.5, z: 6.05, ry: 0 } };
export const BANDEJA = { x: 4.35, z: 5.3 }, MOSTRADOR = { x: 7.3, z: 6.9 };

export function lienzo(w, h, pintar) {
  const l = document.createElement("canvas");
  l.width = w; l.height = h;
  pintar(l.getContext("2d"), w, h);
  const t = new CanvasTexture(l);
  t.colorSpace = SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
export function cartel(w, h, textura, material = MeshStandardMaterial, mas = {}) {
  return new Mesh(new PlaneGeometry(w, h), new material({ map: textura, ...(material === MeshStandardMaterial ? { roughness: .8 } : {}), ...mas }));
}

const maceta = (l, x, z, s = 1, tipo = 0) => {
  const m = lote();
  m.pon(torno([[0, 0], [.2, 0], [.27, .36], [.3, .36], [.3, .44], [.25, .44], [.23, .38], [0, .38]]), tipo ? PAPEL : CORAL);
  if (tipo === 0) for (let i = 0; i < 9; i++) { const a = i * 2.4, k = .35 + (i % 3) * .16; // monstera
    m.pon(capsula(.02, k), HOJA, [Math.cos(a) * .1, .45 + k / 2, Math.sin(a) * .1], [Math.sin(a) * .35, 0, -Math.cos(a) * .35]);
    m.pon(bola(.2, 14), i % 2 ? HOJA : HOJA2, [Math.cos(a) * .32, .5 + k, Math.sin(a) * .32], [Math.sin(a) * .7, 0, -Math.cos(a) * .7], [1, .16, .72]); }
  else for (let i = 0; i < 12; i++) { const a = i * 2.4, t = .22 + (i % 4) * .13; // lengua de suegra
    m.pon(torno([[0, 0], [.06, .12], [.055, .42], [0, .72 + (i % 3) * .14]], 8), i % 2 ? HOJA : HOJA2, [Math.cos(a) * .1, .36, Math.sin(a) * .1], [Math.sin(a) * t, 0, -Math.cos(a) * t], [1, 1, .4]); }
  l.junta(m, [x, 0, z], 0, s);
};
const libros = (l, x, y, z, ry, lista) => {
  const m = lote(); let px = 0;
  for (const [an, al, color] of lista) { m.pon(caja(an, al, .26, .015), color, [px + an / 2, al / 2, 0]); m.pon(caja(an * 1.02, .025, .262, .005), PAPEL, [px + an / 2, al * .78, 0]); px += an + .008; }
  l.junta(m, [x, y, z], ry);
};
const COLORES = [CORAL, MANGO, AZUL, MENTA, "#8b6bf2", "#ff8fb4", CREMA, "#2f3472"];
const surtido = (n, k = 0) => Array.from({ length: n }, (_, i) => [.07 + ((i * 7 + k) % 4) * .018, .3 + ((i * 5 + k) % 5) * .035, COLORES[(i * 3 + k) % 8]]);

/** Un escritorio de madera clara; el frente mira a +z. */
function escritorio(color) {
  const m = lote();
  m.pon(caja(1.62, .1, .82, .05), MIEL, [0, .88, 0]);
  m.pon(caja(1.62, .5, .06, .03), color, [0, .6, .32]);
  for (const s of [-1, 1]) for (const d of [-1, 1]) m.pon(cilindro(.05, .038, .85, 12), MIEL2, [s * .7, .425, d * .32]);
  m.pon(caja(.4, .5, .62, .04), CREMA, [.55, .58, -.02]);
  return m;
}
const silla = (color) => lote().pon(caja(.72, .12, .66, .06), color, [0, .5, 0]).pon(caja(.72, .74, .12, .06), color, [0, .96, -.34], [-.08, 0, 0])
  .pon(cilindro(.05, .05, .32, 10), NOCHE, [0, .3, 0]).pon(caja(.66, .06, .12, .03), NOCHE, [0, .1, 0]).pon(caja(.12, .06, .66, .03), NOCHE, [0, .1, 0]);
const portatil = (m, x, y, z, ry, color = "#dfe3f5") => m.junta(lote().pon(caja(.54, .035, .36, .015), color)
  .pon(caja(.54, .36, .03, .015), color, [0, .19, .2], [.22, 0, 0]).pon(bola(.045, 12), MANGO, [0, .2, .225], [.22, 0, 0], [1, 1, .25]), [x, y, z], ry);
const taza = (m, x, y, z, color) => m.pon(torno([[0, 0], [.065, 0], [.075, .14], [.062, .14], [.055, .03], [0, .03]], 20), color, [x, y, z]).pon(aro(.04, .013, Math.PI * 2, 14), color, [x + .085, y + .07, z]).pon(cilindro(.058, .058, .01, 18), "#6b3e1f", [x, y + .115, z]);
const lampara = (m, x, y, z, ry, color) => m.junta(lote().pon(cilindro(.11, .13, .04), color).pon(capsula(.016, .34), NOCHE, [0, .2, -.05], [-.25, 0, 0])
  .pon(capsula(.016, .26), NOCHE, [0, .43, .02], [1, 0, 0]).pon(torno([[.02, .16], [.05, .15], [.13, 0], [.115, 0]], 20), color, [0, .4, .16], [-.35, 0, 0]), [x, y, z], ry);

export function construir() {
  const g = new Group(), l = lote(), lustre = lote();
  const contactos = []; // manchas de sombra suave en el piso, debajo de cada mueble
  const toca = (x, z, w, d, f = .34) => contactos.push([x, z, w, d, f]);

  // piso de tablas, plataforma y paredes
  l.pon(caja(L + .5, .34, L + .5, .1), ROBLE, [L / 2 - .02, -.24, L / 2 - .02]);
  l.pon(caja(L + .9, .2, L + .9, .1), CREMA, [L / 2 - .02, -.48, L / 2 - .02]);
  const tablas = ["#f3bd78", "#efb36a", "#f6c688", "#eaaa5f", "#f1b870"];
  for (let i = 0; i < 14; i++) { const a = L / 14; let z = 0, k = i; while (z < L - .01) { const largo = Math.min(L - z, z === 0 ? 1.2 + (i * 37 % 5) * .42 : 2.8); l.pon(caja(a - .016, .1, largo - .016, .012), tablas[(k * 3 + i) % 5], [a * (i + .5), -.05, z + largo / 2]); z += largo; k++; } }
  const G = .26;
  // pared derecha con ventanal, pared izquierda color coral
  const pd = "#ffe9c9", v = { x0: 3.55, x1: 6.55, y0: 1.45, y1: 3.0 };
  l.pon(caja(v.x0 + G, ALTO, G, .02), pd, [(v.x0 - G) / 2, ALTO / 2, -G / 2]);
  l.pon(caja(L - v.x1, ALTO, G, .02), pd, [(v.x1 + L) / 2, ALTO / 2, -G / 2]);
  l.pon(caja(v.x1 - v.x0, v.y0, G, .001), pd, [(v.x0 + v.x1) / 2, v.y0 / 2, -G / 2]);
  l.pon(caja(v.x1 - v.x0, ALTO - v.y1, G, .001), pd, [(v.x0 + v.x1) / 2, (ALTO + v.y1) / 2, -G / 2]);
  l.pon(caja(G, ALTO, L, .02), CORAL, [-G / 2, ALTO / 2, L / 2]);
  // zócalo de madera, remate y listones
  l.pon(caja(L, .2, .07, .02), MIEL, [L / 2, .1, .035]).pon(caja(.07, .2, L, .02), MIEL, [.035, .1, L / 2]);
  l.pon(caja(L + .62, .3, .52, .07), MIEL, [L / 2 - .08, ALTO + .12, -.13]).pon(caja(.52, .3, L + .62, .07), MIEL, [-.13, ALTO + .12, L / 2 - .08]);
  l.pon(caja(.34, ALTO + .2, .34, .05), MIEL2, [L + .04, ALTO / 2 - .05, -.13]).pon(caja(.34, ALTO + .2, .34, .05), MIEL2, [-.13, ALTO / 2 - .05, L + .04]);
  for (let i = 0; i < 29; i++) l.pon(caja(.035, 1.0, .2, .012), "#f4735e", [.017, .7, .3 + i * .285]); // friso
  l.pon(caja(.09, .08, L, .02), PAPEL, [.045, 1.24, L / 2]);
  // marco de la ventana y cortinas
  for (const y of [v.y0, v.y1]) l.pon(caja(v.x1 - v.x0 + .24, .12, .4, .03), PAPEL, [(v.x0 + v.x1) / 2, y, -.1]);
  for (const x of [v.x0, 4.55, 5.55, v.x1]) l.pon(caja(.1, v.y1 - v.y0, .34, .03), PAPEL, [x, (v.y0 + v.y1) / 2, -.12]);
  l.pon(capsula(.03, 3.6), MIEL2, [5.05, 3.18, .16], [0, 0, CUARTO]);
  for (const s of [-1, 1]) for (let i = 0; i < 5; i++) l.pon(capsula(.085, 1.55), i % 2 ? "#ffcf5c" : MANGO, [5.05 + s * (1.36 + i * .12), 2.28, .14]);
  for (const [x, k] of [[3.95, 0], [6.15, 1]]) l.junta((() => { const m = lote(); maceta(m, 0, 0, .42, k); return m; })(), [x, v.y0 + .06, -.02]);

  // vidrio: el cielo de verdad es el de la página, que cambia con la hora
  const vidrio = new Mesh(new PlaneGeometry(v.x1 - v.x0, v.y1 - v.y0), new MeshBasicMaterial({ color: "#ffffff", transparent: true, opacity: .16 }));
  vidrio.position.set((v.x0 + v.x1) / 2, (v.y0 + v.y1) / 2, -.2);
  g.add(vidrio);

  // escritorios y sillas
  const color = { investigador: MENTA, redactor: AZUL, imagenes: "#ff8fb4", critico: "#2f3472", video: "#8b6bf2", analista: MANGO };
  const mesa = {};
  for (const [rol, p] of Object.entries(PUESTOS)) {
    const m = escritorio(color[rol]);
    mesa[rol] = m;
    l.junta(silla(color[rol]), [p.x, 0, p.z], p.ry);
    toca(p.x, p.z, .8, .7, .22);
  }
  const Y = .93;
  // investigador: globo terráqueo, lupa y mapa
  lustre.junta(lote().pon(bola(.2), AZUL, [0, .32, 0]).pon(bola(.203, 12), HOJA2, [.02, .34, .01], [.4, .8, 0], [.98, .7, .92]).pon(aro(.24, .018, Math.PI * 1.2), MANGO, [0, .32, 0], [0, 0, -.9])
    .pon(cilindro(.12, .14, .04), MIEL2, [0, .02, 0]).pon(cilindro(.02, .02, .12, 8), MIEL2, [0, .08, 0]), [3.15 + .55, Y, 1.85]);
  portatil(mesa.investigador, -.12, .03 + .915, -.05, 0);
  mesa.investigador.pon(aro(.1, .02), NOCHE, [-.6, .96, .12], [CUARTO, 0, 0]).pon(capsula(.02, .13), MANGO, [-.7, .96, .24], [CUARTO, 0, -.7]);
  // redactor: máquina de escribir, hojas y café
  mesa.redactor.junta(lote().pon(caja(.52, .16, .4, .05), "#ff6f61", [0, .08, 0]).pon(cilindro(.055, .055, .6, 16), NOCHE, [0, .2, .1], [0, 0, CUARTO]).pon(caja(.38, .34, .012, .004), PAPEL, [0, .34, .13], [.16, 0, 0])
    .pon(caja(.42, .03, .16, .01), CREMA, [0, .165, -.1], [-.2, 0, 0]), [-.12, .93, 0]);
  for (let i = 0; i < 5; i++) mesa.redactor.pon(caja(.3, .014, .38, .004), i % 2 ? CREMA : PAPEL, [.55, .945 + i * .015, .02], [0, i * .13 - .2, 0]);
  taza(mesa.redactor, -.62, .93, .12, MANGO);
  // imágenes: tabla de pinturas; el caballete va aparte porque muestra la foto de hoy
  mesa.imagenes.pon(torno([[0, 0], [.28, 0], [.3, .02], [.28, .04], [0, .04]]), MIEL2, [-.3, .93, .05], [0, 0, 0], [1, 1, .74]);
  [[-.44, .1, "#ff6f61"], [-.34, .17, MANGO], [-.2, .15, AZUL], [-.14, .04, MENTA], [-.46, -.02, "#8b6bf2"]].forEach(([x, z, k]) => mesa.imagenes.pon(bola(.05, 12), k, [x, .975, z], [0, 0, 0], [1, .5, 1]));
  mesa.imagenes.pon(torno([[0, 0], [.08, 0], [.09, .2], [.08, .2], [.07, .02], [0, .02]]), "#ffffff", [.2, .93, .2]);
  [[-.03, .0, AZUL], [.03, .02, "#ff6f61"], [0, -.03, MANGO]].forEach(([x, z, k], i) => mesa.imagenes.pon(cilindro(.013, .013, .34, 8), MIEL2, [.2 + x, 1.2, .2 + z], [z * 4, 0, -x * 5]).pon(capsula(.022, .04), k, [.2 + x * 2.6, 1.38, .2 + z * 2.6], [z * 4, 0, -x * 5]));
  // crítico: sello, hojas marcadas y timbre
  mesa.critico.pon(caja(.4, .02, .5, .006), PAPEL, [-.12, .94, .0], [0, .1, 0]);
  for (let i = 0; i < 4; i++) mesa.critico.pon(caja(.26 - (i % 2) * .07, .006, .022, .002), i === 1 ? "#f26b4e" : "#c9cde8", [-.12, .953, -.14 + i * .08], [0, .1, 0]);
  mesa.critico.pon(torno([[0, 0], [.09, 0], [.09, .06], [.035, .1], [.03, .2], [.065, .27], [0, .32]]), MIEL2, [.32, .93, .15]).pon(cilindro(.095, .095, .03), "#f26b4e", [.32, .945, .15]);
  taza(mesa.critico, .62, .93, .02, "#ff8fb4");
  lampara(mesa.critico, -.62, .93, .1, .6, MANGO);
  // video: monitor ancho, claqueta y micrófono
  mesa.video.pon(caja(.9, .54, .06, .03), NOCHE, [-.1, 1.32, .22]).pon(caja(.12, .2, .08, .02), NOCHE, [-.1, 1.02, .24]).pon(caja(.4, .03, .24, .012), NOCHE, [-.1, .945, .22]).pon(bola(.06, 14), MANGO, [-.1, 1.33, .252], [0, 0, 0], [1, 1, .3]);
  mesa.video.junta(lote().pon(caja(.34, .24, .03, .01), NOCHE, [0, .12, 0]).pon(caja(.34, .06, .03, .01), PAPEL, [.02, .29, 0], [0, 0, .22]), [.6, .93, .16], -.3);
  // analista: calculadora y torre de bloques
  portatil(mesa.analista, -.15, .945, -.05, 0, "#ffffff");
  [[.3, "#ff6f61"], [.44, AZUL], [.6, MENTA]].forEach(([al, k], i) => mesa.analista.pon(caja(.12, al, .12, .025), k, [.38 + i * .16, .93 + al / 2, .14]));
  taza(mesa.analista, -.62, .93, .14, AZUL);
  for (const [rol, p] of Object.entries(PUESTOS)) {
    const dx = Math.sin(p.ry) * .88, dz = Math.cos(p.ry) * .88;
    l.junta(mesa[rol], [p.x + dx, 0, p.z + dz], p.ry);
    toca(p.x + dx, p.z + dz, p.ry ? 1.0 : 1.75, p.ry ? 1.75 : 1.0, .42);
  }

  // rincón: librero alto con planta y trofeo
  l.pon(caja(1.3, 2.62, .06, .02), "#a8642a", [.98, 1.31, .05]);
  for (const x of [.36, 1.6]) l.pon(caja(.08, 2.62, .5, .025), MIEL2, [x, 1.31, .27]);
  for (let i = 0; i < 5; i++) l.pon(caja(1.24, .07, .48, .02), MIEL2, [.98, .16 + i * .6, .27]);
  libros(l, .44, .2, .3, 0, surtido(7)); libros(l, .44, .8, .3, 0, surtido(5, 2)); libros(l, .6, 1.4, .3, 0, surtido(8, 5)); libros(l, .44, 2.0, .3, 0, surtido(4, 1));
  lustre.pon(torno([[0, 0], [.1, 0], [.1, .05], [.03, .1], [.03, .16], [.12, .26], [.13, .4], [.11, .4], [0, .24]]), MANGO, [1.36, .8, .34]);
  lustre.pon(bola(.13), "#8b6bf2", [1.3, 2.2, .34]).pon(aro(.2, .02), MANGO, [1.3, 2.2, .34], [1.2, .3, 0], [1, 1, .5]);
  toca(.98, .42, 1.5, .8, .45);
  maceta(l, .62, 1.62, .95, 0); toca(.62, 1.62, .8, .8, .3);
  maceta(l, 8.05, 2.55, .8, 1); toca(8.05, 2.55, .6, .6, .3);
  maceta(l, .55, 8.25, .8, 1); toca(.55, 8.25, .6, .6, .3);

  // alfombra redonda con anillos, como un sistema solar
  [[2.15, "#2f3472"], [2.0, "#3f48a0"], [1.5, "#5a6cf0"], [1.38, "#3f48a0"], [.88, "#8fa2ff"], [.78, "#3f48a0"]].forEach(([r, k], i) => l.pon(cilindro(r, r, .03, 64), k, [4.6, .012 + i * .004, 5.2]));
  [[2.02, .7, MANGO, .11], [1.44, 2.5, CORAL, .09], [1.44, 5.3, MENTA, .1], [.83, 4.2, "#ff8fb4", .07], [2.02, 3.9, "#ffffff", .08]].forEach(([r, a, k, t]) => l.pon(cilindro(t, t, .02, 20), k, [4.6 + Math.cos(a) * r, .048, 5.2 + Math.sin(a) * r]));

  // tu escritorio: ovalado, con la bandeja donde caen las propuestas
  l.pon(cilindro(1, 1, .1, 48), PAPEL, [BANDEJA.x, .84, BANDEJA.z], [0, Math.PI / 4, 0], [1.15, 1, .72]);
  l.pon(cilindro(1, 1, .04, 48), MIEL2, [BANDEJA.x, .775, BANDEJA.z], [0, Math.PI / 4, 0], [1.1, 1, .68]);
  l.pon(torno([[0, 0], [.46, 0], [.46, .05], [.16, .14], [.13, .5], [.24, .76], [0, .76]]), MIEL, [BANDEJA.x, 0, BANDEJA.z]);
  toca(BANDEJA.x, BANDEJA.z, 1.7, 1.7, .34);
  const caben = lote().pon(caja(.72, .04, .92, .02), CORAL, [0, .02, 0]);
  for (const s of [-1, 1]) caben.pon(caja(.04, .16, .92, .015), CORAL, [s * .35, .08, 0]);
  caben.pon(caja(.72, .16, .04, .015), CORAL, [0, .08, -.45]);
  l.junta(caben, [BANDEJA.x + .12, .89, BANDEJA.z - .12], Math.PI / 4);
  taza(l, BANDEJA.x - .62, .89, BANDEJA.z + .3, MENTA);

  // mostrador de pedidos: caja registradora, cajas de regalo, globos
  const M = MOSTRADOR;
  l.pon(caja(2.0, .95, .75, .06), CREMA, [M.x, .475, M.z]).pon(caja(2.16, .1, .92, .05), MIEL, [M.x, 1.0, M.z]);
  for (let i = 0; i < 9; i++) l.pon(caja(.05, .78, .04, .015), MIEL, [M.x - .88 + i * .22, .47, M.z + .38]);
  toca(M.x, M.z, 2.3, 1.05, .42);
  l.junta(lote().pon(caja(.56, .16, .46, .04), "#54c4e8", [0, .08, 0]).pon(caja(.5, .22, .06, .03), "#54c4e8", [0, .26, .08], [-.35, 0, 0]).pon(caja(.22, .15, .05, .02), NOCHE, [.1, .42, -.1], [0, 0, 0]), [M.x - .6, 1.05, M.z], Math.PI);
  // impresora grande en su mueble
  l.pon(caja(1.05, .62, .8, .05), MENTA, [7.75, .31, 4.35]).pon(caja(.95, .5, .72, .07), "#e8ebff", [7.75, .9, 4.35]).pon(caja(.7, .05, .5, .02), "#c3c9ea", [7.75, 1.16, 4.35]).pon(caja(.05, .16, .5, .02), NOCHE, [7.27, .88, 4.35]).pon(caja(.3, .015, .44, .004), PAPEL, [7.13, .82, 4.35], [0, 0, .12]).pon(caja(.05, .05, .2, .01), MANGO, [7.27, 1.06, 4.15]);
  toca(7.7, 4.35, 1.2, 1.0, .4);

  // cosas en las paredes
  const cuadro = (p, w, h, k, eje) => l.pon(eje ? caja(.07, h, w, .02) : caja(w, h, .07, .02), k, p);
  cuadro([2.42, 2.45, .035], 1.42, 1.05, MIEL2, 0);          // mapa del investigador
  cuadro([.035, 2.42, 3.15], 1.6, 1.15, PAPEL, 1);           // pizarra del analista
  cuadro([.035, 2.42, 5.25], 1.6, 1.0, NOCHE, 1);            // pantalla del video
  cuadro([.035, 2.5, 7.0], .74, .94, MANGO, 1); cuadro([.035, 2.28, 7.9], .56, .56, MENTA, 1); // lo que ya aprobó el crítico
  const pegar = (w, h, p, eje, pintar) => { const c = cartel(w, h, lienzo(w * 220, h * 220, pintar), MeshStandardMaterial); if (eje) c.rotation.y = CUARTO; c.position.set(...p); c.receiveShadow = true; g.add(c); return c; };
  pegar(1.28, .91, [2.42, 2.45, .073], 0, (x, w, h) => { // mapa con ruta
    x.fillStyle = "#9fe0f2"; x.fillRect(0, 0, w, h); x.fillStyle = "#8fd6a4";
    for (const [a, b, c, d, r] of [[60, 60, 58, 34, .4], [96, 128, 30, 50, -.3], [190, 70, 60, 40, 0], [236, 140, 34, 28, .5]]) { x.beginPath(); x.ellipse(a, b, c, d, r, 0, 7); x.fill(); }
    x.strokeStyle = "#ff6f61"; x.lineWidth = 5; x.setLineDash([9, 9]); x.beginPath(); x.moveTo(52, 70); x.quadraticCurveTo(140, 10, 214, 76); x.stroke(); x.setLineDash([]);
    x.fillStyle = "#ff6f61"; x.beginPath(); x.arc(216, 78, 11, 0, 7); x.fill(); x.fillStyle = "#231c3d"; x.beginPath(); x.arc(52, 70, 8, 0, 7); x.fill();
  });
  pegar(1.48, 1.03, [.073, 2.42, 3.15], 1, (x, w, h) => { // barras y una línea que sube
    x.fillStyle = "#fffaf0"; x.fillRect(0, 0, w, h);
    [[.3, "#ff8fb4"], [.45, "#4f8df5"], [.38, "#ffc22e"], [.62, "#35b28c"], [.8, "#ff6f61"]].forEach(([a, k], i) => { x.fillStyle = k; x.beginPath(); x.roundRect(34 + i * 54, h - 28 - a * 160, 36, a * 160, 8); x.fill(); });
    x.strokeStyle = "#231c3d"; x.lineWidth = 6; x.lineCap = x.lineJoin = "round"; x.beginPath(); x.moveTo(40, 126); x.lineTo(108, 92); x.lineTo(162, 104); x.lineTo(216, 58); x.lineTo(286, 26); x.stroke();
  });
  const pantalla = pegar(1.48, .88, [.073, 2.42, 5.25], 1, (x, w, h) => { // reproductor
    const d = x.createLinearGradient(0, 0, w, h); d.addColorStop(0, "#ff8f6b"); d.addColorStop(1, "#ffc22e"); x.fillStyle = d; x.fillRect(0, 0, w, h);
    x.fillStyle = "#ffffff"; x.beginPath(); x.arc(w / 2, h / 2 - 8, 40, 0, 7); x.fill(); x.fillStyle = "#231c3d"; x.beginPath(); x.moveTo(w / 2 - 12, h / 2 - 28); x.lineTo(w / 2 + 22, h / 2 - 8); x.lineTo(w / 2 - 12, h / 2 + 12); x.fill();
    x.fillStyle = "rgba(255,255,255,.5)"; x.fillRect(24, h - 26, w - 48, 8); x.fillStyle = "#fff"; x.fillRect(24, h - 26, (w - 48) * .4, 8);
  });
  pantalla.material.emissive.set("#ffffff"); pantalla.material.emissiveMap = pantalla.material.map; pantalla.material.emissiveIntensity = .35;
  pegar(.6, .8, [.073, 2.5, 7.0], 1, (x, w, h) => { x.fillStyle = "#ffe3ec"; x.fillRect(0, 0, w, h); for (let i = 0; i < 6; i++) { x.fillStyle = "#e8447a"; x.beginPath(); x.ellipse(w / 2 + Math.cos(i) * 26, h * .36 + Math.sin(i) * 26, 21, 15, i, 0, 7); x.fill(); } x.fillStyle = "#ffc22e"; x.beginPath(); x.arc(w / 2, h * .36, 15, 0, 7); x.fill(); x.fillStyle = "#35b28c"; x.fillRect(w / 2 - 4, h * .58, 8, h * .36); });
  pegar(.44, .44, [.073, 2.28, 7.9], 1, (x, w, h) => { x.fillStyle = "#e9fbf3"; x.fillRect(0, 0, w, h); x.strokeStyle = "#35b28c"; x.lineWidth = 14; x.lineCap = x.lineJoin = "round"; x.beginPath(); x.moveTo(24, 50); x.lineTo(42, 68); x.lineTo(74, 30); x.stroke(); });
  // rótulo sobre la pared
  l.pon(caja(3.9, .82, .2, .1), "#2f3472", [5.05, ALTO + .74, -.13]).pon(caja(.12, .3, .1, .02), MIEL2, [3.6, ALTO + .3, -.13]).pon(caja(.12, .3, .1, .02), MIEL2, [6.5, ALTO + .3, -.13]);
  const rotulo = cartel(3.7, .62, lienzo(1184, 198, (x, w, h) => {
    x.clearRect(0, 0, w, h); x.font = "800 148px Gabarito, system-ui, sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillStyle = "#ffc22e"; x.letterSpacing = "2px"; x.fillText("Multiplanet", w / 2, h / 2 + 4);
  }), MeshBasicMaterial, { transparent: true });
  rotulo.position.set(5.05, ALTO + .74, -.02); g.add(rotulo);
  // focos colgados en la pared coral
  const focos = lote();
  for (let i = 0; i <= 14; i++) { const t = i / 14, z = .5 + t * 7.8, y = ALTO - .16 - Math.abs(Math.sin(t * Math.PI * 3)) * .2; focos.pon(bola(.055, 10), "#fff3c4", [.12, y - .07, z]); l.pon(cilindro(.022, .022, .05, 6), NOCHE, [.12, y, z]); }
  const luces = focos.malla(new MeshStandardMaterial({ vertexColors: true, emissive: "#ffcf5c", emissiveIntensity: .15 }), false);
  g.add(luces);
  // reloj
  l.pon(cilindro(.36, .36, .08, 36), MANGO, [7.5, 2.72, .04], [CUARTO, 0, 0]).pon(cilindro(.3, .3, .1, 36), PAPEL, [7.5, 2.72, .04], [CUARTO, 0, 0]);

  const fijo = l.malla(), lus = lustre.malla(brillo);
  fijo.name = "fijo";
  g.add(fijo, lus);

  // sombras de contacto pintadas una vez: dan peso a los muebles sin costarle nada al celular
  const px = 64, sombra = lienzo(L * px, L * px, (x) => {
    x.filter = `blur(${px * .16}px)`;
    for (const [cx, cz, w, d, f] of contactos) { x.fillStyle = `rgba(92,38,20,${f})`; x.fillRect((cx - w / 2) * px, (cz - d / 2) * px, w * px, d * px); }
    x.filter = "none";
    for (const [a, b] of [[[0, 0, px * 1.1, 0], [0, 0, px * 1.1, L * px]], [[0, 0, 0, px * 1.1], [0, 0, L * px, px * 1.1]]]) { const d = x.createLinearGradient(...a); d.addColorStop(0, "rgba(92,38,20,.3)"); d.addColorStop(1, "rgba(92,38,20,0)"); x.fillStyle = d; x.fillRect(...b); }
  });
  const suelo = cartel(L, L, sombra, MeshBasicMaterial, { transparent: true, depthWrite: false });
  suelo.rotation.x = -CUARTO; suelo.position.set(L / 2, .055, L / 2); suelo.renderOrder = 1;
  g.add(suelo);
  return { grupo: g, luces, pantalla };
}

/** Caballete con la foto de hoy. */
export function caballete() {
  const g = new Group(), m = lote();
  for (const s of [-1, 1]) m.pon(capsula(.032, 1.75), MIEL2, [s * .28, .92, 0], [.12, 0, -s * .12]);
  m.pon(capsula(.032, 1.6), MIEL2, [0, .82, -.34], [-.3, 0, 0]).pon(caja(.86, .06, .16, .02), MIEL2, [0, .72, .09]).pon(caja(.92, .92, .05, .015), PAPEL, [0, 1.22, .04], [-.1, 0, 0]);
  g.add(m.malla());
  const tela = cartel(.84, .84, lienzo(256, 256, (x) => { x.fillStyle = "#bfe9f7"; x.fillRect(0, 0, 256, 256); x.fillStyle = "#ffc22e"; x.beginPath(); x.arc(190, 66, 30, 0, 7); x.fill(); x.fillStyle = "#35b28c"; x.beginPath(); x.ellipse(80, 262, 170, 90, 0, 0, 7); x.fill(); x.fillStyle = "#55c07c"; x.beginPath(); x.ellipse(220, 270, 130, 70, 0, 0, 7); x.fill(); x.fillStyle = "#ff6f61"; for (const [a, b] of [[70, 170], [104, 190], [46, 196]]) { x.beginPath(); x.arc(a, b, 13, 0, 7); x.fill(); } }));
  tela.position.set(0, 1.222, .07); tela.rotation.x = -.1;
  g.add(tela);
  return Object.assign(g, { tela });
}

export function gatoEnAspiradora() {
  const g = new Group(), a = lote(), k = lote(), NAR = "#ff9d42", NAR2 = "#ffc787";
  a.pon(cilindro(.36, .38, .13, 36), "#ffffff", [0, .09, 0]).pon(cilindro(.3, .3, .03, 36), "#54c4e8", [0, .16, 0]).pon(caja(.3, .07, .06, .02), NOCHE, [0, .08, .34]);
  k.pon(torno([[0, 0], [.2, .02], [.23, .12], [.16, .3], [0, .36]]), NAR, [0, .17, -.05], [0, 0, 0], [.95, 1, 1.05]).pon(bola(.17), NAR, [0, .58, .06], [0, 0, 0], [1.08, .94, .95]);
  for (const s of [-1, 1]) k.pon(cono(.07, .13, 4), NAR, [s * .1, .74, .05], [0, .78, -s * .22]).pon(bola(.022, 10), NOCHE, [s * .065, .6, .215], [0, 0, 0], [1, 1.2, .5]).pon(bola(.055, 12), NAR2, [s * .07, .2, .14], [0, 0, 0], [1, .7, 1.2]);
  k.pon(bola(.06, 12), NAR2, [0, .545, .2], [0, 0, 0], [1.2, .8, .7]).pon(bola(.018, 8), "#ff6f8d", [0, .572, .245]).pon(bola(.12, 14), NAR2, [0, .34, .1], [0, 0, 0], [.9, 1.1, .7]);
  const cola = lote().pon(capsula(.045, .3), NAR, [0, .17, 0]).pon(bola(.052, 10), NAR2, [0, .36, 0]).malla();
  cola.position.set(0, .22, -.22); cola.rotation.x = -.7;
  g.add(a.malla(brillo), k.malla(), cola);
  return Object.assign(g, { cola });
}
export { caja, cilindro, bola, lote, brillo, capsula, cono, torno, aro };
