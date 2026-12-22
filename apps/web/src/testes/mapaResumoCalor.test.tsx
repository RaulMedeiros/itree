import { configurarCliente } from "@itree/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { MapaResumo } from "../paginas/visao-geral/MapaResumo";
import { MapaFalso, mapasCriados } from "./mapaFalso";
import { criarServidor } from "./servidorPadrao";

vi.mock("../mapa/Mapa", async () => ({
  Mapa: (await import("./MapaFalsoComponente")).MapaFalsoComponente,
}));
vi.mock("@tanstack/react-router", async (original) => ({
  ...(await original<typeof import("@tanstack/react-router")>()),
  Link: ({ children }: { children: React.ReactNode }) => <a href="/mapa">{children}</a>,
}));
vi.mock("../mapa/simbologia", async (original) => ({
  ...(await original<typeof import("../mapa/simbologia")>()),
  registrarIcones: vi.fn(),
  aoFaltarImagem: vi.fn(),
}));

const API = "http://api.teste";
const LIMITES = [-38.6, -3.8, -38.4, -3.6];
const once = vi.fn();
Object.assign(MapaFalso.prototype, { once });

const camadas = (importada: boolean) =>
  http.get(`${API}/api/v1/mapa/camadas`, () =>
    HttpResponse.json({
      limites_escopo: LIMITES,
      levantamentos: ["2016", "2023"].map((edicao) => ({ edicao, sem_dado: !importada })),
    }),
  );

const servidor = criarServidor(
  http.get(`${API}/api/v1/territorios/geojson`, () =>
    HttpResponse.json({ type: "FeatureCollection", features: [] }),
  ),
);

beforeAll(() => {
  servidor.listen({ onUnhandledRequest: "error" });
  configurarCliente({ urlBase: API, origem: "web", obterToken: () => "t" });
});
beforeEach(() => {
  mapasCriados.length = 0;
  once.mockClear();
});
afterEach(() => servidor.resetHandlers());
afterAll(() => servidor.close());

async function abrir() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MapaResumo />
    </QueryClientProvider>,
  );
  const mapa = mapasCriados[0]!;
  await vi.waitFor(() => expect(mapa.fitBounds).toHaveBeenCalledWith(LIMITES, expect.anything()));
  return mapa;
}

describe("mapa resumido: calor dos levantamentos", () => {
  it("com o calor, fica no escopo e troca de edição pelo seletor", async () => {
    servidor.use(camadas(true));
    const mapa = await abrir();
    expect(once).not.toHaveBeenCalled();
    const seletor = screen.getByRole("group", { name: "Edição do mapa de calor" });
    await userEvent.click(within(seletor).getByRole("button", { name: "2016" }));
    expect(mapa.fontes.get("calor")!.tiles![0]).toContain("edicao=2016");
  });

  it("sem levantamento, avisa e segue enquadrando pelo inventário", async () => {
    servidor.use(camadas(false));
    const mapa = await abrir();
    expect(once).toHaveBeenCalledWith("idle", expect.any(Function));
    // Sem zoom mínimo, para os tiles do inventário serem pedidos no zoom afastado.
    expect(mapa.camadaDe("arvores-enquadramento")?.minzoom).toBeUndefined();
    expect(screen.getByText(/Mapa de calor indisponível/)).toBeInTheDocument();
  });
});
