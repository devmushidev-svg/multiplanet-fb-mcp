// Piezas para armar cosas: todo lo que no se mueve se junta en una sola malla con color por vértice, para que un
// celular modesto dibuje la oficina entera con pocas llamadas.
import {
  BufferAttribute, CapsuleGeometry, Color, ConeGeometry, CylinderGeometry, Euler, LatheGeometry, Matrix4, Mesh,
  MeshStandardMaterial, Quaternion, SphereGeometry, TorusGeometry, Vector2, Vector3,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export const barro = new MeshStandardMaterial({ vertexColors: true, roughness: 0.78, metalness: 0 });
export const brillo = new MeshStandardMaterial({ vertexColors: true, roughness: 0.32, metalness: 0.02 });

export const caja = (w, h, d, r = 0.05) => new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2.01, h / 2.01, d / 2.01));
export const cilindro = (a, b, h, n = 28) => new CylinderGeometry(a, b, h, n);
export const bola = (r, n = 24) => new SphereGeometry(r, n, Math.round(n * 0.7));
export const aro = (r, t, arco = Math.PI * 2, n = 32) => new TorusGeometry(r, t, 10, n, arco);
export const capsula = (r, l) => new CapsuleGeometry(r, l, 6, 16);
export const cono = (r, h, n = 24) => new ConeGeometry(r, h, n);
export const torno = (puntos, n = 32) => new LatheGeometry(puntos.map(([x, y]) => new Vector2(x, y)), n);

const m = new Matrix4(), q = new Quaternion(), e = new Euler(), c = new Color();

export class Lote {
  constructor() { this.geos = []; }
  pon(geo, color, [x, y, z] = [0, 0, 0], [rx, ry, rz] = [0, 0, 0], s = 1) {
    const g = geo.index ? geo.toNonIndexed() : geo.clone();
    for (const k of Object.keys(g.attributes)) if (k !== "position" && k !== "normal") g.deleteAttribute(k);
    const esc = Array.isArray(s) ? new Vector3(...s) : new Vector3(s, s, s);
    g.applyMatrix4(m.compose(new Vector3(x, y, z), q.setFromEuler(e.set(rx, ry, rz)), esc));
    const n = g.attributes.position.count, a = new Float32Array(n * 3);
    c.set(color);
    for (let i = 0; i < n; i++) c.toArray(a, i * 3);
    g.setAttribute("color", new BufferAttribute(a, 3));
    this.geos.push(g);
    return this;
  }
  /** Mete otro lote ya armado, movido y girado (sirve para repetir muebles). */
  junta(lote, [x, y, z] = [0, 0, 0], ry = 0, s = 1) {
    const mat = new Matrix4().compose(new Vector3(x, y, z), new Quaternion().setFromEuler(new Euler(0, ry, 0)), new Vector3(s, s, s));
    for (const g of lote.geos) this.geos.push(g.clone().applyMatrix4(mat));
    return this;
  }
  malla(material = barro, sombra = true) {
    const malla = new Mesh(mergeGeometries(this.geos), material);
    malla.castShadow = malla.receiveShadow = sombra;
    return malla;
  }
}
export const lote = () => new Lote();
