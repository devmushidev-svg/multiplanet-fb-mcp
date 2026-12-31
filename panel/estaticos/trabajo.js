// «Lo que pidió»: lee la conversación, dice qué hay que hacer y deja cada opción a un toque, con las fotos y los datos ya puestos.
// Al pasar de un chat a otro la página no se recarga: `fin` avisa que ese chat ya se cerró y que todo lo suyo se suelta.
const iniciar = async (fin) => {
  const t = document.getElementById("trabajo"); if (!t) return;
  const $ = (id) => document.getElementById(id), { dejar, entender } = await import(t.dataset.hoja); if (fin.aborted) return;
  const oir = (tipo, hacer) => document.addEventListener(tipo, hacer, { signal: fin });
  const casillas = () => [...document.querySelectorAll(".escoge")], puestas = () => [...new Set(casillas().filter((x) => x.checked).map((x) => x.value))];
  const mias = [], misPdf = [], docs = () => (t.dataset.docs || "").split(",").filter(Boolean), dice = $("dice"); // en el mostrador: las fotos de esta compu y lo que dice el cliente
  let que = JSON.parse(t.dataset.que || "{}"), lee = t.dataset.lee ? JSON.parse(t.dataset.lee) : null, dicho = t.dataset.dicho || "", pedido = {};

  /** Sin IA, o si no contesta: lo que se alcanza a saber con reglas. */
  const reglas = () => {
    const s = dicho.toLowerCase();
    return /topper|figuras|personaje/.test(s) ? "topper" : /transcrib|digit|pasar? a (word|limpio|compu)|levant/.test(s) ? "transcribir" : /imprim|copia|tamaño|por (hoja|p[aá]gina)|\bcm\b/.test(s) ? "imprimir" : "";
  };
  const CUAL = { imprimir: "hoja", topper: "topper", transcribir: "texto" };
  // la cédula o el título se recortan y se acomodan en «Documento»; las demás fotos se imprimen como vienen
  const cualDe = (accion) => { const q = puestas().map((x) => que[x]); return (!accion || accion === "imprimir") && q.every((x) => /^(curriculum|identidad|titulo|retrato)$/.test(x)) && q.some((x) => x !== "retrato") ? "texto" : CUAL[accion]; };
  const hora12 = (h) => `${(+h.slice(0, 2) + 11) % 12 + 1}:${h.slice(3)} ${+h.slice(0, 2) < 12 ? "a. m." : "p. m."}`;

  const mostrar = () => {
    const r = entender(dicho), n = mias.length || puestas().length, papeles = misPdf.length || docs().length, accion = lee?.accion || reglas() || (papeles && !n ? "imprimir" : ""), hora = r.hora || lee?.hora || "", cuando = lee?.cuando || r.cuando || "";
    pedido = { r, accion, hora, cuando };
    const para = [{ hoy: "Hoy", manana: "Mañana", otro: lee?.dia && lee.dia.split("-").reverse().slice(0, 2).join("/") }[cuando], hora && hora12(hora)].filter(Boolean).join(", ");
    $("pidio").className = lee?.detalle || dicho ? "" : "tenue";
    $("pidio").textContent = lee?.detalle ? (lee.detalle[0].toUpperCase() + lee.detalle.slice(1).replace(/\.$/, "")) + (para ? `. ${para}` : "").replace(/\.$/, "") + "." : dice || t.dataset.leyendo ? "" : n ? "Mandó la foto sin decir para qué." : papeles ? `Mandó ${papeles === 1 ? "un documento" : `${papeles} documentos`} sin decir para qué.` : "No ha pedido nada nuevo.";
    for (const a of t.querySelectorAll("[data-ir]")) a.classList.toggle("esta", a.dataset.ir === (abierta || cualDe(accion)));
    $("t-otras").textContent = abierta === "texto" ? "Sumar al documento" : "Poner lo nuevo"; $("t-otras").hidden = !abierta || abierta === "pdf" || (abierta === "texto" && !dice ? !porSumar().length : con === escogidas());
    $("t-datos").hidden = accion !== "topper";
    for (const [id, v] of [["t-nombre", lee?.datos?.nombre], ["t-edad", lee?.datos?.edad]]) if (v && !$(id).value) $(id).value = v;
    const falta = $("t-falta"), pregunta = lee?.preguntar || ""; falta.hidden = !pregunta || !t.dataset.telefono || !!$("contestar"); // con la caja del chat, la pregunta ya sale ahí
    if (pregunta) { falta.querySelector("p").textContent = pregunta; falta.querySelector("a").href = `https://wa.me/${t.dataset.telefono}?text=${encodeURIComponent(pregunta)}`; }
    $("t-guardar").hidden = !lee?.tipo; document.dispatchEvent(new CustomEvent("chat:respuestas", { detail: lee?.respuestas || [] }));
  };

  // cada opción se abre aquí mismo, al lado, con las fotos escogidas y lo que pidió ya puestos
  const marco = $("t-marco"); let abierta = "", con = "", dentro = new Set(); // dentro: las fotos que el documento ya recibió
  const porSumar = () => puestas().filter((x) => !dentro.has(x));
  const escogidas = () => [puestas().join(), mias.length, misPdf.length, docs().join(), lee?.medidas, lee?.cuantas, lee?.por_pagina, lee?.papel, lee?.datos?.nombre, lee?.datos?.edad].join("|");
  const cerrar = () => { t.classList.remove("abierto"); marco.replaceChildren(); abierta = ""; mostrar(); };
  const meter = (ruta, cual) => { // un marco nuevo cada vez: así «atrás» en el navegador sigue sacando del chat y no de la herramienta
    if (!/^\/panel\/(hoja|topper|texto|documento)\?/.test(ruta)) return; // nada que no sea una herramienta
    const f = Object.assign(document.createElement("iframe"), { src: ruta, title: "Herramienta" }); marco.replaceChildren(f); abierta = cual; con = escogidas(); dentro = new Set(puestas()); t.classList.add("abierto"); t.dataset.abierta = cual; mostrar();
  };
  const abrir = async (cual, sola) => {
    if (cual === "hoja" && !puestas().length && !mias.length && (docs().length || misPdf.length)) { // solo documentos: se ven y se imprimen en su pantalla
      const d = new URLSearchParams(docs().map((x) => ["doc", x])); d.set("al-lado", "1"); return meter(`/panel/documento?${d}${misPdf.length ? `#local=${await dejar(misPdf)}` : ""}`, cual);
    }
    const q = new URLSearchParams(puestas().map((f) => ["foto", f])), { r } = pedido; if (mias.length) q.set("local", await dejar(mias));
    if (cual === "hoja") {
      const medidas = r.medidas || lee?.medidas, por = r.por || lee?.por_pagina, n = mias.length || puestas().length || 1, cada = r.copias || Math.ceil((r.total || +lee?.cuantas || 0) / n), papel = r.papel || lee?.papel;
      q.set("dicho", [r.poster ? `${r.poster[0]} hojas de ancho por ${r.poster[1]} de alto` : medidas ? (/x/.test(medidas) ? medidas.split(" ").map((m) => `${m} cm`).join(" ") : medidas) : por && `${por} por hoja`,
        papel && `papel ${papel}`, r.color === "Blanco y negro" && "blanco y negro"].filter(Boolean).join(", ")); if (cada) q.set("cada", cada);
    }
    if (cual === "topper") { q.set("nombre", $("t-nombre").value.trim()); q.set("edad", $("t-edad").value.trim()); if (sola) q.set("espera", "1"); }
    if (cual === "texto") { q.set("dicho", dicho.slice(-1500)); q.set("que", JSON.stringify(que)); if (!dice) q.set("chat", $("t-guardar").elements.chat?.value || ""); }
    if (!fin.aborted) meter(`/panel/${cual}?al-lado=1#${q}`, cual);
  };
  t.addEventListener("click", (e) => {
    const a = e.target.closest("[data-ir]"), hoja = e.target.closest("a.doc[data-ver]"); if (e.ctrlKey || e.metaKey) return;
    if (a) { e.preventDefault(); abrir(a.dataset.ir); } else if (hoja) verHoja(e, hoja);
  });
  const verHoja = (e, x) => { e.preventDefault(); meter(`${x.getAttribute("href")}&al-lado=1`, x.dataset.ver); };
  oir("click", (e) => { const x = e.target.closest("a.doc[data-ver]"); if (x && !t.contains(x) && !e.ctrlKey && !e.metaKey) verHoja(e, x); });
  $("t-cerrar").addEventListener("click", cerrar); $("t-otras").addEventListener("click", async () => {
    const m = marco.querySelector("iframe"); if (abierta !== "texto" || dice) return abrir(abierta); // al documento se le suma; lo que ya lleva no se pierde
    m.contentWindow.postMessage({ sumar: porSumar(), que }, location.origin); dentro = new Set(puestas()); mostrar();
  });
  $("t-guardar").addEventListener("submit", () => {
    const { hora, cuando } = pedido, q = { tipo: lee.tipo, detalle: lee.detalle || dicho.slice(0, 1500), cuando: cuando || "", dia: lee.dia, hora, entrega: lee.entrega, direccion: lee.direccion, gusta: "" };
    for (const [k, v] of Object.entries(lee.datos)) q[`d_${lee.tipo}_${k}`] = v; if (lee.tipo === "topper") { q.d_topper_nombre = $("t-nombre").value; q.d_topper_edad = $("t-edad").value; }
    $("t-guardar").elements.tipo.value = lee.tipo; delete q.tipo;
    const campo = (name, value) => Object.assign(document.createElement("input"), { type: "hidden", name, value });
    $("t-mas").replaceChildren(...Object.entries(q).filter(([, v]) => v).map(([k, v]) => campo(k, v)), ...puestas().map((f) => campo("foto_chat", f.split("/").pop())));
  });

  const leer = async () => {
    if (!t.dataset.leer || (dice && dicho.trim().length < 6)) return mostrar();
    t.dataset.leyendo = "1"; $("pidio").className = "tenue leyendo"; $("pidio").textContent = "Leyendo lo que pidió…"; document.dispatchEvent(new CustomEvent("chat:pensando")); const de = dicho;
    try {
      const f = new FormData(); f.set("csrf", t.dataset.csrf); f.set("que", "pedido"); f.set("texto", dicho);
      const x = await fetch(t.dataset.leer, { method: "POST", body: dice ? f : new URLSearchParams({ csrf: t.dataset.csrf }) }), d = await x.json(); if (x.ok && de === dicho) { lee = d.pedido; que = { ...que, ...d.que }; }
    } catch { /* sin IA quedan las reglas y las opciones */ }
    if (fin.aborted) return; delete t.dataset.leyendo; mostrar();
  };

  // al imprimir, de una vez se puede cerrar el chat
  addEventListener("message", (e) => {
    const f = $("completar"); if (e.origin !== location.origin || e.data !== "impreso" || !f || document.querySelector(".ya-impreso")) return;
    const d = Object.assign(document.createElement("dialog"), { className: "ya-impreso" }), boton = (t, clase, hacer) => { const b = Object.assign(document.createElement("button"), { type: "button", textContent: t, className: clase }); b.onclick = () => { d.close(); d.remove(); hacer?.(); }; return b; };
    d.append(Object.assign(document.createElement("h2"), { textContent: "¿Ya quedó este trabajo?" }), Object.assign(document.createElement("p"), { textContent: "Si lo completás, sale de la lista. Vuelve solo si el cliente escribe." }), boton("Marcar chat como completo", "principal", () => f.requestSubmit()), boton("Todavía no", ""));
    d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
  }, { signal: fin });

  // la foto en grande, aquí mismo
  oir("click", (e) => {
    const a = e.target.closest(".foto-chat a"); if (!a || e.ctrlKey || e.metaKey) return; e.preventDefault();
    const d = Object.assign(document.createElement("dialog"), { className: "en-grande" }); d.append(Object.assign(new Image(), { src: a.href, alt: "Foto del chat" })); d.addEventListener("click", () => d.close()); d.addEventListener("close", () => d.remove()); document.body.append(d); d.showModal();
  });

  // la misma foto sale en la conversación y al lado: se marcan juntas
  const album = () => { for (const b of document.querySelectorAll(".todas")) { const x = [...b.closest("li").querySelectorAll(".escoge")]; b.textContent = x.every((y) => y.checked) ? "Quitar todas" : `Escoger las ${x.length}`; } };
  oir("change", (e) => { if (!e.target.matches(".escoge")) return; for (const x of casillas()) if (x.value === e.target.value) x.checked = e.target.checked; if (!e.target.checked) dentro.delete(e.target.value); album(); mostrar(); });
  oir("click", (e) => {
    const b = e.target.closest(".todas"); if (!b) return; const v = [...b.closest("li").querySelectorAll(".escoge")].map((x) => x.value), si = !v.every((y) => puestas().includes(y));
    for (const x of casillas()) if (v.includes(x.value)) x.checked = si; album(); mostrar();
  });
  for (const f of t.querySelectorAll(".escoge:checked")) for (const x of casillas()) if (x.value === f.value) x.checked = true;
  album();

  if (dice) {
    let espera; dice.addEventListener("input", () => { dicho = dice.value; clearTimeout(espera); espera = setTimeout(leer, 1200); });
    const recibir = (f) => {
      for (const a of f) if (/^image\//.test(a.type) && mias.length < 12) mias.push(a); else if (a.type === "application/pdf" && misPdf.length < 12) misPdf.push(a);
      $("mias").replaceChildren(...mias.map((a, i) => { const b = Object.assign(document.createElement("button"), { type: "button", className: "mini" }), m = Object.assign(new Image(), { src: URL.createObjectURL(a), alt: "" }); b.setAttribute("aria-label", "Quitar esta foto"); b.title = "Quitar"; b.append(m); b.onclick = () => { mias.splice(i, 1); recibir([]); }; return b; }), ...misPdf.map((a, i) => { const b = Object.assign(document.createElement("button"), { type: "button", className: "mini de-pdf", textContent: "PDF", title: `Quitar ${a.name}` }); b.onclick = () => { misPdf.splice(i, 1); recibir([]); }; return b; })); mostrar();
    };
    $("archivos").addEventListener("change", (e) => { recibir([...e.target.files]); e.target.value = ""; });
    oir("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); recibir(f); } });
    addEventListener("dragover", (e) => e.preventDefault()); addEventListener("drop", (e) => { e.preventDefault(); recibir([...(e.dataTransfer?.files || [])]); });
  }
  // llegó o salió algo: se conservan las fotos escogidas, se suman las nuevas y se vuelve a leer lo que pidió
  let antes = puestas(), vistas = new Set(casillas().map((x) => x.value)), suyos = null; oir("change", () => { antes = puestas(); });
  oir("chat:nuevo", ({ detail: d }) => {
    for (const x of casillas()) x.checked = antes.includes(x.value) || (d.fotos.includes(x.value) && !vistas.has(x.value)); for (const x of casillas()) vistas.add(x.value); antes = puestas(); album(); t.dataset.docs = d.docs.join();
    const mas = suyos !== null && d.del_cliente > suyos; suyos = d.del_cliente; if (mas) { dicho = d.dicho; t.dataset.leer ||= t.dataset.leerSiempre || ""; leer(); } else mostrar();
  });
  if (lee || dice) mostrar(); else await leer(); if (fin.aborted) return;
  // en la compu, lo que pidió ya sale abierto al lado del chat
  if (!dice && t.dataset.leer && !abierta && cualDe(pedido.accion) && (puestas().length || (docs().length && pedido.accion === "imprimir")) && matchMedia("(min-width: 900px)").matches) abrir(cualDe(pedido.accion), true);
};
let abierto; const empezar = () => { abierto?.abort(); abierto = new AbortController(); iniciar(abierto.signal); };
empezar(); document.addEventListener("mesa:cambio", empezar);
