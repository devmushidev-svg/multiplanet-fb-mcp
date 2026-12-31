// Contestar ahí mismo y ver lo que va llegando, sin actualizar la página.
// `fin` avisa que se pasó a otro chat: se suelta todo lo de este.
const iniciar = (fin) => {
const f = document.getElementById("contestar"), rollo = document.querySelector(".rollo"), chat = f?.dataset.ruta || (location.pathname.match(/^\/panel\/chats\/\d+$/) || [])[0];
if (rollo && chat) {
  let huella = "", pidiendo = false;
  const alDia = async () => {
    if (pidiendo || document.hidden) return; pidiendo = true;
    try {
      const r = await fetch(`${chat}/nuevos?h=${huella}`); if (!r.ok || r.redirected) return; const d = await r.json(), primera = !huella; if (fin.aborted) return; huella = d.huella; if (!d.html) return;
      const lejos = Math.abs(rollo.scrollTop) > 120, x = document.createElement("template"); x.innerHTML = d.html; // lo arma el servidor, ya limpio
      if (!primera) { const n = rollo.querySelectorAll(".burbujas > li").length; rollo.replaceChildren(x.content); const l = rollo.querySelectorAll(".burbujas > li"); if (l.length > n) l[l.length - 1].classList.add("llega"); if (!lejos) rollo.scrollTop = 0; }
      document.dispatchEvent(new CustomEvent("chat:nuevo", { detail: d }));
    } catch { /* sin internet: se intenta en la próxima */ } finally { pidiendo = false; }
  };
  const cada = setInterval(alDia, 6000); fin.addEventListener("abort", () => clearInterval(cada)); alDia(); document.addEventListener("visibilitychange", alDia, { signal: fin }); document.addEventListener("chat:al-dia", alDia, { signal: fin });

  if (f) {
    const caja = f.elements.texto, archivo = f.elements.archivo, boton = f.querySelector("button.principal"), malo = f.querySelector(".malo"), adj = f.querySelector(".adjunto");
    const nueva = () => Array.from(crypto.getRandomValues(new Uint8Array(18)), (n) => n.toString(16).padStart(2, "0")).join(""); let llave = nueva();
    const crecer = () => { caja.style.height = "auto"; caja.style.height = `${Math.min(caja.scrollHeight + 2, 160)}px`; };
    const conArchivo = () => { const a = archivo.files[0]; adj.hidden = !a; adj.querySelector("span").textContent = a?.name || ""; };
    const borrador = `borrador:${chat}`, anotar = () => { try { if (caja.value.trim()) sessionStorage.setItem(borrador, caja.value); else sessionStorage.removeItem(borrador); } catch { /* sin lugar: no pasa nada */ } };
    caja.value ||= sessionStorage.getItem(borrador) || ""; fin.addEventListener("abort", anotar); addEventListener("pagehide", anotar, { signal: fin }); if (caja.value) crecer(); // lo que quedó a medio escribir no se pierde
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
      if (fin.aborted) { if (!caja.value) sessionStorage.removeItem(borrador); return; } boton.disabled = caja.readOnly = false; dice.textContent = "Enviar"; caja.focus(); alDia();
    });
    // respuestas para tocar: las que propone la IA según lo que dijo el cliente; mientras tanto, el saludo
    const rapidas = f.querySelector(".rapidas"), saludo = document.getElementById("saludo"), ideas = Object.assign(document.createElement("div"), { className: "ideas" }); rapidas.prepend(ideas); let espera = true;
    const proponer = (l) => { ideas.replaceChildren(...(espera ? l : []).map((t) => { const b = Object.assign(document.createElement("button"), { type: "button", textContent: t }); b.dataset.pone = t; return b; })); if (saludo) saludo.hidden = ideas.childElementCount > 0; };
    document.addEventListener("chat:pensando", () => { if (espera) ideas.replaceChildren(Object.assign(document.createElement("small"), { textContent: "Pensando qué contestarle…" })); }, { signal: fin });
    document.addEventListener("chat:respuestas", (e) => proponer(e.detail), { signal: fin }); document.addEventListener("chat:nuevo", (e) => { espera = e.detail.espera; if (!espera) proponer([]); }, { signal: fin });
    // un toque pone la respuesta en la caja; se revisa y se manda con Enviar
    rapidas.addEventListener("click", (e) => { const b = e.target.closest("[data-pone]"); if (!b) return; caja.value = b.dataset.pone; llave = nueva(); crecer(); caja.focus(); caja.setSelectionRange(caja.value.length, caja.value.length); });
  }
}
};
let abierto; const empezar = () => { abierto?.abort(); abierto = new AbortController(); iniciar(abierto.signal); };
empezar(); document.addEventListener("mesa:cambio", empezar);

// La lista de la izquierda no se mueve ni se recarga: se pone al día sola, y al tocar un chat solo cambia la conversación.
const buzon = document.querySelector(".buzon");
if (buzon) {
  let h = "", n = +buzon.dataset.n || 60, viaje; const ancha = matchMedia("(min-width: 900px)"), lista = () => buzon.querySelector(".filas-chat"), marcado = () => buzon.querySelector(".fila-chat[aria-current]");
  const alDia = async (ya) => {
    if (document.hidden || !("lista" in buzon.dataset)) return;
    try {
      const r = await fetch(`/panel/chats/lista?ver=${buzon.dataset.lista}&elegido=${buzon.dataset.elegido || ""}&n=${n}&h=${h}`); if (!r.ok || r.redirected) return;
      const d = await r.json(), primera = !h && !ya; h = d.huella; if (!d.html || primera || buzon.matches(":active")) { if (d.html && !primera) h = "-"; return; } // si están tocando un chat, no se le quita de abajo
      const x = document.createElement("template"), alto = lista().scrollTop; x.innerHTML = d.html; lista().replaceWith(x.content); marcar(buzon.dataset.elegido); lista().scrollTop = alto;
    } catch { /* en la próxima */ }
  };
  const marcar = (id) => { for (const a of buzon.querySelectorAll(".fila-chat")) if (new URL(a.href).pathname.split("/").pop() === id) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); };
  const pasar = async (ruta, empuja) => {
    viaje?.abort(); const v = viaje = new AbortController(), id = new URL(ruta, location).pathname.match(/\/(\d+)$/)?.[1]; if (id) marcar(buzon.dataset.elegido = id);
    const vieja = document.querySelector(".conversa"); vieja.classList.add("cambiando");
    try {
      const r = await fetch(ruta, { signal: v.signal }); if (!r.ok || r.redirected) throw new Error();
      const d = new DOMParser().parseFromString(await r.text(), "text/html"), conversa = d.querySelector(".conversa"), ficha = d.querySelector(".ficha-chat"); if (v.signal.aborted) return; if (!conversa) throw new Error();
      if (empuja) history.pushState(null, "", ruta); document.title = d.title; if (!id) marcar(buzon.dataset.elegido = d.querySelector(".buzon")?.dataset.elegido || "");
      document.querySelector(".ficha-chat")?.remove(); vieja.replaceWith(conversa); if (ficha) conversa.after(ficha); document.querySelector("main").className = d.querySelector("main").className;
      for (const x of document.querySelectorAll("main > .nota")) x.remove(); document.dispatchEvent(new Event("mesa:cambio"));
    } catch (e) { if (e.name !== "AbortError") location.href = ruta; } // si algo falla, se abre como página normal
  };
  // completar: el chat se va de la lista y se abre el que sigue, sin recargar
  document.addEventListener("submit", async (e) => {
    const f = e.target; if (f.id !== "completar" || !ancha.matches) return; e.preventDefault(); const nombre = document.querySelector(".conversa h2")?.textContent || "El chat", ruta = f.action, csrf = f.elements.csrf.value;
    try { const r = await fetch(ruta, { method: "POST", body: new URLSearchParams(new FormData(f)), redirect: "manual" }); if (r.type !== "opaqueredirect") throw new Error(); } catch { delete f.dataset.enviado; f.querySelector("button").textContent = "Probá otra vez"; f.querySelector("button").removeAttribute("aria-busy"); return brindis("No se pudo completar. Probá otra vez."); }
    const fila = [...buzon.querySelectorAll(".fila-chat")].find((a) => a.pathname === new URL(ruta).pathname), sigue = fila && (fila.nextElementSibling?.matches(".fila-chat") ? fila.nextElementSibling : fila.previousElementSibling); h = "-";
    brindis(`${nombre} quedó completo`, { texto: "Deshacer", hacer: async () => { await fetch(ruta, { method: "POST", body: new URLSearchParams({ csrf, que: "abrir" }), redirect: "manual" }).catch(() => {}); alDia(true); pasar(ruta, true); } });
    if (fila) {
      const alto = fila.offsetHeight, quieto = matchMedia("(prefers-reduced-motion: reduce)").matches, debajo = []; for (let x = fila.nextElementSibling; x && debajo.length < 16; x = x.nextElementSibling) debajo.push(x);
      if (!quieto) await fila.animate([{}, { opacity: 0, transform: "translateX(-24px)" }], { duration: 170, easing: "ease-out", fill: "forwards" }).finished.catch(() => {});
      fila.remove(); if (!quieto) for (const x of debajo) x.animate([{ transform: `translateY(${alto}px)` }, { transform: "none" }], { duration: 240, easing: "cubic-bezier(.23, 1, .32, 1)" });
    }
    if (sigue) pasar(sigue.href, true); else location.href = "/panel/chats";
  });
  buzon.addEventListener("click", (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    const mas = e.target.closest(".mas-chats"); if (mas) { e.preventDefault(); n += 60; h = ""; mas.textContent = "Trayendo más…"; return alDia(true); }
    const a = e.target.closest(".fila-chat"); if (!a || !ancha.matches) return; e.preventDefault(); if (a.getAttribute("aria-current") && a.pathname === location.pathname) return; pasar(a.href, true);
  });
  addEventListener("popstate", () => { if (!/^\/panel\/chats(\/\d+)?$/.test(location.pathname)) return; if (ancha.matches) pasar(location.href, false); else location.reload(); });
  marcado()?.scrollIntoView({ block: "nearest" }); alDia(); setInterval(alDia, 8000);
}
