import { describe, expect, it } from "vitest";
import { resources } from "./i18n";

/**
 * Paridad de traducciones: si se añade una clave en `es` y no en `en` (o al
 * revés), la UI muestra la clave cruda en uno de los idiomas.
 */
describe("i18n", () => {
  const es = resources.es.translation as Record<string, unknown>;
  const en = resources.en.translation as Record<string, unknown>;

  it("español e inglés tienen exactamente las mismas claves", () => {
    const onlyEs = Object.keys(es).filter((k) => !(k in en));
    const onlyEn = Object.keys(en).filter((k) => !(k in es));
    expect({ onlyEs, onlyEn }).toEqual({ onlyEs: [], onlyEn: [] });
  });

  it("ninguna traducción está vacía", () => {
    for (const [k, v] of Object.entries(es)) {
      if (typeof v === "string") expect(v.trim(), `es.${k}`).not.toBe("");
    }
    for (const [k, v] of Object.entries(en)) {
      if (typeof v === "string") expect(v.trim(), `en.${k}`).not.toBe("");
    }
  });

  it("conserva los placeholders {{...}} entre idiomas", () => {
    const ph = (s: string) => (s.match(/\{\{\w+\}\}/g) ?? []).sort().join(",");
    for (const k of Object.keys(es)) {
      if (typeof es[k] === "string" && typeof en[k] === "string") {
        expect(ph(en[k] as string), `placeholders distintos en ${k}`).toBe(ph(es[k] as string));
      }
    }
  });
});
