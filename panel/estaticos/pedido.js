// «Llenar el pedido con esto»: la IA lee lo que escribió el cliente y llena las casillas. La persona revisa y guarda.
const f = document.querySelector("form.pedido"), $ = (id) => document.getElementById(id), boton = $("llenar"), dice = $("llenado"), campos = f.elements;
const { entender } = await import(f.dataset.hoja);
let original = "";
const poner = (nombre, valor) => { // devuelve si cambió algo; nunca pisa lo que la persona ya escribió
  const c = campos[nombre]; if (!c || !valor) return false;
  if (c instanceof RadioNodeList) { const x = [...c].find((y) => y.value === valor); if (!x || x.checked) return false; x.checked = true; return true; }
  if (c.tagName === "SELECT") { if (c.value) return false; if (![...c.options].some((o) => o.value === valor)) { const [h, m] = valor.split(":"); c.add(new Option(`${(+h + 11) % 12 + 1}:${m} ${+h < 12 ? "a. m." : "p. m."}`, valor)); } c.value = valor; return true; }
  if (c.value.trim()) return false; c.value = valor; return true;
};
boton.addEventListener("click", async () => {
  if (boton.disabled) return; const texto = campos.detalle.value.trim(); dice.className = "tenue";
  boton.disabled = true; boton.textContent = "Leyendo…"; dice.textContent = "";
  try {
    const d = new FormData(); d.set("csrf", campos.csrf.value); d.set("que", "pedido"); d.set("texto", texto);
    const r = await fetch("/panel/ia/hacer", { method: "POST", body: d }), j = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(j.error);
    const p = j.pedido, regla = entender(texto); // la hora la sacan las reglas cuando pueden: la IA se confunde con «tipo 4»
    if (regla.hora) p.hora = regla.hora; if (regla.cuando && !p.dia) p.cuando = regla.cuando;
    const tipo = [...campos.tipo].find((x) => x.checked)?.value || p.tipo; poner("tipo", tipo); poner("cuando", p.cuando); if (p.cuando === "otro") poner("dia", p.dia); poner("hora", p.hora); poner("entrega", p.entrega); if (p.entrega === "envio") poner("direccion", p.direccion);
    let n = 0; if (tipo === p.tipo) for (const [k, v] of Object.entries(p.datos)) n += poner(`d_${tipo}_${k}`, v);
    if (p.detalle) { original = texto; campos.detalle.value = p.detalle; $("antes").hidden = false; }
    f.querySelector("details.mas").open = true;
    dice.textContent = p.varios ? "Pide varias cosas distintas. Revisá esto y anotá las otras en otro pedido." : n ? "Ya lo llené. Revisá nombres, cantidades y hora antes de guardar." : "Llené lo que pude. Completá lo que falta.";
    if (p.varios) dice.className = "ojo";
  } catch (e) { dice.textContent = e.message; dice.className = "malo"; }
  boton.disabled = false; boton.textContent = "Llenar el pedido con esto";
});
$("antes").addEventListener("click", () => { campos.detalle.value = original; $("antes").hidden = true; });
if (location.hash === "#llenar" && campos.detalle.value.trim().length > 3 && ![...campos.tipo].some((x) => x.checked)) boton.click();
