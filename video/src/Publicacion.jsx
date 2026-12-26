import React from "react";
import { AbsoluteFill, Easing, Img, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame } from "remotion";

export const POR_FRASE = 81; // 2.7 segundos: alcanza para leer 60 letras
export const CIERRE = 75;

// Los mismos colores que cada página tiene en el panel.
const COLORES = {
  tocoa: { fondo: "#3a5fe0", claro: "#dfe8ff" },
  floristeria: { fondo: "#c4255a", claro: "#ffe0ea" },
};
// Facebook tapa con sus botones el 14 % de arriba y el 35 % de abajo de un reel: el texto va siempre entre medio.
const TOPE = 270;
const PISO = 1250;

const espera = delayRender("Cargando la letra");
Promise.all([["Gabarito", "gabarito.woff2", "400 900"], ["Figtree", "figtree.woff2", "300 900"]].map(async ([nombre, archivo, weight]) => {
  const letra = new FontFace(nombre, `url(${staticFile(archivo)})`, { weight });
  document.fonts.add(await letra.load());
})).then(() => continueRender(espera));

const suave = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) };
const tamano = (texto) => (texto.length <= 20 ? 148 : texto.length <= 36 ? 122 : 98);

/** Cada palabra sube a su lugar, una tras otra. */
const Frase = ({ texto, color, fondo }) => {
  const f = useCurrentFrame();
  const sale = interpolate(f, [POR_FRASE - 8, POR_FRASE], [1, 0], suave);
  return (
    <div style={{ font: `800 ${tamano(texto)}px/1.06 Gabarito`, letterSpacing: "-0.03em", color, opacity: sale, textWrap: "balance" }}>
      {texto.split(" ").map((palabra, i) => {
        const t = interpolate(f, [2 + i * 3, 14 + i * 3], [0, 1], suave);
        return (
          <span key={i} style={{ display: "inline-block", marginRight: "0.24em", opacity: t, transform: `translateY(${(1 - t) * 46}px)`,
            ...(fondo ? { background: fondo, padding: "0.03em 0.16em 0.1em", margin: "0 -0.02em 0.06em 0" } : {}) }}>
            {palabra}
          </span>
        );
      })}
    </div>
  );
};

const Foto = ({ src, color, estilo }) => {
  const f = useCurrentFrame();
  const zoom = interpolate(f, [0, 400], [1.02, 1.14]);
  return (
    <div style={{ position: "absolute", overflow: "hidden", background: color, ...estilo }}>
      {src && <Img src={src} style={{ width: "100%", height: "100%", objectFit: "cover", transform: `scale(${zoom})` }} />}
    </div>
  );
};

/** Dónde va cada cosa. Se alternan para que los videos no se vean todos iguales. */
const PLANTILLAS = [
  // color arriba, foto abajo
  (c) => ({ fondo: c.fondo, foto: { left: 0, right: 0, top: 840, bottom: 0 }, texto: { top: TOPE, height: 530, alignItems: "center" }, color: "#fff" }),
  // foto arriba, texto sobre claro
  (c) => ({ fondo: c.claro, foto: { left: 0, right: 0, top: 0, height: 850 }, texto: { top: 890, height: PISO - 890, alignItems: "flex-start" }, color: c.fondo }),
  // foto grande con las palabras en cintas sobre el borde
  (c) => ({ fondo: c.claro, foto: { left: 0, right: 0, top: 0, height: 1110 }, texto: { top: 760, height: PISO - 760, alignItems: "flex-end" }, color: "#fff", cinta: c.fondo }),
];

const Cierre = ({ nombre, color }) => {
  const f = useCurrentFrame();
  const entra = interpolate(f, [0, 14], [0, 1], suave);
  const texto = interpolate(f, [8, 22], [0, 1], suave);
  return (
    <AbsoluteFill style={{ background: color.fondo, color: "#fff", transform: `translateY(${(1 - entra) * 100}%)` }}>
      <div style={{ position: "absolute", left: 80, right: 80, top: 560, opacity: texto, transform: `translateY(${(1 - texto) * 40}px)` }}>
        <div style={{ font: "800 124px/1.02 Gabarito", letterSpacing: "-0.035em" }}>{nombre}</div>
        <div style={{ font: "500 60px/1.25 Figtree", marginTop: 44 }}>Escribinos por mensaje</div>
      </div>
    </AbsoluteFill>
  );
};

export const Publicacion = ({ pagina, nombre, frases, foto, plantilla }) => {
  const color = COLORES[pagina] ?? COLORES.tocoa;
  const p = PLANTILLAS[plantilla % PLANTILLAS.length](color);
  return (
    <AbsoluteFill style={{ background: p.fondo }}>
      <Foto src={foto} color={color.claro} estilo={p.foto} />
      {frases.map((texto, i) => (
        <Sequence key={i} from={i * POR_FRASE} durationInFrames={POR_FRASE} layout="none">
          <div style={{ position: "absolute", left: 80, right: 80, display: "flex", ...p.texto }}>
            <Frase texto={texto} color={p.color} fondo={p.cinta} />
          </div>
        </Sequence>
      ))}
      <Sequence from={frases.length * POR_FRASE} durationInFrames={CIERRE}>
        <Cierre nombre={nombre} color={color} />
      </Sequence>
    </AbsoluteFill>
  );
};
