// El trabajo al lado del chat: lee la conversación, dice qué hay que hacer y abre la hoja ya lista. Después de imprimir, avisar y entregar.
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

  const ancha = matchMedia("(min-width: 900px)"), chat = t.dataset.chat || "", CLAVE = `paso:${chat}`, vez = () => Array.from(crypto.getRandomValues(new Uint8Array(18)), (n) => n.toString(16).padStart(2, "0")).join("");
  // por dónde va: 0 preparar, 1 avisar, 2 entregar. Se guarda en esta pestaña; si el cliente pide otra cosa, vuelve a empezar
  let paso = 0, hecho = { hojas: 0, precio: "" }, leyendo = false;
  try { const g = JSON.parse(sessionStorage.getItem(CLAVE) || "null"); if (chat && g?.de === dicho) { paso = g.paso; hecho = g.hecho; } } catch { /* empieza de cero */ }
  const anotar = () => { try { if (paso) sessionStorage.setItem(CLAVE, JSON.stringify({ paso, hecho, de: dicho })); else sessionStorage.removeItem(CLAVE); } catch { /* sin lugar: no pasa nada */ } };
  const irA = (k) => {
    if (k === 1) $("t-mensaje").value = `¡Hola! Ya está listo.${hecho.precio ? ` Son ${hecho.precio}.` : ""} ¡Le esperamos! 😊`;
    paso = k; anotar(); mostrar(); if (!k && !abierta) deUna();
  };

  const mostrar = () => {
    const r = entender(dicho), n = mias.length || puestas().length, papeles = misPdf.length || docs().length || t.querySelectorAll(".t-suyo .doc").length, accion = lee?.accion || reglas() || (papeles && !n ? "imprimir" : ""), hora = r.hora || lee?.hora || "", cuando = lee?.cuando || r.cuando || "";
    pedido = { r, accion, hora, cuando }; const nada = !n && !papeles && !abierta && !paso;
    const para = [{ hoy: "Hoy", manana: "Mañana", otro: lee?.dia && lee.dia.split("-").reverse().slice(0, 2).join("/") }[cuando], hora && `a las ${hora12(hora).replace(/ [ap]\. m\./, "")}`].filter(Boolean).join(" ");
    const frases = dice ? [] : dicho.split("\n").map((x) => x.trim()).filter((x) => x && x.length < 80), frase = frases.findLast((x) => /imprim|copia|quier|quisiera|ocup|necesit|hac(e|er|en)\b|transcrib|\bsaca|topper/i.test(x)) || frases.at(-1) || "", cosa = n ? (n === 1 ? "una foto" : `${n} fotos`) : papeles ? (papeles === 1 ? "un documento" : `${papeles} documentos`) : "";
    const que = lee?.detalle?.replace(/\.$/, "") || (nada ? (dice ? "¿Qué hay que hacer?" : "No ha mandado archivos") : frase ? frase : cosa ? `${dice ? "Van" : "Mandó"} ${cosa}` : "Documento nuevo");
    $("pidio").classList.toggle("leyendo", leyendo); $("pidio").textContent = leyendo ? "Leyendo lo que pidió…" : que[0].toUpperCase() + que.slice(1);
    $("t-cuando").textContent = leyendo ? "" : para || (cosa && !dice && !lee?.detalle && !frase ? "No dijo para qué." : cosa && !dice ? "No dijo para cuándo." : ""); t.dataset.paso = paso;
    for (const a of $("t-opciones").querySelectorAll("[data-ir]")) a.classList.toggle("si", a.dataset.ir === (abierta || cualDe(accion) || "hoja"));
    if ($("t-pasos")) { $("t-pasos").hidden = nada; for (const b of $("t-pasos").children) { b.classList.toggle("ya", +b.dataset.paso < paso); b.classList.toggle("va", +b.dataset.paso === paso); b.setAttribute("aria-current", +b.dataset.paso === paso ? "step" : "false"); } }
    t.classList.toggle("sin-abrir", !nada && !abierta && !paso); $("t-nada").hidden = !nada; $("t-nada").querySelector("p").hidden = !!lee?.detalle; $("t-opciones").hidden = nada || paso > 0; t.querySelector(".t-hoja").hidden = !abierta || paso > 0; for (const x of t.querySelectorAll(".t-paso")) x.hidden = +x.dataset.es !== paso;
    if (paso) { $("t-hechas").textContent = hecho.hojas ? `${hecho.hojas} ${hecho.hojas === 1 ? "hoja impresa" : "hojas impresas"}` : "¿Ya está listo?"; $("t-precio").textContent = hecho.precio; $("t-precio").hidden = !hecho.precio; $("t-avisar").querySelector("span").textContent = $("contestar") ? "Avisarle" : "Avisarle por WhatsApp"; }
    $("t-otras").textContent = abierta === "texto" ? "Sumar al documento" : "Poner lo que escogiste"; $("t-otras").hidden = !abierta || abierta === "pdf" || (abierta === "texto" && !dice ? !porSumar().length : con === escogidas());
    const falta = $("t-falta"), pregunta = lee?.preguntar || ""; falta.hidden = !pregunta || !t.dataset.telefono || !!$("contestar"); // con la caja del chat, la pregunta ya sale ahí
    if (pregunta) { falta.querySelector("p").textContent = pregunta; falta.querySelector("a").href = `https://wa.me/${t.dataset.telefono}?text=${encodeURIComponent(pregunta)}`; }
    $("t-guardar").hidden = !lee?.tipo; document.dispatchEvent(new CustomEvent("chat:respuestas", { detail: lee?.respuestas || [] }));
  };

  // cada opción se abre aquí mismo, al lado, con las fotos escogidas y lo que pidió ya puestos
  const marco = $("t-marco"); let abierta = "", con = "", dentro = new Set(); // dentro: las fotos que el documento ya recibió
  const porSumar = () => puestas().filter((x) => !dentro.has(x));
  const escogidas = () => [puestas().join(), mias.length, misPdf.length, docs().join(), lee?.medidas, lee?.cuantas, lee?.por_pagina, lee?.papel, lee?.datos?.nombre, lee?.datos?.edad].join("|");
  const meter = (ruta, cual) => { // un marco nuevo cada vez: así «atrás» en el navegador sigue sacando del chat y no de la herramienta
    if (!/^\/panel\/(hoja|topper|texto|documento)\?/.test(ruta)) return; // nada que no sea una herramienta
    const f = Object.assign(document.createElement("iframe"), { src: ruta, title: "Herramienta" }); f.addEventListener("load", () => f.classList.add("lista")); marco.replaceChildren(f); abierta = cual; con = escogidas(); dentro = new Set(puestas()); t.classList.add("abierto"); t.dataset.abierta = cual; if (paso) { paso = 0; anotar(); } mostrar();
  };
  const abrir = async (cual) => {
    const { r } = pedido;
    if (cual === "hoja" && !puestas().length && !mias.length && (docs().length || misPdf.length)) { // solo documentos: se ven y se imprimen en su pantalla
      const d = new URLSearchParams(docs().map((x) => ["doc", x])), a = new URLSearchParams({ dicho: [r.papel && `papel ${r.papel}`, r.color === "Blanco y negro" && "blanco y negro"].filter(Boolean).join(", ") }); d.set("al-lado", "1");
      const cada = r.copias || +lee?.cuantas; if (cada) a.set("cada", cada); if (misPdf.length) a.set("local", await dejar(misPdf)); return meter(`/panel/documento?${d}#${a}`, cual);
    }
    const q = new URLSearchParams(puestas().map((f) => ["foto", f])); if (mias.length) q.set("local", await dejar(mias));
    if (cual === "hoja") {
      const medidas = r.medidas || lee?.medidas, por = r.por || lee?.por_pagina, n = mias.length || puestas().length || 1, cada = r.copias || Math.ceil((r.total || +lee?.cuantas || 0) / n), papel = r.papel || lee?.papel;
      q.set("dicho", [r.poster ? `${r.poster[0]} hojas de ancho por ${r.poster[1]} de alto` : medidas ? (/x/.test(medidas) ? medidas.split(" ").map((m) => `${m} cm`).join(" ") : medidas) : por && `${por} por hoja`,
        papel && `papel ${papel}`, r.color === "Blanco y negro" && "blanco y negro"].filter(Boolean).join(", ")); if (cada) q.set("cada", cada);
    }
    if (cual === "topper") { q.set("nombre", lee?.datos?.nombre || ""); q.set("edad", lee?.datos?.edad || ""); q.set("espera", "1"); }
    if (cual === "texto") { q.set("dicho", dicho.slice(-1500)); q.set("que", JSON.stringify(que)); if (!dice) q.set("chat", chat); }
    if (!fin.aborted) meter(`/panel/${cual}?al-lado=1#${q}`, cual);
  };
  /** Un Word o un texto se abre como hoja escrita. */
  const escrito = () => t.querySelector('.t-suyo a.doc[data-ver="texto"]');
  /** Con fotos o documentos, la hoja sale abierta de una vez. En el celular, cuando se va a ver. */
  const deUna = () => {
    if (abierta || paso || !(ancha.matches || location.hash === "#trabajo")) return;
    if (puestas().length || mias.length || docs().length || misPdf.length) abrir(cualDe(pedido.accion) || "hoja"); else if (escrito()) meter(`${escrito().getAttribute("href")}&al-lado=1`, "texto");
  };
  addEventListener("hashchange", deUna, { signal: fin });
  t.addEventListener("click", (e) => {
    const a = e.target.closest("[data-ir]"), k = e.target.closest("[data-paso]"), hoja = e.target.closest("a.doc[data-ver]"); if (e.ctrlKey || e.metaKey) return;
    if (a) { e.preventDefault(); if (a.dataset.ir !== abierta) abrir(a.dataset.ir); } else if (k && k !== t) irA(+k.dataset.paso); else if (hoja) verHoja(e, hoja);
  });
  const verHoja = (e, x) => { e.preventDefault(); meter(`${x.getAttribute("href")}&al-lado=1`, x.dataset.ver); };
  oir("click", (e) => { const x = e.target.closest("a.doc[data-ver]"); if (x && !t.contains(x) && !e.ctrlKey && !e.metaKey) verHoja(e, x); });
  $("t-otras").addEventListener("click", async () => {
    const m = marco.querySelector("iframe"); if (abierta !== "texto" || dice) return abrir(abierta); // al documento se le suma; lo que ya lleva no se pierde
    m.contentWindow.postMessage({ sumar: porSumar(), que }, location.origin); dentro = new Set(puestas()); mostrar();
  });
  // avisar: sale por el mismo chat. La clave es la misma hasta que se sepa si salió: así nunca le llega dos veces
  let clave = vez(); $("t-mensaje")?.addEventListener("input", () => { clave = vez(); $("t-malo").textContent = ""; });
  $("t-avisar")?.addEventListener("click", async () => {
    const b = $("t-avisar"), s = b.querySelector("span"), texto = $("t-mensaje").value.trim(), ruta = $("contestar")?.dataset.ruta; if (!texto || b.disabled) return;
    if (!ruta) { if (t.dataset.telefono) open(`https://wa.me/${t.dataset.telefono}?text=${encodeURIComponent(texto)}`, "_blank", "noopener"); $("t-supo").textContent = "Mandá el mensaje que se abrió en WhatsApp."; return irA(2); }
    b.disabled = true; s.textContent = "Enviando…"; $("t-malo").textContent = "";
    try {
      const d = new FormData(); d.set("csrf", t.dataset.csrf); d.set("texto", texto); d.set("llave", clave);
      const r = await fetch(`${ruta}/contestar`, { method: "POST", body: d }), x = await r.json().catch(() => ({ error: "La página venció. Actualizala; el mensaje no salió." }));
      if (r.ok) { clave = vez(); paso = 2; anotar(); if (!fin.aborted) { $("t-supo").textContent = "El cliente ya sabe."; document.dispatchEvent(new Event("chat:al-dia")); } } else { if (!x.repetir) clave = vez(); $("t-malo").textContent = x.error; }
    } catch { $("t-malo").textContent = "Se cortó el internet. Tocá otra vez: si ya había salido, no se repite."; }
    b.disabled = false; if (!fin.aborted) mostrar();
  });
  $("t-entregado")?.addEventListener("click", () => { paso = 0; anotar(); if ($("completar")) $("completar").requestSubmit(); else mostrar(); });
  $("t-guardar").addEventListener("submit", () => {
    const { hora, cuando } = pedido, q = { tipo: lee.tipo, detalle: lee.detalle || dicho.slice(0, 1500), cuando: cuando || "", dia: lee.dia, hora, entrega: lee.entrega, direccion: lee.direccion, gusta: "" };
    for (const [k, v] of Object.entries(lee.datos)) q[`d_${lee.tipo}_${k}`] = v;
    $("t-guardar").elements.tipo.value = lee.tipo; delete q.tipo;
    const campo = (name, value) => Object.assign(document.createElement("input"), { type: "hidden", name, value });
    $("t-mas").replaceChildren(...Object.entries(q).filter(([, v]) => v).map(([k, v]) => campo(k, v)), ...puestas().map((f) => campo("foto_chat", f.split("/").pop())));
  });

  const leer = async () => {
    if (!t.dataset.leer || (dice && dicho.trim().length < 6)) return mostrar();
    leyendo = true; mostrar(); document.dispatchEvent(new CustomEvent("chat:pensando")); const de = dicho;
    try {
      const f = new FormData(); f.set("csrf", t.dataset.csrf); f.set("que", "pedido"); f.set("texto", dicho);
      const x = await fetch(t.dataset.leer, { method: "POST", body: dice ? f : new URLSearchParams({ csrf: t.dataset.csrf }) }), d = await x.json(); if (x.ok && de === dicho) { lee = d.pedido; que = { ...que, ...d.que }; }
    } catch { /* sin IA quedan las reglas y las opciones */ }
    if (fin.aborted) return; leyendo = false; mostrar();
  };

  // la herramienta dice que ya se mandó a imprimir: toca avisar
  addEventListener("message", (e) => {
    if (e.origin !== location.origin || !e.data?.impreso || e.source !== marco.querySelector("iframe")?.contentWindow) return;
    hecho = { hojas: +e.data.hojas || 0, precio: String(e.data.precio || "") }; if (chat) irA(1); else brindis("Se mandó a imprimir");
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
      $("mias").replaceChildren(...mias.map((a, i) => { const b = Object.assign(document.createElement("button"), { type: "button", className: "mini" }), m = Object.assign(new Image(), { src: URL.createObjectURL(a), alt: "" }); b.setAttribute("aria-label", "Quitar esta foto"); b.title = "Quitar"; b.append(m); b.onclick = () => { mias.splice(i, 1); recibir([]); }; return b; }), ...misPdf.map((a, i) => { const b = Object.assign(document.createElement("button"), { type: "button", className: "mini de-pdf", textContent: "PDF", title: `Quitar ${a.name}` }); b.onclick = () => { misPdf.splice(i, 1); recibir([]); }; return b; })); mostrar(); if (f.length) { if (abierta && abierta !== "texto") abrir(abierta === "hoja" ? "hoja" : abierta); else deUna(); }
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
  if (paso === 1) irA(1); deUna();
};
let abierto; const empezar = () => { abierto?.abort(); abierto = new AbortController(); iniciar(abierto.signal); };
empezar(); document.addEventListener("mesa:cambio", empezar);
