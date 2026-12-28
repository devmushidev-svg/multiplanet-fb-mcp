import assert from "node:assert/strict";
import { test } from "node:test";
import { comoVa, hojasDe } from "../panel/estaticos/armado.js";

test("cada foto va donde toca", () => {
  assert.deepEqual(comoVa(["curriculum", "identidad", "identidad", "titulo", "retrato", "documento"]), ["leer", "cedula", "cedula", "hoja", "retrato", "hoja"]);
  assert.deepEqual(comoVa(["identidad", "identidad"]), ["cedula", "cedula"]);
  assert.deepEqual(comoVa(["borrador", "identidad"], "me hace esta constancia"), ["leer", "leer"]); // de la cédula salen los datos
  assert.deepEqual(comoVa(["borrador", "identidad"], "y le adjunta la cédula"), ["leer", "cedula"]);
  assert.deepEqual(comoVa(["documento"]), ["leer"]); assert.deepEqual(comoVa(["documento"], "", true), ["hoja"]);
  assert.deepEqual(comoVa(["foto"]), ["leer"]); assert.deepEqual(comoVa(["foto", "foto"]), ["entera", "entera"]);
  assert.deepEqual(comoVa(["?"]), ["entera"]); // sin IA va como viene
  assert.deepEqual(comoVa(["retrato"]), ["entera"]); assert.deepEqual(comoVa(["retrato"], "", true), ["retrato"]);
});

test("la cédula va con sus dos lados en una hoja", () => {
  const p = ["leer", "cedula", "cedula", "cedula", "hoja", "cedula", "retrato", "entera"].map((va, n) => ({ va, n }));
  assert.deepEqual(hojasDe(p).map((h) => h.piezas.map((x) => x.n)), [[1, 2], [3], [4], [5], [7]]);
});
