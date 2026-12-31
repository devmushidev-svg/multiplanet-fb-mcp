// La primera página de cada PDF, a la vista en el chat y en la lista: así se sabe cuál es sin abrirlo.
const donde = () => document.querySelector("[data-pdfjs]"), hechas = new Map(), cola = []; let lib, trabajando = false;
{
  const trabajar = async () => {
    if (trabajando) return; trabajando = true;
    while (cola.length) {
      const x = cola.shift(), id = x.dataset.mini; if (!x.isConnected) continue;
      try {
        if (!hechas.has(id)) {
          if (!lib) { lib = await import(donde().dataset.pdfjs); lib.GlobalWorkerOptions.workerSrc = donde().dataset.obrero; }
          const r = await fetch(`/panel/chats/documento/${id}`); if (!r.ok) throw new Error();
          const tarea = lib.getDocument({ data: await r.arrayBuffer(), isEvalSupported: false }), p = await (await tarea.promise).getPage(1), v = p.getViewport({ scale: 1 }), l = document.createElement("canvas"), e = 480 / v.width;
          l.width = 480; l.height = Math.round(Math.min(v.height * e, 680)); await p.render({ canvasContext: l.getContext("2d"), viewport: p.getViewport({ scale: e }) }).promise; tarea.destroy(); hechas.set(id, l.toDataURL("image/jpeg", .82));
        }
        x.replaceChildren(Object.assign(new Image(), { src: hechas.get(id), alt: "Primera página" }));
      } catch { x.textContent = "No se pudo mostrar. Tocalo para abrirlo."; }
    }
    trabajando = false;
  };
  const ojo = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { ojo.unobserve(e.target); cola.push(e.target); } trabajar(); }, { rootMargin: "300px" });
  const buscar = () => { if (!donde()) return; for (const x of document.querySelectorAll("[data-mini]:not(.vista)")) { x.classList.add("vista"); ojo.observe(x); } };
  buscar(); document.addEventListener("chat:nuevo", buscar); document.addEventListener("mesa:cambio", buscar);
}
