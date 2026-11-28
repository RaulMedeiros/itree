import { describe, expect, it } from "vitest";

import { fraseDataPlantio, interpretarDataPlantio, textoDataPlantio } from "./dataPlantio";

describe("data de plantio", () => {
  it("mostra a data conforme a precisão", () => {
    expect(textoDataPlantio("2019-03-05", "dia")).toBe("05/03/2019");
    expect(textoDataPlantio("2019-03-01", "mes")).toBe("03/2019");
    expect(textoDataPlantio("2019-01-01", "ano")).toBe("2019");
    expect(textoDataPlantio("2019-01-01", "estimada")).toBe("c. 2019");
    expect(textoDataPlantio(null, "")).toBe("");
  });

  it("escreve a frase da ficha", () => {
    expect(fraseDataPlantio("2019-01-01", "ano")).toBe("Plantada em 2019");
    expect(fraseDataPlantio("2019-03-01", "mes")).toBe("Plantada em 03/2019");
    expect(fraseDataPlantio("2019-03-05", "dia")).toBe("Plantada em 05/03/2019");
    expect(fraseDataPlantio("2019-01-01", "estimada")).toBe("Plantada por volta de 2019");
    expect(fraseDataPlantio(undefined, undefined)).toBe("");
  });
});

describe("interpretarDataPlantio", () => {
  const hoje = new Date(2026, 10, 28);
  it("o formato define a precisão e a data é o início do período", () => {
    expect(interpretarDataPlantio("05/03/2019", hoje)).toEqual({
      data: "2019-03-05",
      precisao: "dia",
    });
    expect(interpretarDataPlantio("2019-03-05", hoje)).toEqual({
      data: "2019-03-05",
      precisao: "dia",
    });
    expect(interpretarDataPlantio("03/2019", hoje)).toEqual({
      data: "2019-03-01",
      precisao: "mes",
    });
    expect(interpretarDataPlantio("2019", hoje)).toEqual({ data: "2019-01-01", precisao: "ano" });
  });

  it("recusa texto fora dos formatos, data impossível e futuro", () => {
    expect(interpretarDataPlantio("ontem", hoje)).toBeNull();
    expect(interpretarDataPlantio("31/02/2019", hoje)).toBeNull();
    expect(interpretarDataPlantio("13/2019", hoje)).toBeNull();
    expect(interpretarDataPlantio("1700", hoje)).toBeNull();
    expect(interpretarDataPlantio("2027", hoje)).toBeNull();
  });
});
