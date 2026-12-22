import { describe, expect, it } from "vitest";

import { DENSIDADE_MAXIMA, pinturaCalor, urlTilesCalor } from "./calor";
import { edicaoImportada, pinturaLevantamento } from "./levantamentos";

describe("levantamentos da SEFIN", () => {
  it("só afirma que a edição não foi importada depois da resposta", () => {
    expect(edicaoImportada(undefined, "2023")).toBeUndefined();
    const lista = [{ edicao: "2023", sem_dado: false }];
    expect(edicaoImportada(lista, "2023")).toBe(true);
    expect(edicaoImportada([{ edicao: "2016", sem_dado: true }], "2016")).toBe(false);
  });

  it("o anel de 2016 fica branco sobre o satélite", () => {
    expect(pinturaLevantamento("2016", "satelite")["circle-stroke-color"]).toBe("#ffffff");
  });

  it("o calor pede a edição e o bairro, e pesa pela densidade", () => {
    expect(urlTilesCalor("2016", "b-1")).toContain(
      "/calor_levantamento/{z}/{x}/{y}?edicao=2016&bairro=b-1",
    );
    expect(pinturaCalor()["heatmap-weight"]).toEqual([
      "/",
      ["coalesce", ["get", "densidade"], 0],
      DENSIDADE_MAXIMA,
    ]);
  });
});
