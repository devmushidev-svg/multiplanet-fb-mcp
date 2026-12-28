// Pasar fotos a texto y corregirlo. La IA solo propone: lo que se imprime es lo que la persona dejó escrito.
const f = document.getElementById("texto"), $ = (id) => document.getElementById(id), campo = f.elements.texto, papel = document.createElement("div");
const decir = (t) => { $("problema").textContent = t || ""; };
const jpeg = async (archivo) => {
  const i = await createImageBitmap(archivo), e = Math.min(1, 1600 / Math.max(i.width, i.height)), c = Object.assign(document.createElement("canvas"), { width: Math.round(i.width * e), height: Math.round(i.height * e) }), x = c.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = "high"; x.drawImage(i, 0, 0, c.width, c.height);
  return new Promise((ok) => c.toBlob(ok, "image/jpeg", .9));
};
const fila = []; let trabajando = false;
const pasar = async () => {
  if (trabajando) return; trabajando = true;
  while (fila.length) {
    const a = fila.shift(); $("estado").textContent = `Leyendo la foto…${fila.length ? ` Faltan ${fila.length} más.` : ""}`;
    try {
      const d = new FormData(); d.set("csrf", f.elements.csrf.value); d.set("que", "transcribir"); d.set("foto", await jpeg(a));
      const r = await fetch("/panel/ia/hacer", { method: "POST", body: d }), j = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(j.error);
      campo.value = [campo.value.trim(), j.texto].filter(Boolean).join("\n\n");
    } catch (e) { decir(e.message || "Esa foto no se pudo leer."); }
  }
  $("estado").textContent = campo.value ? "Compará con la foto, sobre todo nombres, números y fechas." : ""; trabajando = false;
};
const agregar = (archivos) => { decir(); if (!f.hasAttribute("data-ia")) return decir("La IA todavía no está conectada. La conecta el dueño en Ajustes."); for (const a of archivos) if (/^image\//.test(a.type)) { fila.push(a); const i = new Image(); i.alt = "Foto que se está pasando a texto"; i.src = URL.createObjectURL(a); $("fotos").append(i); } pasar(); };
$("archivos").addEventListener("change", (e) => { agregar([...e.target.files]); e.target.value = ""; });
document.addEventListener("paste", (e) => { const a = [...(e.clipboardData?.files || [])]; if (a.length) { e.preventDefault(); agregar(a); } });
addEventListener("dragover", (e) => e.preventDefault()); addEventListener("drop", (e) => { e.preventDefault(); agregar([...(e.dataTransfer?.files || [])]); });
$("copiar").addEventListener("click", async () => { try { await navigator.clipboard.writeText(campo.value); $("estado").textContent = "Copiado."; } catch { campo.select(); } });
$("imprimir").addEventListener("click", () => {
  if (!campo.value.trim()) return decir("Todavía no hay nada escrito.");
  papel.className = "para-imprimir texto-impreso"; papel.replaceChildren(...campo.value.trim().split("\n").map((t, i) => Object.assign(document.createElement("p"), { textContent: t || "\u00a0", className: i === 0 && f.elements.titulo.checked ? "titulo-impreso" : "" })));
  document.body.append(papel); document.documentElement.classList.add("imprimiendo"); print(); document.documentElement.classList.remove("imprimiendo"); papel.remove();
});
Promise.all(new URLSearchParams(location.hash.slice(1)).getAll("foto").filter((r) => /^\/panel\/(chats|pedidos)\/foto\/[0-9a-f]{64}$/.test(r)).slice(0, 12).map(async (r) => { const x = await fetch(r); return x.ok ? x.blob() : null; })).then((b) => b.some(Boolean) && agregar(b.filter(Boolean)));
