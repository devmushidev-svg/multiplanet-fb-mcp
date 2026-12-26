// La oficina viva. Lee el estado de la página (data-estado) y lo refresca; nunca decide nada: solo lo muestra.
import {
  Color, DirectionalLight, Group, HemisphereLight, MathUtils, NeutralToneMapping, OrthographicCamera, PCFSoftShadowMap, PointLight, Scene,
  SRGBColorSpace, TextureLoader, Vector3, WebGLRenderer,
} from "three";
import { BANDEJA, DE_PIE, L, MOSTRADOR, PUESTOS as ESCRITORIOS, caballete, construir, gatoEnAspiradora } from "./cuarto.js";
import { agente } from "./gente.js";
import { aro, bola, brillo, caja, cilindro, cono, lote } from "./piezas.js";

const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
const LUZ = { // cielo, suelo, fuerza del ambiente, sol, fuerza, interiores
  alba: ["#ffe6d2", "#ff9f7a", 1.75, "#ffc48a", 2.3, .5], dia: ["#fff8ee", "#ffc39a", 2.05, "#fff1d6", 2.7, 0],
  tarde: ["#ffdcc4", "#ff8d6b", 1.6, "#ffab5e", 2.6, .7], noche: ["#d9d4ff", "#c08ab8", 1.75, "#a9b4ff", 1.0, 1.7],
};
const SIGUE = { investigador: "redactor", redactor: "imagenes", imagenes: "critico", critico: "bandeja", video: "bandeja", analista: "redactor", atencion: "pedidos" };
const PUESTOS = { ...ESCRITORIOS, ...DE_PIE };
const suave = (a, b, k, dt) => MathUtils.damp(a, b, k, dt);

class Oficina {
  constructor(caja_) {
    this.caja = caja_;
    this.estado = JSON.parse(caja_.dataset.estado);
    this.r = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power", preserveDrawingBuffer: caja_.hasAttribute("data-foto") });
    Object.assign(this.r.shadowMap, { enabled: true, type: PCFSoftShadowMap, autoUpdate: false });
    this.r.toneMapping = NeutralToneMapping;
    this.r.toneMappingExposure = 1.08;
    this.lienzo = this.r.domElement;
    this.lienzo.setAttribute("aria-hidden", "true");
    caja_.querySelector(".oficina-escena").prepend(this.lienzo);
    this.escena = new Scene();
    this.cam = new OrthographicCamera(-1, 1, 1, -1, -60, 120);
    this.foco = null; this.giro = 0; this.giroMeta = 0; this.t = 0; this.cuadro = 0; this.vuelos = [];
    this.mira = new Vector3(L / 2, 1.55, L / 2); this.zoom = 1; this.lento = 0;
    this.armar();
    this.medir();
    this.poner(this.estado, true);
    new ResizeObserver(() => this.medir()).observe(caja_.querySelector(".oficina-escena"));
    new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; this.seguir(); }).observe(caja_);
    document.addEventListener("visibilitychange", () => this.seguir());
    this.eventos();
    this.visible = true;
    this.dibujar(0.016);
    caja_.classList.add("lista");
    this.seguir();
    setInterval(() => this.hablar(), 3400);
    if (caja_.dataset.fuente) setInterval(() => this.refrescar(), 15000);
  }

  armar() {
    const s = this.escena, c = construir();
    Object.assign(this, { cuarto: c, gente: {}, papeles: [], regalos: [] });
    s.add(c.grupo);
    for (const [rol, p] of Object.entries(PUESTOS)) {
      const a = agente(rol, { sentado: !DE_PIE[rol] });
      a.position.set(p.x, .56, p.z); a.rotation.y = p.ry;
      a.fase = Object.keys(this.gente).length * 1.7; a.animo = "libre"; a.k = { duerme: 0, trabaja: 0, hecho: 0, falla: 0, salto: 0 };
      s.add(a); this.gente[rol] = a;
    }
    this.tela = caballete(); this.tela.position.set(8.02, 0, 3.4); this.tela.rotation.y = .5; s.add(this.tela);
    this.gato = gatoEnAspiradora(); this.gato.position.set(2.7, .05, 7.6); s.add(this.gato); this.rumbo = new Vector3(3.6, .05, 8.1);
    for (let i = 0; i < 9; i++) { // las propuestas que esperan en tu bandeja
      const p = lote().pon(caja(.6, .03, .78, .006), i % 3 === 1 ? "#ffe9c4" : "#ffffff").pon(caja(.44, .004, .3, .002), ["#ff8fb4", "#54c4e8", "#ffc22e"][i % 3], [0, .017, -.16]).pon(caja(.44, .004, .04, .002), "#c9cde8", [0, .017, .12]).pon(caja(.3, .004, .04, .002), "#c9cde8", [-.07, .017, .22]).malla();
      p.position.set(BANDEJA.x + .12, .945 + i * .034, BANDEJA.z - .12); p.rotation.y = Math.PI / 4 + Math.sin(i * 5) * .12; p.visible = false; s.add(p); this.papeles.push(p);
    }
    const tono = [["#ff6f61", "#ffffff"], ["#54c4e8", "#ffc22e"], ["#ffc22e", "#ff6f61"], ["#8b6bf2", "#ffd1e0"], ["#35b28c", "#ffffff"], ["#ff8fb4", "#2f3472"]];
    [[-.02, 0, .44, .3], [.55, .1, .5, .4], [.02, 0, .34, .24, .3], [.58, .08, .38, .26, .4], [.95, 1.3, .6, .5, -1.05], [.3, 1.25, .5, .4, -1.05]].forEach(([x, z, w, al, y = 0], i) => { // los pedidos por entregar
      const [a, b] = tono[i], g = lote().pon(caja(w, al, w, .03), a, [0, al / 2, 0]).pon(caja(w * .2, al + .01, w + .012, .01), b, [0, al / 2, 0]).pon(caja(w + .012, al + .01, w * .2, .01), b, [0, al / 2, 0]);
      for (const d of [-1, 1]) g.pon(aro(w * .15, w * .05, 6.3, 14), b, [d * w * .13, al + w * .1, 0], [0, 0, d * .5]);
      const m = g.malla(brillo); m.position.set(MOSTRADOR.x + x, 1.05 + y, MOSTRADOR.z + z); m.rotation.y = i * .35; m.visible = false; s.add(m); this.regalos.push(m);
    });
    // nubes y planetas alrededor: van pegados a la cámara para que siempre enmarquen
    this.fondo = new Group(); s.add(this.fondo); this.nubes = [];
    const nube = (e) => { const n = lote(); [[0, 0, .5], [.55, -.08, .38], [-.55, -.1, .4], [.25, .28, .36], [-.25, .22, .32], [.95, -.2, .22], [-.92, -.2, .24]].forEach(([x, y, k]) => n.pon(bola(k, 18), "#ffffff", [x, y, 0], [0, 0, 0], [1, .86, .7])); const m = n.malla(undefined, false); m.scale.setScalar(e); return m; };
    for (const [x, y, z, e] of [[-.44, -.36, 26, 1.05], [.4, -.42, 26, 1.35], [.1, -.53, 26, 1.0], [-.4, .3, -30, .75], [.43, .2, -30, .6]]) { const n = nube(e); n.userData = { x, y, z }; this.fondo.add(n); this.nubes.push(n); }
    // luces
    this.ambiente = new HemisphereLight(); this.sol = new DirectionalLight(); this.lampara = new PointLight("#ffb84d", 0, 9, 1.4);
    this.sol.position.set(10.5, 13, 11); this.sol.target.position.set(L / 2, 0, L / 2); this.sol.castShadow = true; this.sol.shadow.mapSize.set(2048, 2048);
    Object.assign(this.sol.shadow.camera, { left: -8.5, right: 8.5, top: 8, bottom: -8, near: 1, far: 40 }); Object.assign(this.sol.shadow, { bias: -.0004, normalBias: .035 });
    this.lampara.position.set(3.4, 3.1, 3.4);
    s.add(this.ambiente, this.sol, this.sol.target, this.lampara);
    this.luz = null;
    // aviones de papel
    this.aviones = Array.from({ length: 5 }, () => { const a = lote().pon(cono(.16, .5, 3), "#ffffff", [0, 0, 0], [Math.PI / 2, 0, 0], [1.4, .35, 1]).pon(cono(.05, .5, 3), "#ffc22e", [0, -.05, 0], [Math.PI / 2, 0, 0], [.6, 1.6, 1]).malla(undefined, false); a.visible = false; s.add(a); return a; });
  }

  // -- estado ------------------------------------------------------------------------------
  poner(e, callado) {
    for (const [rol, a] of Object.entries(this.gente)) {
      const n = e.agentes[rol] || { estado: "duerme" };
      if (!callado && a.animo !== n.estado) { a.k.salto = 1; if (n.estado === "hecho") this.volar(rol, SIGUE[rol]); }
      a.animo = n.estado;
      const b = this.caja.querySelector(`[data-rol="${rol}"]`);
      if (b) { b.dataset.animo = n.estado; b.querySelector("small").textContent = n.dice; }
    }
    const poner_n = (lista, n) => lista.forEach((p, i) => { p.visible = i < n; });
    if (callado) poner_n(this.papeles, e.bandeja); else setTimeout(() => poner_n(this.papeles, this.estado.bandeja), 1300);
    poner_n(this.regalos, e.pedidos);
    for (const [k, v] of [["bandeja", e.bandeja], ["pedidos", e.pedidos]]) { const b = this.caja.querySelector(`[data-lugar="${k}"] b`); if (b) b.textContent = v; }
    if (e.foto && e.foto !== this.foto) { this.foto = e.foto; new TextureLoader().load(e.foto, (t) => { t.colorSpace = SRGBColorSpace; const i = t.image, k = i.width / i.height; if (k > 1) { t.repeat.x = 1 / k; t.offset.x = (1 - 1 / k) / 2; } else { t.repeat.y = k; t.offset.y = (1 - k) / 2; } this.tela.tela.material.map = t; this.tela.tela.material.needsUpdate = true; this.una(); }); }
    this.hora(e.hora, callado);
    this.estado = e;
    this.una();
  }
  hora(h, ya) {
    this.caja.dataset.hora = h;
    const [c, s, f, k, fs, i] = LUZ[h];
    this.meta = { c: new Color(c), s: new Color(s), f, k: new Color(k), fs, i };
    if (ya || !this.luz) this.luz = { c: this.meta.c.clone(), s: this.meta.s.clone(), f, k: this.meta.k.clone(), fs, i };
  }
  async refrescar() {
    if (document.hidden || !this.visible || this.simulando) return;
    try { const r = await fetch(this.caja.dataset.fuente, { headers: { Accept: "application/json" } }); if (r.ok && !r.redirected) this.poner(await r.json()); } catch { /* sin conexión: queda lo último */ }
  }
  /** De a uno, para que los globos no se tapen: primero los que trabajan o tienen un problema. */
  hablar() {
    if (this.foco || this.simulando || document.hidden || !this.visible) return;
    const e = this.estado.agentes, ocupados = Object.keys(e).filter((r) => ["trabaja", "falla"].includes(e[r].estado)), quienes = ocupados.length ? ocupados : Object.keys(e).filter((r) => e[r].estado !== "libre");
    this.turno = ((this.turno ?? -1) + 1) % (quienes.length || 1);
    this.voz(quienes[this.turno]);
  }
  voz(rol) { for (const b of this.caja.querySelectorAll("[data-rol]")) b.classList.toggle("habla", b.dataset.rol === rol); }
  punto(quien, alto = 1.75) {
    if (quien === "bandeja") return new Vector3(BANDEJA.x + .12, 1.15, BANDEJA.z - .12);
    if (quien === "pedidos") return new Vector3(MOSTRADOR.x - .2, .42, MOSTRADOR.z + .5); // al frente, para no taparle la cara a quien atiende
    const p = PUESTOS[quien];
    return new Vector3(p.x, .56 + alto, p.z);
  }
  volar(de, a) {
    if (quieto || !a) return;
    const libre = this.aviones.find((x) => !x.visible);
    if (libre) this.vuelos.push({ m: libre, a: this.punto(de, .9), b: this.punto(a, .9), t: 0 });
  }

  // -- cámara ------------------------------------------------------------------------------
  medir() {
    const e = this.caja.querySelector(".oficina-escena"), w = e.clientWidth, h = e.clientHeight;
    if (!w || !h) return;
    this.w = w; this.h = h;
    this.r.setPixelRatio(this.caja.hasAttribute("data-foto") ? devicePixelRatio : Math.min(devicePixelRatio, this.lento > 2 ? 1 : 2));
    this.r.setSize(w, h, false);
    const compu = matchMedia("(min-width: 900px)").matches, aire = +this.caja.dataset.aire || 0, alto = aire && (compu ? 90 : aire), pie = aire && (compu ? 60 : 74); // lo que tapan el saludo y los botones
    this.base = Math.max(compu ? 13.6 : 12.5, (10.3 / (h - alto - pie)) * w); // ancho del mundo a la vista: que quepa a lo ancho y a lo alto
    this.sube = ((alto - pie) / 2) / w * this.base;
    this.una();
  }
  camara(dt) {
    const f = this.foco && this.punto(this.foco, .8), ancho = this.base * (f ? Math.max(.4, Math.min(.62, 430 / this.w)) : 1);
    const meta = f || new Vector3(L / 2, 1.5, L / 2);
    const k = quieto || dt > .5 ? 1e3 : 5;
    for (const e of "xyz") this.mira[e] = suave(this.mira[e], meta[e], k, dt);
    this.ancho = suave(this.ancho ?? ancho, ancho, k, dt);
    this.subida = suave(this.subida ?? this.sube, f ? -this.ancho * .06 : this.sube, k, dt);
    this.giro = suave(this.giro, this.giroMeta, 6, dt);
    const a = Math.PI / 4 + this.giro, asp = this.w / this.h, c = this.cam, W = this.ancho, H = W / asp;
    c.left = -W / 2; c.right = W / 2; c.top = H / 2 + this.subida; c.bottom = -H / 2 + this.subida;
    c.position.set(this.mira.x + Math.sin(a) * 14, this.mira.y + 8.6, this.mira.z + Math.cos(a) * 14);
    c.lookAt(this.mira); c.updateProjectionMatrix(); c.updateMatrixWorld();
    this.fondo.position.copy(c.position); this.fondo.quaternion.copy(c.quaternion);
    this.nubes.forEach((n, i) => { const u = n.userData; n.position.set(u.x * this.base * 1.02 + Math.sin(this.t * .12 + i * 2) * .35, u.y * Math.min(this.base / asp, 12.5) + (u.y > 0 ? this.sube * 1.2 : .2) + Math.sin(this.t * .3 + i) * .06, u.z); });
  }
  etiquetas() {
    const v = new Vector3();
    for (const b of this.caja.querySelectorAll("[data-rol],[data-lugar]")) {
      v.copy(this.punto(b.dataset.rol || b.dataset.lugar, 1.98)).project(this.cam);
      const x = (v.x + 1) / 2 * this.w, globo = b.firstElementChild;
      if (b.dataset.rol && b.matches(".habla,.elegido")) { const m = globo.offsetWidth / 2 + 10; globo.style.setProperty("--corre", `${(MathUtils.clamp(x, m, this.w - m) - x).toFixed(1)}px`); }
      b.style.transform = `translate(${x.toFixed(1)}px,${((1 - v.y) / 2 * this.h).toFixed(1)}px)`;
    }
  }

  // -- movimiento --------------------------------------------------------------------------
  animar(a, dt) {
    const { cuerpo, cabeza, ojos, boca, brazos } = a.partes, t = this.t + a.fase, k = a.k, e = a.animo;
    for (const x of ["duerme", "trabaja", "hecho", "falla"]) k[x] = suave(k[x], e === x ? 1 : 0, 5, dt);
    k.salto = Math.max(0, k.salto - dt * 1.6);
    const parpado = (t % 4.3) < .13 ? .08 : 1, tec = Math.sin(t * 13), otro = Math.sin(t * 13 + 2.2);
    cuerpo.position.y = Math.sin(k.salto * Math.PI) * .34 + Math.sin(t * 2) * .012 + k.trabaja * Math.abs(Math.sin(t * 6.5)) * .02;
    cuerpo.scale.set(1 - Math.sin(k.salto * 6.3) * .05, 1 + Math.sin(t * 2) * .012 + Math.sin(k.salto * 6.3) * .07, 1);
    cabeza.rotation.set(k.duerme * .42 + k.trabaja * .16 + Math.sin(t * 2) * .02 * (1 - k.duerme), (Math.sin(t * .5) * .42 + Math.sin(t * .23) * .2) * (1 - k.trabaja) * (1 - k.duerme) * (1 - k.falla) + k.trabaja * Math.sin(t * 1.4) * .16 + k.falla * Math.sin(t * 7) * .22, k.duerme * .16 + k.hecho * Math.sin(t * 2.4) * .09);
    cabeza.position.y = 1.08 - k.duerme * .1 + Math.sin(t * (e === "duerme" ? 1.3 : 2)) * .012;
    ojos.scale.y = Math.max(.08, parpado * (1 - k.duerme));
    boca.scale.set(1 + k.hecho * .5, (1 + k.hecho * .5) * (1 - k.falla * 2) * (1 - k.duerme * .7), 1);
    brazos.forEach((b, i) => { const s = i ? 1 : -1; b.rotation.x = k.trabaja * (-1.15 + (i ? tec : otro) * .16) - k.duerme * .55 - k.hecho * (i ? 2.5 + Math.sin(t * 6) * .16 : .2); b.rotation.z = s * (.28 - k.trabaja * .46 + k.hecho * (i ? .25 : 0)); });
  }
  paso(dt) {
    this.t += dt;
    for (const a of Object.values(this.gente)) this.animar(a, dt);
    const g = this.gato, d = this.rumbo.clone().sub(g.position); d.y = 0;
    if (d.length() < .1) { const r = [[2.4, 8.0], [3.6, 7.8], [5.2, 7.9], [5.6, 8.2], [2.7, 7.2], [4.3, 8.1]]; const p = r[Math.floor(Math.random() * r.length)]; this.rumbo.set(p[0], .05, p[1]); }
    else { const m = Math.atan2(d.x, d.z), f = Math.atan2(Math.sin(m - g.rotation.y), Math.cos(m - g.rotation.y)); g.rotation.y += MathUtils.clamp(f, -1.6 * dt, 1.6 * dt); if (Math.abs(f) < .3) g.position.addScaledVector(d.normalize(), Math.min(.45 * dt, .1)); }
    g.cola.rotation.z = Math.sin(this.t * 2.2) * .5;
    this.vuelos = this.vuelos.filter((v) => {
      v.t += dt / 1.35; const t = Math.min(1, v.t), s = t * t * (3 - 2 * t), p = v.a.clone().lerp(v.b, s); p.y += Math.sin(s * Math.PI) * 1.9;
      const s2 = Math.min(1, s + .03), q = v.a.clone().lerp(v.b, s2); q.y += Math.sin(s2 * Math.PI) * 1.9;
      v.m.visible = t < 1; v.m.position.copy(p); if (t < .97) v.m.lookAt(q); return t < 1;
    });
    const l = this.luz, m = this.meta, k = 2.2; l.c.lerp(m.c, 1 - Math.exp(-k * dt)); l.s.lerp(m.s, 1 - Math.exp(-k * dt)); l.k.lerp(m.k, 1 - Math.exp(-k * dt)); for (const x of ["f", "fs", "i"]) l[x] = suave(l[x], m[x], k, dt);
    this.ambiente.color.copy(l.c); this.ambiente.groundColor.copy(l.s); this.ambiente.intensity = l.f; this.sol.color.copy(l.k); this.sol.intensity = l.fs;
    this.lampara.intensity = l.i * 11; this.cuarto.luces.material.emissiveIntensity = .15 + l.i * 1.1; this.cuarto.pantalla.material.emissiveIntensity = .3 + l.i * .35;
  }
  dibujar(dt) {
    this.paso(dt); this.camara(dt);
    if (this.cuadro++ % 3 === 0 || quieto) this.r.shadowMap.needsUpdate = true;
    this.r.render(this.escena, this.cam);
    this.etiquetas();
  }
  una() { if (!this.andando && this.w) requestAnimationFrame(() => { if (!this.andando) this.dibujar(quieto ? 9 : .016); }); }
  seguir() {
    const debe = this.visible && !document.hidden && !quieto;
    if (debe === !!this.andando) return;
    this.andando = debe;
    let antes = performance.now(), ultimo = antes;
    const vuelta = (n) => {
      if (!this.andando) return;
      requestAnimationFrame(vuelta);
      if (n - ultimo < 30) return; // 30 cuadros: se ve fluido y cuida la batería
      const dt = Math.min(.1, (n - antes) / 1000); antes = ultimo = n;
      this.dibujar(dt);
      if (performance.now() - n > 45 && this.lento < 40 && ++this.lento === 12) { this.medir(); this.r.setPixelRatio(1); }
    };
    if (debe) requestAnimationFrame(vuelta);
  }

  // -- tocar -------------------------------------------------------------------------------
  eventos() {
    const e = this.caja.querySelector(".oficina-escena");
    let x0 = null, movio = false;
    e.addEventListener("pointerdown", (ev) => { x0 = ev.clientX - this.giroMeta * 300; movio = false; });
    addEventListener("pointermove", (ev) => { if (x0 === null) return; const g = (ev.clientX - x0) / 300; if (Math.abs(g - this.giroMeta) > .02) movio = true; this.giroMeta = MathUtils.clamp(g, -.42, .42); this.una(); });
    for (const n of ["pointerup", "pointercancel"]) addEventListener(n, () => { if (x0 !== null) { x0 = null; this.giroMeta = 0; this.una(); } });
    this.caja.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-rol]");
      if (b) ev.preventDefault();
      if (b && !movio) this.enfocar(b.dataset.rol);
      else if (ev.target.closest("[data-simular]")) this.simular();
      else if (ev.target === this.lienzo && !movio) {
        const r = this.lienzo.getBoundingClientRect(), cerca = Object.keys(PUESTOS).map((rol) => { const v = this.punto(rol, .95).project(this.cam); return [Math.hypot((v.x + 1) / 2 * r.width - ev.clientX + r.left, (1 - v.y) / 2 * r.height - ev.clientY + r.top), rol]; }).sort((a, b) => a[0] - b[0])[0];
        if (cerca[0] < (this.foco ? 70 : 38)) this.enfocar(cerca[1]); else this.enfocar(null);
      }
    });
    document.addEventListener("oficina:cerrar", () => this.enfocar(null, true));
  }
  enfocar(rol, callado) {
    if (this.foco === rol) return;
    this.foco = rol;
    this.caja.classList.toggle("de-cerca", !!rol);
    this.voz(null);
    for (const b of this.caja.querySelectorAll("[data-rol]")) b.classList.toggle("elegido", b.dataset.rol === rol);
    if (rol) this.gente[rol].k.salto = 1;
    if (!callado) document.dispatchEvent(new CustomEvent("oficina:agente", { detail: rol }));
    this.una();
  }

  /** Un día de ejemplo en 40 segundos. No toca nada de verdad: al terminar vuelve el estado real. */
  async simular() {
    if (this.simulando) { this.simulando = false; return; }
    this.simulando = true; this.enfocar(null);
    const real = this.estado, dicho = this.caja.querySelector(".oficina-dice"), boton = this.caja.querySelector("[data-simular]"), antes = [dicho.innerHTML, boton.textContent];
    this.caja.classList.add("simulando"); boton.textContent = "Parar";
    const base = (estado, dice) => ({ estado, dice }), roles = Object.keys(PUESTOS);
    let e = { agentes: Object.fromEntries(roles.map((r) => [r, base("duerme", "Durmiendo")])), bandeja: 0, pedidos: real.pedidos, hora: "noche", foto: real.foto };
    const cambia = (hora, texto, luz, cambios = {}, bandeja = e.bandeja) => { e = { ...e, hora: luz, bandeja, agentes: { ...e.agentes, ...Object.fromEntries(Object.entries(cambios).map(([r, [a, d]]) => [r, base(a, d)])) } }; this.poner(e); const activo = Object.entries(cambios).find(([, [a]]) => a === "falla") || Object.entries(cambios).find(([, [a]]) => a === "trabaja") || Object.entries(cambios)[0]; this.voz(activo?.[0]); this.turno = -1; dicho.replaceChildren(Object.assign(document.createElement("b"), { textContent: hora }), " " + texto); };
    const pasos = [
      ["4:49 a. m.", "Todos duermen.", "noche", {}, 0, 1800],
      ["4:50 a. m.", "Empieza el día. El investigador busca ideas.", "alba", { investigador: ["trabaja", "Buscando ideas"], redactor: ["espera", "Esperando"], critico: ["espera", "Esperando"], imagenes: ["espera", "Esperando"] }, 0, 4600],
      ["5:30 a. m.", "Le pasa tres ideas al redactor.", "alba", { investigador: ["hecho", "3 ideas listas"], redactor: ["trabaja", "Escribiendo"] }, 0, 5200],
      ["6:10 a. m.", "Del texto sale la imagen.", "dia", { redactor: ["hecho", "Texto listo"], imagenes: ["trabaja", "Pintando"] }, 0, 5200],
      ["6:50 a. m.", "El crítico busca errores.", "dia", { imagenes: ["hecho", "Imagen lista"], critico: ["trabaja", "Revisando"] }, 0, 4600],
      ["7:00 a. m.", "Encontró una falta: la devuelve.", "dia", { critico: ["falla", "«glovos» lleva b"], redactor: ["trabaja", "Corrigiendo"] }, 0, 4200],
      ["7:15 a. m.", "Corregido. Ahora sí pasa, y de ahí sale el video.", "dia", { redactor: ["hecho", "Corregido"], critico: ["hecho", "Sin errores"], video: ["trabaja", "Armando el video"] }, 1, 5200],
      ["7:40 a. m.", "Todo te espera en tu escritorio. Vos decidís qué sale.", "dia", { video: ["hecho", "Video listo"] }, 3, 5200],
    ];
    for (const [h, texto, luz, c, b, ms] of pasos) { if (!this.simulando) break; cambia(h, texto, luz, c, b); for (let i = 0; i < ms / 100 && this.simulando; i++) await new Promise((r) => setTimeout(r, 100)); }
    this.simulando = false; this.caja.classList.remove("simulando"); dicho.innerHTML = antes[0]; boton.textContent = antes[1];
    this.poner(real, true); this.refrescar();
  }
}

for (const c of document.querySelectorAll(".oficina[data-estado]")) {
  const arranca = () => { try { window.oficina = new Oficina(c); } catch (e) { console.warn("Sin 3D en este aparato; queda el dibujo.", e); c.classList.add("sin-3d"); } };
  (document.fonts?.load ? document.fonts.load("800 40px Gabarito").then(arranca, arranca) : arranca());
}
