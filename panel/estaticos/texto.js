// Transcribir: la foto a un lado y la hoja ya con su formato al otro. Se corrige ahí mismo; lo que se imprime es lo que la persona dejó.
const f = document.getElementById("texto"), $ = (id) => document.getElementById(id), papel = $("papel"), { traer } = await import(f.dataset.hoja);
const decir = (t) => { $("problema").textContent = t || ""; }, el = (e, clase = "") => Object.assign(document.createElement(e), { className: clase });

/** Del texto con marcas (# título, ^ centrado, > derecha, - viñeta, **negrita**, | tabla |) a la hoja. Nunca pasa por HTML. */
const letras = (x, t) => { t.split(/\*\*(.+?)\*\*/).forEach((p, i) => { if (!p) return; if (i % 2) { const b = el("b"); b.textContent = p; x.append(b); } else x.append(p); }); if (!x.childNodes.length) x.append(el("br")); return x; };
const dibujar = (texto) => {
  const r = []; let tabla = null, lista = null;
  for (const crudo of texto.trim().split("\n")) {
    const t = crudo.trim().replace(/^- (?=\d+[.)])/, "");
    if (/^\|.*\|?$/.test(t) && t.length > 1) {
      const celdas = t.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()); if (celdas.every((c) => /^:?-{2,}:?$/.test(c))) continue;
      if (!tabla) { tabla = el("table"); r.push(tabla); } const tr = tabla.insertRow(); for (const c of celdas) letras(tr.insertCell(), c); continue;
    }
    tabla = null; if (/^- /.test(t)) { if (!lista) { lista = el("ul"); r.push(lista); } lista.append(letras(el("li"), t.slice(2))); continue; }
    lista = null; if (!t) continue;
    r.push(/^## /.test(t) ? letras(el("h2"), t.slice(3)) : /^# /.test(t) ? letras(el("h1"), t.slice(2)) : /^\^ /.test(t) ? letras(el("p", "centro"), t.slice(2)) : /^> /.test(t) ? letras(el("p", "derecha"), t.slice(2)) : letras(el("p", t.length > 90 ? "largo" : ""), t));
  }
  return r;
};
/** De la hoja, como quedó corregida, otra vez al texto con marcas. */
const escribir = () => {
  const dentro = (n) => [...n.childNodes].map((x) => (x.nodeType === 3 ? x.data.replace(/\s+/g, " ") : x.nodeName === "BR" ? "\n" : /^(B|STRONG)$/.test(x.nodeName) || +getComputedStyle(x).fontWeight >= 600 ? (x.textContent.trim() ? `**${x.textContent.trim()}**${/\s$/.test(x.textContent) ? " " : ""}` : "") : dentro(x))).join("");
  const linea = (n, marca = "") => dentro(n).trim().split("\n").map((t) => t.trim()).filter(Boolean).map((t) => marca + (/^#/.test(marca) ? t.replaceAll("**", "") : t)).join("\n");
  return [...papel.childNodes].map((n) => (n.nodeType === 3 ? n.data.trim() : n.nodeName === "TABLE" ? [...n.rows].map((f) => `| ${[...f.cells].map((c) => dentro(c).trim().replaceAll("\n", " ")).join(" | ")} |`).join("\n")
    : n.nodeName === "UL" || n.nodeName === "OL" ? [...n.children].map((x) => linea(x, "- ")).join("\n") : linea(n, { H1: "# ", H2: "## " }[n.nodeName] || (n.classList?.contains("centro") ? "^ " : n.classList?.contains("derecha") ? "> " : "")))).filter(Boolean).join("\n\n");
};
const poner = (texto, sumar) => { papel.replaceChildren(...(sumar ? papel.childNodes : []), ...dibujar(texto)); };

const jpeg = async (archivo) => {
  const i = await createImageBitmap(archivo), e = Math.min(1, 1600 / Math.max(i.width, i.height)), c = Object.assign(el("canvas"), { width: Math.round(i.width * e), height: Math.round(i.height * e) }), x = c.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = "high"; x.drawImage(i, 0, 0, c.width, c.height);
  return new Promise((ok) => c.toBlob(ok, "image/jpeg", .9));
};
const fila = []; let trabajando = false;
const pasar = async () => {
  if (trabajando) return; trabajando = true;
  while (fila.length) {
    const a = fila.shift(); $("estado").textContent = `Copiando…${fila.length ? ` Faltan ${fila.length} más.` : ""}`;
    try {
      const d = new FormData(); d.set("csrf", f.elements.csrf.value); d.set("que", "transcribir"); d.set("foto", await jpeg(a));
      const r = await fetch("/panel/ia/hacer", { method: "POST", body: d }), j = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(j.error);
      poner(j.texto, !!papel.textContent.trim());
    } catch (e) { decir(e.message || "Esa foto no se pudo leer."); }
  }
  $("estado").textContent = papel.textContent.trim() ? "Comparalo con la foto, sobre todo nombres, números y fechas." : ""; trabajando = false;
};
const agregar = (archivos) => {
  decir(); if (!f.hasAttribute("data-ia")) return decir("La IA todavía no está conectada. La conecta el dueño en Ajustes.");
  for (const a of archivos) if (/^image\//.test(a.type)) { fila.push(a); $("fotos").append(Object.assign(new Image(), { alt: "La foto que se está copiando", src: URL.createObjectURL(a) })); } pasar();
};

$("archivos").addEventListener("change", (e) => { agregar([...e.target.files]); e.target.value = ""; });
document.addEventListener("paste", (e) => { // en la hoja solo entra texto, sin el formato de otra página
  const a = [...(e.clipboardData?.files || [])]; if (a.length) { e.preventDefault(); return agregar(a); }
  if (papel.contains(e.target)) { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain")); }
});
addEventListener("dragover", (e) => e.preventDefault()); addEventListener("drop", (e) => { e.preventDefault(); agregar([...(e.dataTransfer?.files || [])]); });
document.execCommand("defaultParagraphSeparator", false, "p");
for (const b of f.querySelectorAll("[data-formato]")) {
  b.addEventListener("mousedown", (e) => e.preventDefault()); // que no se pierda lo seleccionado
  b.addEventListener("click", () => {
    papel.focus(); const q = b.dataset.formato; if (q === "negrita") return document.execCommand("bold");
    let n = getSelection().anchorNode; while (n && n.parentNode !== papel) n = n.parentNode; if (!n?.classList || /^(UL|OL|TABLE)$/.test(n.nodeName)) return;
    if (q === "centro") n.classList.toggle("centro"); else { const x = el(n.nodeName === "H1" ? "p" : "h1"); x.append(...n.childNodes); n.replaceWith(x); getSelection().selectAllChildren(x); getSelection().collapseToEnd(); }
  });
}
f.addEventListener("submit", (e) => { const t = escribir(); if (!t) { e.preventDefault(); return decir("Todavía no hay nada escrito."); } f.elements.texto.value = t; });
$("imprimir").addEventListener("click", () => {
  if (!papel.textContent.trim()) return decir("Todavía no hay nada escrito.");
  const x = el("div", "para-imprimir texto-impreso"); x.append(...[...papel.childNodes].map((n) => n.cloneNode(true)));
  document.body.append(x); document.documentElement.classList.add("imprimiendo"); print(); document.documentElement.classList.remove("imprimiendo"); x.remove();
});
if (f.elements.texto.value.trim()) poner(f.elements.texto.value);
traer(new URLSearchParams(location.hash.slice(1))).then((b) => b.length && agregar(b));
