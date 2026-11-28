import { configurarCliente, type Eu } from "@itree/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { criarServidor } from "./servidorPadrao";

vi.mock("react-oidc-context", () => ({
  useAuth: () => ({
    isAuthenticated: true,
    isLoading: false,
    signinRedirect: vi.fn(),
    signoutRedirect: vi.fn(),
  }),
  hasAuthParams: () => false,
}));
vi.mock("../autenticacao/gerenciador", () => ({ gerenciadorUsuario: {} }));
vi.mock("maplibre-gl", () => ({
  setWorkerUrl: () => undefined,
  Marker: class {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {
      return this;
    }
  },
}));
vi.mock("../mapa/Mapa", async () => ({
  Mapa: (await import("./MapaFalsoComponente")).MapaFalsoComponente,
}));

const API = "http://api.teste";

const EU: Eu = {
  id: "u-1",
  nome: "Rita Revisora",
  email: "rita@itree.teste",
  papeis: ["gestor"],
  permissoes: ["inventario.ler", "inventario.editar"],
  territorios: [{ id: "t", nome: "Fortaleza", tipo: "municipio" }],
  ambiente: "desenvolvimento",
};

const base = {
  id: "a-1",
  codigo: "ARV-000001",
  especie: null,
  especie_estado: "informada",
  especie_texto_original: "Oiti",
  localizacao: { longitude: -38.54, latitude: -3.74 },
  localizacao_origem: "importada",
  precisao_m: null,
  endereco: "Rua 1",
  bairro: null,
  situacao: "ativa",
  valida: true,
  origem_registro: "importacao",
  ocorrencias_abertas: 0,
  condicao_aparente: "",
  criado_em: "2026-10-31T12:00:00Z",
  atualizado_em: "2026-10-31T12:00:00Z",
  identificadores: [],
  medidas_atuais: [],
  observacoes: "",
  criado_por_nome: "Rita",
  motivo_situacao: "",
  em_area_verde: null,
  data_plantio: null as string | null,
  data_plantio_precisao: "",
  data_plantio_fonte: "",
};

let arvore: typeof base = base;
const edicoes: Record<string, unknown>[] = [];

const servidor = criarServidor(
  http.get(`${API}/api/v1/eu`, () => HttpResponse.json(EU)),
  http.get(`${API}/api/v1/arvores/a-1`, () => HttpResponse.json(arvore)),
  http.get(`${API}/api/v1/arvores/a-1/historico`, () => HttpResponse.json([])),
  http.get(`${API}/api/v1/evidencias`, () => HttpResponse.json([])),
  http.get(`${API}/api/v1/especies`, () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  http.patch(`${API}/api/v1/arvores/a-1`, async ({ request }) => {
    edicoes.push((await request.json()) as Record<string, unknown>);
    return HttpResponse.json(arvore);
  }),
);

beforeAll(() => {
  servidor.listen({ onUnhandledRequest: "error" });
  configurarCliente({ urlBase: API, origem: "web", obterToken: () => "t" });
});
afterEach(() => {
  servidor.resetHandlers();
  arvore = base;
  edicoes.length = 0;
});
afterAll(() => servidor.close());

async function abrir() {
  const { criarRoteador } = await import("../rotas");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <RouterProvider
        router={criarRoteador(createMemoryHistory({ initialEntries: ["/inventario/arvores/a-1"] }))}
      />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

describe("data de plantio na ficha da árvore", () => {
  it("mostra a data com a precisão e a fonte: plantada em 2019", async () => {
    arvore = {
      ...base,
      data_plantio: "2019-01-01",
      data_plantio_precisao: "ano",
      data_plantio_fonte: "importação: Inventário 2019",
    };
    await abrir();
    expect(await screen.findByTestId("data-plantio")).toHaveTextContent("Plantada em 2019");
    expect(screen.getByText("Fonte: importação: Inventário 2019")).toBeInTheDocument();
    expect(screen.queryByText("Estimada")).toBeNull();
  });

  it("marca a data estimada pela detecção", async () => {
    arvore = {
      ...base,
      data_plantio: "2018-01-01",
      data_plantio_precisao: "estimada",
      data_plantio_fonte: "estimada pela detecção",
    };
    await abrir();
    expect(await screen.findByTestId("data-plantio")).toHaveTextContent(
      "Plantada por volta de 2018",
    );
    expect(screen.getByText("Estimada")).toBeInTheDocument();
  });

  it("sem data, explica que a linha do tempo usa o cadastro", async () => {
    await abrir();
    expect(
      await screen.findByText(
        /Sem data de plantio; a linha do tempo do mapa usa a data do cadastro/,
      ),
    ).toBeInTheDocument();
  });
});

describe("edição da data de plantio", () => {
  async function abrirEdicao() {
    const usuario = await abrir();
    await usuario.click(await screen.findByRole("button", { name: /Editar/ }));
    return { usuario, dialogo: await screen.findByRole("dialog") };
  }

  it("o formato digitado define a precisão e vai ao servidor", async () => {
    const { usuario, dialogo } = await abrirEdicao();
    await usuario.type(within(dialogo).getByLabelText("Data de plantio"), "03/2019");
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar" }));
    await vi.waitFor(() => expect(edicoes).toHaveLength(1));
    expect(edicoes[0]).toMatchObject({ data_plantio: "2019-03-01", data_plantio_precisao: "mes" });
  });

  it("data estimada manda a precisão estimada", async () => {
    const { usuario, dialogo } = await abrirEdicao();
    await usuario.type(within(dialogo).getByLabelText("Data de plantio"), "2015");
    await usuario.click(within(dialogo).getByRole("checkbox", { name: "Data estimada" }));
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar" }));
    await vi.waitFor(() => expect(edicoes).toHaveLength(1));
    expect(edicoes[0]).toMatchObject({
      data_plantio: "2015-01-01",
      data_plantio_precisao: "estimada",
    });
  });

  it("texto fora dos formatos trava o botão e explica", async () => {
    const { usuario, dialogo } = await abrirEdicao();
    await usuario.type(within(dialogo).getByLabelText("Data de plantio"), "ontem");
    expect(within(dialogo).getByText(/Use dd\/mm\/aaaa, mm\/aaaa ou aaaa, sem data/)).toBeVisible();
    expect(within(dialogo).getByRole("button", { name: "Salvar" })).toBeDisabled();
  });

  it("apagar o texto remove a data; sem mexer, nada de plantio é enviado", async () => {
    arvore = { ...base, data_plantio: "2019-01-01", data_plantio_precisao: "ano" };
    const { usuario, dialogo } = await abrirEdicao();
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar" }));
    await vi.waitFor(() => expect(edicoes).toHaveLength(1));
    expect(edicoes[0]).not.toHaveProperty("data_plantio");
  });

  it("limpar o campo manda data nula", async () => {
    arvore = { ...base, data_plantio: "2019-01-01", data_plantio_precisao: "ano" };
    const { usuario, dialogo } = await abrirEdicao();
    await usuario.clear(within(dialogo).getByLabelText("Data de plantio"));
    await usuario.click(within(dialogo).getByRole("button", { name: "Salvar" }));
    await vi.waitFor(() => expect(edicoes).toHaveLength(1));
    expect(edicoes[0]).toMatchObject({ data_plantio: null });
  });
});
