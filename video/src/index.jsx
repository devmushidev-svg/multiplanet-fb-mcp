import React from "react";
import { Composition, registerRoot } from "remotion";
import { CIERRE, POR_FRASE, Publicacion } from "./Publicacion.jsx";

const ejemplo = { pagina: "tocoa", nombre: "Multiplanet Tocoa", foto: null, plantilla: 0,
  frases: ["¿Fiesta esta semana?", "Armamos los globos con tus colores", "Vos traés la idea, nosotros la hacemos"] };

registerRoot(() => (
  <Composition id="Publicacion" component={Publicacion} width={1080} height={1920} fps={30} durationInFrames={300}
    defaultProps={ejemplo}
    calculateMetadata={({ props }) => ({ durationInFrames: props.frases.length * POR_FRASE + CIERRE })} />
));
