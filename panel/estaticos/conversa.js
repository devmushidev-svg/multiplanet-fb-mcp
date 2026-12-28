// Contestar ahí mismo y ver lo que va llegando, sin actualizar la página.
const f = document.getElementById("contestar"), rollo = document.querySelector(".rollo"), chat = f?.dataset.ruta || (location.pathname.match(/^\/panel\/chats\/\d+$/) || [])[0];
if (rollo && chat) {
  let huella = "", pidiendo = false;
  const alDia = async () => {
    if (pidiendo || document.hidden) return; pidiendo = true;
    try {
      const r = await fetch(`${chat}/nuevos?h=${huella}`); if (!r.ok || r.redirected) return; const d = await r.json(), primera = !huella; huella = d.huella; if (!d.html) return;
      const lejos = Math.abs(rollo.scrollTop) > 120, x = document.createElement("template"); x.innerHTML = d.html; // lo arma el servidor, ya limpio
      if (!primera) { rollo.replaceChildren(x.content); if (!lejos) rollo.scrollTop = 0; }
      document.dispatchEvent(new CustomEvent("chat:nuevo", { detail: d }));
    } catch { /* sin internet: se intenta en la próxima */ } finally { pidiendo = false; }
  };
  alDia(); setInterval(alDia, 6000); document.addEventListener("visibilitychange", alDia);

  if (f) {
    const caja = f.elements.texto, archivo = f.elements.archivo, boton = f.querySelector("button.principal"), malo = f.querySelector(".malo"), adj = f.querySelector(".adjunto");
    const nueva = () => Array.from(crypto.getRandomValues(new Uint8Array(18)), (n) => n.toString(16).padStart(2, "0")).join(""); let llave = nueva();
    const crecer = () => { caja.style.height = "auto"; caja.style.height = `${Math.min(caja.scrollHeight + 2, 160)}px`; };
    const conArchivo = () => { const a = archivo.files[0]; adj.hidden = !a; adj.querySelector("span").textContent = a?.name || ""; };
    // lo que ya se está mandando no cambia de llave; si la persona cambia el texto, ya es otro mensaje
    caja.addEventListener("input", () => { crecer(); llave = nueva(); malo.textContent = ""; });
    archivo.addEventListener("change", () => { conArchivo(); llave = nueva(); caja.focus(); }); adj.querySelector("button").addEventListener("click", () => { archivo.value = ""; conArchivo(); llave = nueva(); });
    caja.addEventListener("paste", (e) => { const a = e.clipboardData?.files; if (a?.length) { e.preventDefault(); e.stopPropagation(); archivo.files = a; conArchivo(); llave = nueva(); } });
    caja.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(pointer: fine)").matches) { e.preventDefault(); f.requestSubmit(); } });
    f.addEventListener("submit", async (e) => {
      e.preventDefault(); if (boton.disabled || (!caja.value.trim() && !archivo.files[0])) return;
      const d = new FormData(f), dice = boton.querySelector("span"); d.set("llave", llave); boton.disabled = caja.readOnly = true; dice.textContent = "Enviando…"; malo.textContent = "";
      try {
        const r = await fetch(`${chat}/contestar`, { method: "POST", body: d }), x = await r.json().catch(() => ({ error: "La página venció. Actualizala; tu mensaje no salió." }));
        if (r.ok) { saludo?.remove(); proponer([]); caja.value = ""; archivo.value = ""; conArchivo(); crecer(); llave = nueva(); } else { malo.textContent = `${x.error} `; if (f.dataset.wa) malo.append(Object.assign(document.createElement("a"), { href: f.dataset.wa, target: "_blank", rel: "noopener noreferrer", textContent: "Abrir en WhatsApp" })); if (!x.repetir) llave = nueva(); }
      } catch { malo.textContent = "Se cortó el internet. Tocá «Enviar» otra vez: si ya había salido, no se repite."; }
      boton.disabled = caja.readOnly = false; dice.textContent = "Enviar"; caja.focus(); alDia();
    });
    // respuestas para tocar: las que propone la IA según lo que dijo el cliente; mientras tanto, el saludo
    const rapidas = f.querySelector(".rapidas"), saludo = document.getElementById("saludo"), ideas = Object.assign(document.createElement("div"), { className: "ideas" }); rapidas.prepend(ideas); let espera = true;
    const proponer = (l) => { ideas.replaceChildren(...(espera ? l : []).map((t) => { const b = Object.assign(document.createElement("button"), { type: "button", textContent: t }); b.dataset.pone = t; return b; })); if (saludo) saludo.hidden = ideas.childElementCount > 0; };
    document.addEventListener("chat:pensando", () => { if (espera) ideas.replaceChildren(Object.assign(document.createElement("small"), { textContent: "Pensando qué contestarle…" })); });
    document.addEventListener("chat:respuestas", (e) => proponer(e.detail)); document.addEventListener("chat:nuevo", (e) => { espera = e.detail.espera; if (!espera) proponer([]); });
    // un toque pone la respuesta en la caja; se revisa y se manda con Enviar
    rapidas.addEventListener("click", (e) => { const b = e.target.closest("[data-pone]"); if (!b) return; caja.value = b.dataset.pone; llave = nueva(); crecer(); caja.focus(); caja.setSelectionRange(caja.value.length, caja.value.length); });
  }
}

// La lista de la izquierda también se pone al día sola.
const buzon = document.querySelector(".buzon[data-lista]");
if (buzon) {
  let h = ""; const alDia = async () => {
    if (document.hidden) return;
    try { const r = await fetch(`/panel/chats/lista?ver=${buzon.dataset.lista}&elegido=${buzon.dataset.elegido || ""}&h=${h}`); if (!r.ok || r.redirected) return; const d = await r.json(), primera = !h; h = d.huella; if (!d.html || primera || buzon.matches(":active")) { if (d.html && !primera) h = "-"; return; } // si están tocando un chat, no se le quita de abajo
      const x = document.createElement("template"); x.innerHTML = d.html; buzon.querySelector(".filas-chat").replaceWith(x.content); } catch { /* en la próxima */ }
  };
  alDia(); setInterval(alDia, 8000);
}
