import { configurarCliente, type Eu } from "@itree/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { criarServidor } from "./servidorPadrao";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { COR_POR_VALOR, ROTULOS_CLASSES_ARBORIZACAO } from "../mapa/coropletica";
import { RAMPA_CALOR, ZOOM_INDIVIDUAL_ARVORES } from "../mapa/calor";
import { filtroArvoreIndividual } from "../mapa/simbologia";
import { mapasCriados } from "./mapaFalso";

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
// O MapLibre precisa de WebGL, ausente no jsdom: a tela usa um mapa falso.
vi.mock("maplibre-gl", () => ({ setWorkerUrl: () => undefined, Marker: vi.fn() }));
vi.mock("../mapa/Mapa", async () => ({
  Mapa: (await import("./MapaFalsoComponente")).MapaFalsoComponente,
}));
vi.mock("../mapa/simbologia", async (original) => ({
  ...(await original<typeof import("../mapa/simbologia")>()),
  registrarIcones: vi.fn(),
  aoFaltarImagem: vi.fn(),
}));

const API = "http://api.teste";

const GESTOR: Eu = {
  id: "u-g",
  nome: "Gil Gestor",
  email: "gil@itree.teste",
  papeis: ["gestor"],
  permissoes: ["mapa.ler", "inventario.ler"],
  territorios: [{ id: "t", nome: "Fortaleza", tipo: "municipio" }],
  ambiente: "desenvolvimento",
};

const BAIRRO = {
  type: "Feature",
  id: "b-1",
  geometry: {
    type: "Polygon",
    coordinates: [
      [
        [-38.56, -3.76],
        [-38.55, -3.76],
        [-38.55, -3.75],
        [-38.56, -3.75],
        [-38.56, -3.76],
      ],
    ],
  },
  properties: { nome: "Meireles", tipo: "bairro" },
};

/** Praça e unidade de conservação do dado real do Fortaleza em Mapas (mapas 99 e 737). */
const AREAS_VERDES = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      id: "av-1",
      geometry: BAIRRO.geometry,
      properties: {
        nome: "Largo do Mercado",
        nome_popular: "Praça dos Correios",
        tipo: "praca",
        tipo_rotulo: "Praça",
        orgao_gestor: "UrbFor",
        esfera: "Municipal",
        ato_legal: "",
        area_m2: 1234.5,
        fonte: "Fortaleza em Mapas (Ipplan Fortaleza): Praças de Fortaleza, URBFOR",
        licenca:
          "Termos da API do Fortaleza em Mapas: uso livre, com citação obrigatória da fonte.",
        data_referencia: "2019-01-01",
        ingerido_em: "2026-11-11T12:00:00Z",
      },
    },
    {
      type: "Feature",
      id: "av-2",
      geometry: BAIRRO.geometry,
      properties: {
        nome: "ARIE Prof. Abreu Matos",
        nome_popular: "",
        tipo: "unidade_conservacao",
        tipo_rotulo: "Unidade de conservação",
        orgao_gestor: "SEUMA",
        esfera: "Municipal",
        ato_legal: "LEI N° 10.463, DE 31 DE MARÇO DE 2016",
        area_m2: 188371.5,
        fonte: "Fortaleza em Mapas (Ipplan Fortaleza): Unidades de Conservação, SEUMA e CEUC/SEMA",
        licenca:
          "Termos da API do Fortaleza em Mapas: uso livre, com citação obrigatória da fonte.",
        data_referencia: "2023-01-01",
        ingerido_em: "2026-11-11T12:00:00Z",
      },
    },
  ],
};
const consultasAreasVerdes: URL[] = [];
let situacaoFonteAreasVerdes: Record<string, unknown> = {
  ultima_importacao: "2026-11-01T04:00:00Z",
  dias: 10,
  limite_dias: 60,
  desatualizada: false,
};

const servidor = criarServidor(
  http.get(`${API}/api/v1/areas-verdes`, ({ request }) => {
    consultasAreasVerdes.push(new URL(request.url));
    return HttpResponse.json({ ...AREAS_VERDES, situacao_da_fonte: situacaoFonteAreasVerdes });
  }),
  http.get(`${API}/api/v1/eu`, () => HttpResponse.json(GESTOR)),
  http.get(`${API}/api/v1/mapa/camadas`, () =>
    HttpResponse.json({
      territorios: [],
      areas_verdes: [
        {
          tipo: "praca",
          quantidade: 484,
          fontes: ["Fortaleza em Mapas (Ipplan Fortaleza): Praças de Fortaleza, URBFOR"],
          licencas: [
            "Termos da API do Fortaleza em Mapas: uso livre, com citação obrigatória da fonte.",
          ],
          data_referencia_mais_antiga: "2019-01-01",
          ingerido_em: "2026-11-11T12:00:00Z",
          subtipos: { praca: 432, areninha: 19, calcadao: 5, rotatoria: 1, sem_denominacao: 27 },
        },
      ],
      iluminacao: {
        quantidade: 2,
        fonte: "Prefeitura de Fortaleza, SEINF: Pontos de iluminação pública (dados abertos)",
        fonte_url: "https://dados.fortaleza.ce.gov.br/x.xlsx",
        licenca: "Creative Commons Atribuição-CompartilhaIgual (CC BY-SA)",
        data_referencia: "2022-11-16",
        ingerido_em: "2026-11-15T12:00:00Z",
      },
      arvores: { total: 3, sem_localizacao: 0, atualizado_em: null },
      ocorrencias: null,
      limites_escopo: null,
    }),
  ),
  http.get(`${API}/api/v1/territorios/geojson`, () =>
    HttpResponse.json({ type: "FeatureCollection", features: [BAIRRO] }),
  ),
  http.get(`${API}/api/v1/mapa/busca`, ({ request }) => {
    const q = new URL(request.url).searchParams.get("q");
    return HttpResponse.json(
      q === "mei"
        ? [
            {
              tipo: "territorio",
              id: "b-1",
              rotulo: "Meireles",
              descricao: "Bairro",
              localizacao: null,
              limites: [-38.56, -3.76, -38.55, -3.75],
            },
          ]
        : [
            {
              tipo: "coordenada",
              id: null,
              rotulo: "-3.700000, -38.500000",
              descricao: "Coordenada",
              localizacao: { longitude: -38.5, latitude: -3.7 },
              limites: null,
            },
          ],
    );
  }),
);

beforeAll(() => {
  servidor.listen({ onUnhandledRequest: "error" });
  configurarCliente({ urlBase: API, origem: "web", obterToken: () => "t" });
});
beforeEach(() => {
  mapasCriados.length = 0;
  consultasAreasVerdes.length = 0;
  situacaoFonteAreasVerdes = {
    ultima_importacao: "2026-11-01T04:00:00Z",
    dias: 10,
    limite_dias: 60,
    desatualizada: false,
  };
});
afterEach(() => servidor.resetHandlers());
afterAll(() => servidor.close());

async function abrirMapa(rota = "/mapa") {
  const { criarRoteador } = await import("../rotas");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <RouterProvider router={criarRoteador(createMemoryHistory({ initialEntries: [rota] }))} />
    </QueryClientProvider>,
  );
  await screen.findByRole("region", { name: "Mapa de árvores e ocorrências" }, { timeout: 3000 });
  return vi.waitFor(() => {
    expect(mapasCriados).toHaveLength(1);
    return mapasCriados[0]!;
  });
}

const feicoesRealcadas = (m: (typeof mapasCriados)[number]) => m.dadosDe("destaque").features;

async function buscarBairro(usuario: ReturnType<typeof userEvent.setup>) {
  await usuario.type(screen.getByRole("combobox", { name: "Busca global" }), "mei");
  await usuario.click(await screen.findByRole("option", { name: /Meireles/ }));
}

describe("realce do bairro buscado (RF-MAPA-011)", () => {
  it("destaca o polígono ao escolher o bairro na busca, abaixo do anel da seleção", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    expect(feicoesRealcadas(mapa)).toEqual([]);

    await buscarBairro(usuario);

    expect(await screen.findByText("Bairro em destaque:")).toBeInTheDocument();
    expect(feicoesRealcadas(mapa)).toHaveLength(1);
    expect(feicoesRealcadas(mapa)[0]!.properties.nome).toBe("Meireles");
    expect(mapa.fitBounds).toHaveBeenCalledWith([-38.56, -3.76, -38.55, -3.75], expect.anything());
    // C-39: a máscara esmaece o exterior, abaixo das árvores (que mantêm a cor); o
    // contorno fica abaixo do anel de seleção. Nada tinge o interior do bairro.
    expect(mapa.camadas.find((c) => c.id === "destaque-preenchimento")?.antesDe).toBe(
      "arvores-pontos",
    );
    const mascara = mapa.dadosDe("destaque-mascara").features;
    expect(mascara).toHaveLength(1);
    expect(
      (mascara[0] as unknown as { geometry: { coordinates: unknown[] } }).geometry.coordinates,
    ).toHaveLength(2);
    expect(mapa.camadas.find((c) => c.id === "destaque-contorno")?.antesDe).toBe("selecao");
  });

  it("enquadra deixando de fora a largura do painel de camadas (R3-21)", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await buscarBairro(usuario);
    await vi.waitFor(() =>
      expect(mapa.fitBounds).toHaveBeenCalledWith(
        [-38.56, -3.76, -38.55, -3.75],
        expect.objectContaining({ padding: expect.objectContaining({ left: 60 + 332 }) }),
      ),
    );
  });

  it("remove o realce no próximo clique no mapa", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await buscarBairro(usuario);
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toHaveLength(1));

    act(() => mapa.emitir("click"));

    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toEqual([]));
    expect(screen.queryByText("Bairro em destaque:")).not.toBeInTheDocument();
  });

  it("remove o realce ao limpar e em uma nova busca", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await buscarBairro(usuario);
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toHaveLength(1));

    await usuario.click(screen.getByRole("button", { name: "Limpar destaque do bairro" }));
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toEqual([]));

    await buscarBairro(usuario);
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toHaveLength(1));
    await usuario.type(screen.getByRole("combobox", { name: "Busca global" }), "-3.7, -38.5");
    await usuario.click(await screen.findByRole("option", { name: /Coordenada/ }));
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toEqual([]));
  });
});

describe("seletor de território no cabeçalho", () => {
  const MEIRELES = { id: "b-1", nome: "Meireles", tipo: "bairro" } as const;
  const ALDEOTA = { id: "b-2", nome: "Aldeota", tipo: "bairro" } as const;
  const LIMITES_ESCOPO = [-38.7, -3.9, -38.4, -3.6];

  beforeEach(() => {
    localStorage.clear();
    servidor.use(
      http.get(`${API}/api/v1/eu`, () =>
        HttpResponse.json({ ...GESTOR, territorios: [MEIRELES, ALDEOTA] }),
      ),
      http.get(`${API}/api/v1/mapa/camadas`, () =>
        HttpResponse.json({
          territorios: [],
          arvores: { total: 3, sem_localizacao: 0, atualizado_em: null },
          ocorrencias: null,
          limites_escopo: LIMITES_ESCOPO,
        }),
      ),
    );
  });
  afterEach(() => localStorage.clear());

  it("enquadra e realça o bairro escolhido, como na busca", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?lon=-38.5&lat=-3.7&zoom=12");
    mapa.fitBounds.mockClear();
    expect(feicoesRealcadas(mapa)).toEqual([]);

    await usuario.selectOptions(await screen.findByRole("combobox", { name: "Território" }), "b-1");

    expect(await screen.findByText("Bairro em destaque:")).toBeInTheDocument();
    expect(feicoesRealcadas(mapa)[0]!.properties.nome).toBe("Meireles");
    expect(mapa.fitBounds).toHaveBeenCalledWith([-38.56, -3.76, -38.55, -3.75], expect.anything());
  });

  it("voltar a todo o escopo limpa o realce e enquadra o escopo", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?lon=-38.5&lat=-3.7&zoom=12");
    const seletor = await screen.findByRole("combobox", { name: "Território" });
    await usuario.selectOptions(seletor, "b-1");
    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toHaveLength(1));
    mapa.fitBounds.mockClear();

    await usuario.selectOptions(seletor, "");

    await vi.waitFor(() => expect(feicoesRealcadas(mapa)).toEqual([]));
    expect(mapa.fitBounds).toHaveBeenCalledWith(LIMITES_ESCOPO, expect.anything());
  });

  it("abrir o mapa com um território já escolhido não mexe na câmera", async () => {
    localStorage.setItem("itree:territorio-ativo:u-g", "b-1");
    const mapa = await abrirMapa("/mapa?lon=-38.5&lat=-3.7&zoom=12");
    await screen.findByRole("combobox", { name: "Território" });
    expect(mapa.fitBounds).not.toHaveBeenCalled();
    expect(feicoesRealcadas(mapa)).toEqual([]);
  });
});

describe("arborização do entorno (Censo 2022)", () => {
  const CAMADAS = ["arborizacao-entorno-preenchimento", "arborizacao-entorno-sem-dado"];
  const DADOS = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        id: "b-1",
        geometry: BAIRRO.geometry,
        properties: { nome: "Aldeota", valor: 64.73, faces_com_arvore: 938, faces: 1449 },
      },
      {
        type: "Feature",
        id: "b-3",
        geometry: BAIRRO.geometry,
        properties: { nome: "Sem Censo", valor: null, faces_com_arvore: null, faces: null },
      },
    ],
    proveniencia: {
      id: "arborizacao_faces_com_arvore",
      nome: "Faces de quadra com árvores (Censo 2022)",
      fonte: "IBGE, Censo Demográfico 2022",
      licenca: "Não declarada no FTP do IBGE",
      data_referencia: "2022-07-31",
      ingerido_em: "2026-11-11T12:00:00Z",
      definicao: "Definição vinda da API: faces de quadra com ao menos uma árvore.",
    },
  };
  const pedidos: URL[] = [];

  beforeEach(() => {
    pedidos.length = 0;
    servidor.use(
      http.get(`${API}/api/v1/indicadores/externos/arborizacao-entorno`, ({ request }) => {
        pedidos.push(new URL(request.url));
        return HttpResponse.json(DADOS);
      }),
    );
  });

  it("fica no grupo Contexto (fontes externas), desligada por padrão e sem baixar nada", async () => {
    const mapa = await abrirMapa();
    const grupo = (await screen.findByText("Contexto (fontes externas)")).closest("details")!;
    const caixa = within(grupo).getByRole("checkbox", {
      name: /Arborização do entorno \(Censo 2022\)/,
    });
    expect(caixa).not.toBeChecked();
    expect(within(grupo).getByText(/Fonte: IBGE, Censo 2022/)).toBeInTheDocument();
    expect(pedidos).toHaveLength(0);
    for (const id of CAMADAS)
      expect(mapa.setLayoutProperty).not.toHaveBeenCalledWith(id, "visibility", "visible");
    expect(screen.queryByText("Sem dado")).not.toBeInTheDocument();
  });

  it("pinta por classe com um só matiz e põe o bairro sem dado em hachura própria", async () => {
    const mapa = await abrirMapa();
    const pintura = mapa.camadaDe("arborizacao-entorno-preenchimento")!;
    // Abaixo do contorno dos bairros, que continua por cima.
    expect(pintura.antesDe).toBe("bairros-contorno");
    expect(pintura.paint!["fill-color"]).toEqual(COR_POR_VALOR);
    expect(mapa.camadaDe("arborizacao-entorno-sem-dado")!.paint!["fill-pattern"]).toBe(
      "hachura-sem-dado",
    );
  });

  it("ao ligar a camada, a legenda abre sozinha, mesmo com o painel de camadas aberto (R3-22)", async () => {
    const usuario = userEvent.setup();
    await abrirMapa();
    await usuario.click(
      await screen.findByRole("checkbox", { name: /Arborização do entorno \(Censo 2022\)/ }),
    );
    const legenda = await screen.findByRole("region", { name: "Legenda" });
    expect(within(legenda).getByRole("button", { name: /Legenda/ })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("os grupos de contexto e ambientais começam recolhidos, e abrem quando a camada vem ligada (R3-21)", async () => {
    await abrirMapa();
    const contexto = (await screen.findByText("Contexto (fontes externas)")).closest("details")!;
    expect(contexto).not.toHaveAttribute("open");
    // Territoriais segue aberto: é onde ficam as camadas de uso diário.
    expect(screen.getByText("Territoriais").closest("details")).toHaveAttribute("open");
  });

  it("o grupo de contexto abre quando a camada já vem ligada pelo endereço", async () => {
    await abrirMapa("/mapa?arborizacao_entorno=1");
    const contexto = (await screen.findByText("Contexto (fontes externas)")).closest("details")!;
    expect(contexto).toHaveAttribute("open");
  });

  it("ao ligar, carrega uma vez, mostra a camada e a legenda com fonte e definição", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(
      await screen.findByRole("checkbox", { name: /Arborização do entorno \(Censo 2022\)/ }),
    );

    await vi.waitFor(() => expect(mapa.dadosDe("arborizacao-entorno").features).toHaveLength(2));
    expect(pedidos).toHaveLength(1);
    // A proveniência não vira feição do mapa.
    expect(
      (mapa.dadosDe("arborizacao-entorno") as unknown as Record<string, unknown>).proveniencia,
    ).toBeUndefined();
    for (const id of CAMADAS)
      expect(mapa.setLayoutProperty).toHaveBeenCalledWith(id, "visibility", "visible");

    const legenda = await screen.findByRole("region", { name: "Legenda" });
    // A legenda abriu sozinha ao ligar a camada (R3-22): não há o que clicar.
    expect(within(legenda).getByRole("button", { name: "Legenda" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    for (const rotulo of ROTULOS_CLASSES_ARBORIZACAO)
      expect(within(legenda).getByText(rotulo)).toBeInTheDocument();
    expect(within(legenda).getByText("Sem dado")).toBeInTheDocument();
    expect(within(legenda).getByText("Fonte: IBGE, Censo 2022.")).toBeInTheDocument();
    expect(await within(legenda).findByText(/Definição vinda da API/)).toBeInTheDocument();

    // Fontes dos dados: órgão, licença, ingestão e ano de referência.
    expect(
      screen.getByText(
        /IBGE, Censo Demográfico 2022 · Não declarada no FTP do IBGE.*dados de 2022/,
      ),
    ).toBeInTheDocument();
  });

  it("desligar esconde a camada e a legenda, sem nova consulta ao religar", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?arborizacao_entorno=1");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    const caixa = await screen.findByRole("checkbox", {
      name: /Arborização do entorno \(Censo 2022\)/,
    });
    expect(caixa).toBeChecked();
    await usuario.click(caixa);
    const visibilidade = () =>
      mapa.setLayoutProperty.mock.calls
        .filter(([id]) => id === "arborizacao-entorno-preenchimento")
        .at(-1)?.[2];
    await vi.waitFor(() => expect(visibilidade()).toBe("none"));
    await usuario.click(caixa);
    await vi.waitFor(() => expect(visibilidade()).toBe("visible"));
    expect(pedidos).toHaveLength(1);
  });

  it("a dica do bairro mostra o percentual e a base, ou diz que não há dado", async () => {
    const mapa = await abrirMapa("/mapa?arborizacao_entorno=1");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    act(() =>
      mapa.emitir(
        "mousemove",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[0]!.properties }] },
        "arborizacao-entorno-preenchimento",
      ),
    );
    expect(
      await screen.findByText("Aldeota · 64,7% das faces com árvore (938 de 1.449 faces)"),
    ).toBeInTheDocument();
    act(() =>
      mapa.emitir(
        "mousemove",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[1]!.properties }] },
        "arborizacao-entorno-sem-dado",
      ),
    );
    expect(await screen.findByText("Sem Censo · sem dado do Censo 2022")).toBeInTheDocument();
  });

  it("clicar no bairro abre o painel com percentual, base e toda a proveniência (M-18)", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?arborizacao_entorno=1");
    await vi.waitFor(() => expect(mapa.dadosDe("arborizacao-entorno").features).toHaveLength(2));
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    // Espera a proveniência chegar ao estado (a legenda a mostra).
    await screen.findByText(/IBGE, Censo Demográfico 2022 · Não declarada/);

    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[0]!.properties }] },
        "arborizacao-entorno-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", {
      name: "Arborização do entorno do bairro",
    });
    expect(within(painel).getByText("Aldeota")).toBeInTheDocument();
    expect(within(painel).getByText("64,7%")).toBeInTheDocument();
    expect(within(painel).getByText("938 de 1.449 faces")).toBeInTheDocument();
    expect(within(painel).getByText(/Definição vinda da API/)).toBeInTheDocument();
    expect(within(painel).getByText(/Fonte:/).parentElement).toHaveTextContent(
      "IBGE, Censo Demográfico 2022",
    );
    expect(within(painel).getByText(/Licença:/).parentElement).toHaveTextContent(
      "Não declarada no FTP do IBGE",
    );
    expect(within(painel).getByText(/Data de referência:/).parentElement).toHaveTextContent(
      "31/07/2022 · ingerido em",
    );

    await usuario.click(within(painel).getByRole("button", { name: "Fechar detalhes" }));
    expect(
      screen.queryByRole("complementary", { name: "Arborização do entorno do bairro" }),
    ).toBeNull();
  });

  it("bairro sem dado diz isso, sem 0%, e árvore sob o clique tem prioridade", async () => {
    const mapa = await abrirMapa("/mapa?arborizacao_entorno=1");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    mapa.renderizadas = [{ properties: { id: "a-1", quantidade: 1 } }];
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[1]!.properties }] },
        "arborizacao-entorno-sem-dado",
      ),
    );
    expect(
      screen.queryByRole("complementary", { name: "Arborização do entorno do bairro" }),
    ).toBeNull();

    mapa.renderizadas = [];
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[1]!.properties }] },
        "arborizacao-entorno-sem-dado",
      ),
    );
    const painel = await screen.findByRole("complementary", {
      name: "Arborização do entorno do bairro",
    });
    expect(within(painel).getByText(/Sem dado do Censo 2022 para este bairro/)).toBeInTheDocument();
    expect(within(painel).queryByText(/%/)).toBeNull();
  });
});

describe("áreas verdes (praças, parques e unidades de conservação)", () => {
  const camadasAreas = [
    "areas-verdes-preenchimento",
    "areas-verdes-hachura",
    "areas-verdes-contorno",
    "areas-verdes-contorno-uc",
  ];
  const visibilidades = (m: (typeof mapasCriados)[number], ligada: boolean) =>
    camadasAreas.every((id) =>
      m.setLayoutProperty.mock.calls.some(
        (c) => c[0] === id && c[2] === (ligada ? "visible" : "none"),
      ),
    );

  it("fica no grupo Territoriais, desligada por padrão e sem baixar nada", async () => {
    const mapa = await abrirMapa();
    const painel = screen.getByRole("complementary", { name: "Camadas e filtros" });
    const camada = within(painel).getByRole("checkbox", { name: "Áreas verdes" });
    expect(camada).not.toBeChecked();
    expect(camada.closest("details")).toHaveTextContent("Territoriais");
    // Camadas criadas, ocultas, abaixo das árvores.
    expect(mapa.camadas.map((c) => c.id)).toEqual(expect.arrayContaining(camadasAreas));
    const ordem = mapa.camadas.map((c) => c.id);
    expect(ordem.indexOf("areas-verdes-preenchimento")).toBeLessThan(
      ordem.indexOf("arvores-pontos"),
    );
    await vi.waitFor(() => expect(visibilidades(mapa, false)).toBe(true));
    expect(consultasAreasVerdes).toHaveLength(0);
    expect(screen.queryByText("Áreas verdes — tipo")).not.toBeInTheDocument();
  });

  it("tem hachura própria por tipo sobre o preenchimento, com o mesmo filtro (R3-23)", async () => {
    const mapa = await abrirMapa();
    const hachura = mapa.camadaDe("areas-verdes-hachura")!;
    expect(hachura.type).toBe("fill");
    expect(JSON.stringify(hachura.paint!["fill-pattern"])).toContain("hachura-area-verde-parque");
    const ordem = mapa.camadas.map((c) => c.id);
    expect(ordem.indexOf("areas-verdes-hachura")).toBeGreaterThan(
      ordem.indexOf("areas-verdes-preenchimento"),
    );
  });

  it("ao ligar, carrega a camada uma vez e mostra a legenda com um item por tipo", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));

    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    expect(consultasAreasVerdes).toHaveLength(1);
    expect(consultasAreasVerdes[0]!.searchParams.get("precisao")).toBe("5");
    await vi.waitFor(() => expect(visibilidades(mapa, true)).toBe(true));

    const legenda = screen.getByRole("region", { name: "Legenda" });
    // Com o painel de camadas aberto, a legenda começa recolhida (C-09).
    const alternar = within(legenda).getByRole("button", { name: /Legenda/ });
    if (alternar.getAttribute("aria-expanded") === "false") await usuario.click(alternar);
    expect(within(legenda).getByText("Áreas verdes — tipo")).toBeInTheDocument();
    for (const tipo of ["Praça", "Parque urbano", "Unidade de conservação"])
      expect(within(legenda).getByText(tipo)).toBeInTheDocument();

    // Desligar e ligar de novo não baixa outra vez.
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));
    expect(consultasAreasVerdes).toHaveLength(1);
  });

  it("mostra a fonte, a licença e as datas em Fontes dos dados", async () => {
    const usuario = userEvent.setup();
    await abrirMapa();
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));
    expect(await screen.findByText(/Praça: Fortaleza em Mapas.*dados de 2019/)).toHaveTextContent(
      /uso livre, com citação obrigatória da fonte.*ingerido em/,
    );
  });

  it("avisa no painel de camadas quando a fonte das áreas verdes está desatualizada", async () => {
    situacaoFonteAreasVerdes = {
      ultima_importacao: "2026-08-01T04:00:00Z",
      dias: 71,
      limite_dias: 60,
      desatualizada: true,
    };
    const usuario = userEvent.setup();
    await abrirMapa();
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));
    expect(
      await screen.findByText(/Fonte desatualizada: última importação há 71 dias/),
    ).toBeInTheDocument();
  });

  it("não avisa quando a fonte das áreas verdes está em dia", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(screen.getByRole("checkbox", { name: "Áreas verdes" }));
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    expect(screen.queryByText(/Fonte desatualizada/)).toBeNull();
  });

  it("o preenchimento não usa a cor Boa das árvores e tem uma cor por tipo", async () => {
    const { CORES_AREA_VERDE } = await import("../mapa/simbologia");
    const { CORES_CONDICAO } = await import("../mapa/simbologia");
    const cores = Object.values(CORES_AREA_VERDE);
    expect(new Set(cores).size).toBe(3);
    expect(cores).not.toContain(CORES_CONDICAO.boa);
    const mapa = await abrirMapa();
    const preenchimento = mapa.camadas.find((c) => c.id === "areas-verdes-preenchimento");
    expect(preenchimento?.type).toBe("fill");
    expect(JSON.stringify(preenchimento)).not.toContain(CORES_CONDICAO.boa);
  });

  it("clicar numa área mostra nome, tipo e fonte, e o painel pode ser fechado", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));

    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 1, y: 1 }, features: [{ properties: AREAS_VERDES.features[0]!.properties }] },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).getByText("Largo do Mercado")).toBeInTheDocument();
    expect(within(painel).getByText("Praça")).toBeInTheDocument();
    expect(within(painel).getByText(/Fonte:/).parentElement).toHaveTextContent(/URBFOR/);
    expect(within(painel).getByText(/Dados de 2019/)).toBeInTheDocument();

    await usuario.click(within(painel).getByRole("button", { name: "Fechar detalhes" }));
    expect(screen.queryByRole("complementary", { name: "Detalhes da área verde" })).toBeNull();
  });

  it("filtra as praças por subtipo, com a contagem de cada um, sem esconder parques e unidades", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    const seletor = await screen.findByRole("combobox", { name: "Subtipo das praças" });
    expect(within(seletor).getByRole("option", { name: "Areninha (19)" })).toBeInTheDocument();
    expect(within(seletor).getByRole("option", { name: "Calçadão (5)" })).toBeInTheDocument();
    expect(
      within(seletor).getByRole("option", { name: "Sem denominação oficial (27)" }),
    ).toBeInTheDocument();
    const contorno = () =>
      mapa.setFilter.mock.calls.filter((c) => c[0] === "areas-verdes-contorno").at(-1)?.[1];
    const semFiltroDeSubtipo = ["!=", ["get", "tipo"], "unidade_conservacao"];
    // Sem escolha, nenhum filtro de subtipo na camada.
    await vi.waitFor(() => expect(contorno()).toEqual(semFiltroDeSubtipo));

    await usuario.selectOptions(seletor, "areninha");
    const esconderOutrasPracas = [
      "any",
      ["!=", ["get", "tipo"], "praca"],
      ["==", ["get", "subtipo"], "areninha"],
    ];
    await vi.waitFor(() => {
      expect(mapa.setFilter).toHaveBeenCalledWith(
        "areas-verdes-preenchimento",
        esconderOutrasPracas,
      );
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-contorno", [
        "all",
        ["!=", ["get", "tipo"], "unidade_conservacao"],
        esconderOutrasPracas,
      ]);
    });

    await usuario.selectOptions(seletor, "");
    await vi.waitFor(() => expect(contorno()).toEqual(semFiltroDeSubtipo));
  });

  it("o filtro de subtipo vem da URL e só aparece com a camada ligada", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1&subtipo_praca=calcadao");
    expect(await screen.findByRole("combobox", { name: "Subtipo das praças" })).toHaveValue(
      "calcadao",
    );
    await vi.waitFor(() =>
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-preenchimento", [
        "any",
        ["!=", ["get", "tipo"], "praca"],
        ["==", ["get", "subtipo"], "calcadao"],
      ]),
    );
  });

  it("não mostra o filtro de subtipo com a camada desligada", async () => {
    await abrirMapa();
    expect(screen.queryByRole("combobox", { name: "Subtipo das praças" })).toBeNull();
  });

  it("o painel da área mostra o subtipo da praça quando não é uma praça comum", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        {
          point: { x: 1, y: 1 },
          features: [
            {
              properties: {
                ...AREAS_VERDES.features[0]!.properties,
                nome: "Areninha do Pici",
                subtipo: "areninha",
                subtipo_rotulo: "Areninha",
              },
            },
          ],
        },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).getByText("Praça · Areninha")).toBeInTheDocument();
  });

  it("o painel da praça adotada diz Adotada, com a categoria e o ano, e nunca o nome do adotante", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        {
          point: { x: 1, y: 1 },
          features: [
            {
              properties: {
                ...AREAS_VERDES.features[0]!.properties,
                adotada: true,
                adocoes: 2,
                // O MapLibre devolve a lista da propriedade como texto JSON.
                adocao_tipos: JSON.stringify(["Empresa"]),
                adocao_ano_referencia: 2023,
              },
            },
          ],
        },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).getByText("Adotada")).toBeInTheDocument();
    expect(within(painel).getByText(/2 termos de adoção registrados/)).toHaveTextContent(
      /referência 2023 · empresa/,
    );
    expect(within(painel).getByText(/O nome do adotante não é importado/)).toBeInTheDocument();
  });

  it("o painel de uma área sem adoção não diz Adotada", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        {
          point: { x: 1, y: 1 },
          features: [{ properties: { ...AREAS_VERDES.features[0]!.properties, adotada: false } }],
        },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).queryByText("Adotada")).toBeNull();
  });

  it("o filtro Só praças adotadas esconde o resto da camada e vem da URL", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    const caixa = await screen.findByRole("checkbox", { name: "Só praças adotadas" });
    expect(caixa).not.toBeChecked();
    const soAdotadas = ["==", ["get", "adotada"], true];
    const semUc = ["!=", ["get", "tipo"], "unidade_conservacao"];
    await usuario.click(caixa);
    await vi.waitFor(() => {
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-preenchimento", soAdotadas);
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-contorno", [
        "all",
        semUc,
        soAdotadas,
      ]);
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-contorno-uc", [
        "all",
        ["==", ["get", "tipo"], "unidade_conservacao"],
        soAdotadas,
      ]);
    });
    await usuario.click(caixa);
    await vi.waitFor(() =>
      expect(mapa.setFilter).toHaveBeenLastCalledWith("areas-verdes-contorno-uc", [
        "==",
        ["get", "tipo"],
        "unidade_conservacao",
      ]),
    );
  });

  it("Só praças adotadas se combina com o subtipo e só aparece com a camada ligada", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1&adotadas=1&subtipo_praca=calcadao");
    expect(await screen.findByRole("checkbox", { name: "Só praças adotadas" })).toBeChecked();
    await vi.waitFor(() =>
      expect(mapa.setFilter).toHaveBeenCalledWith("areas-verdes-preenchimento", [
        "all",
        ["any", ["!=", ["get", "tipo"], "praca"], ["==", ["get", "subtipo"], "calcadao"]],
        ["==", ["get", "adotada"], true],
      ]),
    );
  });

  it("não mostra Só praças adotadas com a camada de áreas verdes desligada", async () => {
    await abrirMapa();
    expect(screen.queryByRole("checkbox", { name: "Só praças adotadas" })).toBeNull();
  });

  it("o painel da unidade de conservação mostra o código do CNUC e agrupa as feições", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        {
          point: { x: 1, y: 1 },
          features: [
            {
              properties: {
                ...AREAS_VERDES.features[1]!.properties,
                nome: "APA do Estuário do Rio Ceará",
                esfera: "Estadual",
                codigo_cnuc: "0000.23.0951",
                esfera_cnuc: "Estadual",
                area_m2: 22818.88,
                feicoes_da_unidade: 4,
                area_total_da_unidade_m2: 27349927.15,
              },
            },
          ],
        },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).getByText(/Código no CNUC:/)).toHaveTextContent(
      "Código no CNUC: 0000.23.0951 · esfera estadual",
    );
    expect(within(painel).getByText(/Esta unidade aparece em 4 feições no mapa/)).toHaveTextContent(
      "Esta unidade aparece em 4 feições no mapa; área somada: 27.349.927 m².",
    );
    expect(within(painel).getByText("Área informada: 22.819 m²")).toBeInTheDocument();
    expect(
      within(painel).getByText(/conferidos com o CNUC \(MMA\), licença CC BY/),
    ).toBeInTheDocument();
  });

  it("unidade com uma só feição e sem conferência não mostra agrupamento nem código", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        {
          point: { x: 1, y: 1 },
          features: [
            {
              properties: {
                ...AREAS_VERDES.features[1]!.properties,
                codigo_cnuc: "",
                feicoes_da_unidade: 1,
                area_total_da_unidade_m2: 188371.5,
              },
            },
          ],
        },
        "areas-verdes-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", { name: "Detalhes da área verde" });
    expect(within(painel).queryByText(/Código no CNUC/)).toBeNull();
    expect(within(painel).queryByText(/aparece em/)).toBeNull();
  });

  it("árvore sob o clique tem prioridade sobre a área verde", async () => {
    const mapa = await abrirMapa("/mapa?areas_verdes=1");
    await vi.waitFor(() => expect(mapa.dadosDe("areas-verdes").features).toHaveLength(2));
    mapa.renderizadas = [{ properties: { id: "a-1", quantidade: 1 } }];

    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 1, y: 1 }, features: [{ properties: AREAS_VERDES.features[0]!.properties }] },
        "areas-verdes-preenchimento",
      ),
    );
    expect(screen.queryByRole("complementary", { name: "Detalhes da área verde" })).toBeNull();
  });

  it("o painel da árvore informa em qual área verde ela está", async () => {
    servidor.use(
      http.get(`${API}/api/v1/arvores/a-1`, () =>
        HttpResponse.json({
          id: "a-1",
          codigo: "ARV-000001",
          especie: null,
          especie_estado: "informada",
          especie_texto_original: "Oiti",
          localizacao: { longitude: -38.54, latitude: -3.75 },
          localizacao_origem: "importada",
          precisao_m: null,
          endereco: "Rua 1",
          bairro: null,
          medidas_atuais: [],
          ocorrencias_abertas: 0,
          em_area_verde: { id: "av-1", nome: "Largo do Mercado", tipo: "praca" },
        }),
      ),
      http.get(`${API}/api/v1/evidencias`, () => HttpResponse.json([])),
    );
    await abrirMapa("/mapa?selecao=arvore:a-1");
    const painel = await screen.findByRole("complementary", { name: "Detalhes da seleção" });
    expect(await within(painel).findByText(/Em área verde:/)).toHaveTextContent(
      "Em área verde: Largo do Mercado",
    );
  });
});

describe("painel de camadas: grupo Filtros (R2-06)", () => {
  it("começa recolhido e sem contagem quando nenhum filtro está ativo", async () => {
    await abrirMapa();
    const grupo = (await screen.findByText("Filtros")).closest("details")!;
    expect(grupo).not.toHaveAttribute("open");
    expect(within(grupo).queryByText(/ativo/)).not.toBeInTheDocument();
  });

  it("mostra no título do grupo recolhido quantos filtros estão ativos", async () => {
    await abrirMapa("/mapa?condicao_aparente=ruim&sem_inspecao_dias=365");
    const grupo = (await screen.findByText("Filtros")).closest("details")!;
    expect(grupo).not.toHaveAttribute("open");
    expect(within(grupo).getByText("2 ativos")).toBeInTheDocument();
  });

  it("guarda os seletores de filtro no grupo, fora de Camadas e Árvores", async () => {
    await abrirMapa();
    const grupo = (await screen.findByText("Filtros")).closest("details")!;
    expect(within(grupo).getByLabelText("Condição aparente")).toBeInTheDocument();
    expect(within(grupo).getByLabelText("Identificação da espécie")).toBeInTheDocument();
  });
});

describe("agrupamentos legíveis no zoom afastado (R2-07)", () => {
  it("ocorrências ficam acima das árvores e nunca cedem lugar", async () => {
    servidor.use(
      http.get(`${API}/api/v1/eu`, () =>
        HttpResponse.json({ ...GESTOR, permissoes: [...GESTOR.permissoes, "ocorrencias.ler"] }),
      ),
    );
    const mapa = await abrirMapa();
    await vi.waitFor(() => expect(mapa.getLayer("ocorrencias-grupos")).toBeDefined());
    const ordem = mapa.camadas.map((c) => c.id);
    for (const ocorrencia of ["ocorrencias-grupos", "ocorrencias-pontos"])
      for (const arvore of ["arvores-pontos", "arvores-calor"])
        expect(ordem.indexOf(ocorrencia)).toBeGreaterThan(ordem.indexOf(arvore));
    expect(mapa.getLayer("ocorrencias-grupos")?.layout?.["icon-allow-overlap"]).toBe(true);
    expect(mapa.getLayer("ocorrencias-pontos")?.layout?.["icon-allow-overlap"]).toBe(true);
  });
});

describe("Supressão anual (PRODES Caatinga) (F-02)", () => {
  const DADOS = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        id: "s-1",
        geometry: BAIRRO.geometry,
        properties: { ano: 2021, data_imagem: "2021-07-23", area_ha: 10.03, satelite: "landsat8" },
      },
    ],
    proveniencia: {
      nome: "Supressão anual (PRODES Caatinga)",
      fonte: "INPE, TerraBrasilis (PRODES Caatinga)",
      licenca: "Não declarada para os dados.",
      ingerido_em: "2026-11-13T12:00:00Z",
      ano_inicial: 2004,
      ano_final: 2025,
      quantidade: 1304,
      escala: "polígonos de cerca de 1 ha ou mais, leitura anual, escala regional",
    },
  };
  const pedidos: URL[] = [];

  beforeEach(() => {
    pedidos.length = 0;
    servidor.use(
      http.get(`${API}/api/v1/eu`, () =>
        HttpResponse.json({ ...GESTOR, permissoes: [...GESTOR.permissoes, "alertas.ler"] }),
      ),
      http.get(`${API}/api/v1/mapa/supressao-anual`, ({ request }) => {
        pedidos.push(new URL(request.url));
        return HttpResponse.json(DADOS);
      }),
    );
  });

  it("fica no grupo Ambientais, desligada por padrão e sem baixar nada", async () => {
    const mapa = await abrirMapa();
    const grupo = (await screen.findByText("Ambientais — sinais externos")).closest("details")!;
    const caixa = within(grupo).getByRole("checkbox", {
      name: /Supressão anual \(PRODES Caatinga\)/,
    });
    expect(caixa).not.toBeChecked();
    expect(within(grupo).getByText(/Camada de referência, não é alerta/)).toBeInTheDocument();
    expect(pedidos).toHaveLength(0);
    expect(mapa.setLayoutProperty).not.toHaveBeenCalledWith(
      "supressao-anual-preenchimento",
      "visibility",
      "visible",
    );
  });

  it("ao ligar, carrega uma vez e a legenda mostra o intervalo de anos e a escala", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(
      await screen.findByRole("checkbox", { name: /Supressão anual \(PRODES Caatinga\)/ }),
    );
    await vi.waitFor(() => expect(mapa.dadosDe("supressao-anual").features).toHaveLength(1));
    expect(pedidos).toHaveLength(1);
    expect(
      (mapa.dadosDe("supressao-anual") as unknown as Record<string, unknown>).proveniencia,
    ).toBeUndefined();
    expect(mapa.setLayoutProperty).toHaveBeenCalledWith(
      "supressao-anual-preenchimento",
      "visibility",
      "visible",
    );
    const legenda = await screen.findByRole("region", { name: "Legenda" });
    // A legenda abriu sozinha ao ligar a camada (R3-22): não há o que clicar.
    expect(within(legenda).getByRole("button", { name: "Legenda" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    const bloco = within(legenda).getByTestId("legenda-supressao");
    expect(await within(bloco).findByText("2004")).toBeInTheDocument();
    expect(within(bloco).getByText("2025")).toBeInTheDocument();
    expect(within(bloco).getByText(/≥ ~1 ha, anual, escala regional/)).toBeInTheDocument();
    expect(within(bloco).getByText(/Não é alerta nem prova irregularidade/)).toBeInTheDocument();
  });

  it("a dica do polígono mostra o ano, a data da imagem e a área", async () => {
    const mapa = await abrirMapa("/mapa?supressao_anual=1");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    act(() =>
      mapa.emitir(
        "mousemove",
        { point: { x: 5, y: 5 }, features: [{ properties: DADOS.features[0]!.properties }] },
        "supressao-anual-preenchimento",
      ),
    );
    expect(
      await screen.findByText("Supressão mapeada em 2021 · imagem de 23/07/2021 · 10 ha"),
    ).toBeInTheDocument();
  });
});

describe("mapa de calor das árvores no zoom afastado", () => {
  it("o calor fica sob os pontos e some ao aproximar; os pontos só aparecem a partir do zoom 15", async () => {
    const mapa = await abrirMapa();
    const calor = mapa.getLayer("arvores-calor") as unknown as {
      type: string;
      antesDe?: string;
      maxzoom?: number;
      paint: Record<string, unknown>;
    };
    expect(calor.type).toBe("heatmap");
    expect(calor.antesDe).toBe("arvores-pontos");
    expect(calor.maxzoom).toBe(ZOOM_INDIVIDUAL_ARVORES);
    // O peso é a densidade (por hectare) das células dos pontos da SEFIN, edição 2023.
    expect(JSON.stringify(calor.paint["heatmap-weight"])).toContain('["get","densidade"]');
    expect(mapa.fontes.get("calor")!.tiles![0]).toContain(
      "/api/v1/mapa/tiles/calor_levantamento/{z}/{x}/{y}?edicao=2023",
    );
    const pontos = mapa.camadaDe("arvores-pontos") as { filter?: unknown; minzoom?: number };
    expect(pontos.filter).toEqual(filtroArvoreIndividual);
    expect(pontos.minzoom).toBe(ZOOM_INDIVIDUAL_ARVORES);
    // Não há mais bolhas de grupo de árvores.
    expect(mapa.getLayer("arvores-grupos")).toBeUndefined();
  });

  it("a rampa vai do verde ao vermelho e é transparente onde não há árvore", () => {
    for (const rampa of Object.values(RAMPA_CALOR)) {
      expect(rampa[0]![0]).toBe(0);
      expect(rampa[0]![1]).toMatch(/, 0\)$/);
      expect(rampa.at(-1)![0]).toBe(1);
    }
  });

  it("a legenda explica o calor no lugar do anel de grupo", async () => {
    await abrirMapa();
    const usuario = userEvent.setup();
    const botao = screen.queryByRole("button", { name: "Legenda" });
    if (botao && botao.getAttribute("aria-expanded") === "false") await usuario.click(botao);
    expect(await screen.findByTestId("legenda-calor")).toHaveTextContent(
      "Densidade das árvores mapeadas pela prefeitura (SEFIN, 2023)",
    );
    expect(screen.queryByText("Grupo: o anel mostra a pior condição")).not.toBeInTheDocument();
  });
});

describe("iluminação pública (SEINF)", () => {
  const ATRIBUICAO = "Prefeitura de Fortaleza, SEINF, dados abertos (CC BY-SA)";
  const PONTO = {
    id: "904705",
    logradouro: "HERACLITO GRACA, AV",
    poste: "CONCRETO DUPLO T",
    altura_min_m: 5,
    altura_max_m: 10,
    lampadas: "SODIO 400 W (2)",
  };

  it("fica no grupo Contexto, desligada por padrão, em MVT e só a partir do zoom 15", async () => {
    const mapa = await abrirMapa();
    const grupo = (await screen.findByText("Contexto (fontes externas)")).closest("details")!;
    expect(within(grupo).getByRole("checkbox", { name: /Iluminação pública/ })).not.toBeChecked();
    const camada = mapa.camadaDe("iluminacao-pontos")!;
    expect(camada.minzoom).toBe(15);
    expect(camada.layout!.visibility).toBe("none");
    expect(mapa.setLayoutProperty).not.toHaveBeenCalledWith(
      "iluminacao-pontos",
      "visibility",
      "visible",
    );
    expect(mapa.fontes.get("iluminacao")!.tiles![0]).toContain("/api/v1/mapa/tiles/iluminacao/");
    // Abaixo das árvores: entra antes delas no desenho.
    const ordem = mapa.camadas.map((c) => c.id);
    expect(ordem.indexOf("iluminacao-pontos")).toBeLessThan(ordem.indexOf("arvores-pontos"));
    expect(screen.queryByTestId("legenda-iluminacao")).not.toBeInTheDocument();
  });

  it("ao ligar, mostra a camada e a legenda explica 'aproxime para ver' abaixo do zoom 15", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(await screen.findByRole("checkbox", { name: /Iluminação pública/ }));
    expect(mapa.setLayoutProperty).toHaveBeenCalledWith(
      "iluminacao-pontos",
      "visibility",
      "visible",
    );
    const legenda = await screen.findByTestId("legenda-iluminacao");
    expect(within(legenda).getByText(/Aproxime para ver/)).toBeInTheDocument();
    expect(within(legenda).getByText(`Fonte: ${ATRIBUICAO}.`)).toBeInTheDocument();
    // O painel de camadas também avisa, junto do controle.
    expect(screen.getAllByText(/Aproxime o mapa para ver os pontos de iluminação/)).toHaveLength(1);
  });

  it("com o zoom a partir de 15 o aviso some, mas a atribuição fica", async () => {
    const usuario = userEvent.setup();
    await abrirMapa("/mapa?iluminacao=1&zoom=16");
    // Com o painel de camadas aberto, a legenda começa recolhida.
    await usuario.click(await screen.findByRole("button", { name: "Legenda" }));
    const legenda = await screen.findByTestId("legenda-iluminacao");
    expect(within(legenda).queryByText(/Aproxime para ver/)).not.toBeInTheDocument();
    expect(within(legenda).getByText(`Fonte: ${ATRIBUICAO}.`)).toBeInTheDocument();
    expect(
      screen.getByText(/Iluminação pública: Prefeitura de Fortaleza, SEINF/),
    ).toBeInTheDocument();
    expect(screen.getByText(/dados de 16\/11\/2022/)).toBeInTheDocument();
  });

  it("clicar no ponto mostra, em texto, logradouro, poste, lâmpadas e a fonte", async () => {
    const mapa = await abrirMapa("/mapa?iluminacao=1&zoom=16");
    mapa.renderizadas = [];
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 1, y: 1 }, features: [{ properties: PONTO }] },
        "iluminacao-pontos",
      ),
    );
    const painel = await screen.findByRole("complementary", {
      name: "Detalhes do ponto de iluminação",
    });
    expect(within(painel).getByText(/Heraclito Graca, Av/)).toBeInTheDocument();
    expect(within(painel).getByText(/Concreto Duplo T, 5 a 10 m/)).toBeInTheDocument();
    expect(within(painel).getByText("SODIO 400 W (2)")).toBeInTheDocument();
    expect(within(painel).getByText(ATRIBUICAO, { exact: false })).toBeInTheDocument();
  });

  it("uma árvore por cima do ponto leva o clique, não o painel do poste", async () => {
    const mapa = await abrirMapa("/mapa?iluminacao=1&zoom=16");
    mapa.renderizadas = [{ properties: { id: "a-1" } }];
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 1, y: 1 }, features: [{ properties: PONTO }] },
        "iluminacao-pontos",
      ),
    );
    expect(
      screen.queryByRole("complementary", { name: "Detalhes do ponto de iluminação" }),
    ).not.toBeInTheDocument();
  });
});

describe("população e renda por bairro", () => {
  const COLECAO = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        id: "b-1",
        geometry: BAIRRO.geometry,
        properties: {
          id: "b-1",
          nome: "Aldeota",
          densidade: 10987,
          arvores_por_mil: 0.09,
          renda: 10572,
          idh: 0.8666,
          populacao: 42580,
          arvores: 4,
          estimada: 45274,
        },
      },
      {
        type: "Feature",
        id: "b-3",
        geometry: BAIRRO.geometry,
        properties: {
          id: "b-3",
          nome: "Aracapé",
          densidade: 5000,
          arvores_por_mil: 0,
          renda: 2000,
          idh: null,
          populacao: 30000,
          arvores: 0,
          estimada: null,
        },
      },
    ],
    indicadores: [
      ["densidade", "Densidade populacional", "hab/km²", false, [5688, 8722, 11023, 14008]],
      [
        "arvores_por_mil",
        "Árvores por 1.000 habitantes",
        "por 1.000 hab.",
        true,
        [0.1, 0.3, 0.6, 1],
      ],
      ["renda", "Rendimento médio do responsável", "R$", false, [1636, 2063, 2801, 4207]],
      ["idh", "IDH 2010", "IDH", false, [0.226, 0.292, 0.37, 0.52]],
    ].map(([id, nome, unidade, provisorio, quebras]) => ({
      id,
      nome,
      unidade,
      provisorio,
      ressalva: provisorio
        ? "Conta só as árvores cadastradas; valor baixo pode ser falta de cadastro."
        : "",
      aviso: "",
      quebras,
      bairros_com_dado: 2,
      proveniencia: {
        fonte: id === "idh" ? "SDE, Prefeitura de Fortaleza" : "IBGE, Censo Demográfico 2022",
        licenca: "Não declarada no FTP do IBGE",
        data_referencia: id === "idh" ? "2010-12-31" : "2022-07-31",
        ingerido_em: "2026-11-21T12:00:00Z",
        versao: "20260520",
        definicao: "Definição vinda da API.",
        metodo: "Método vindo da API.",
      },
    })),
    estimativa: {
      ano: 2026,
      populacao: 2582360,
      versao: "20261029",
      hipotese: "Estimativa iTree, não dado oficial: supõe crescimento uniforme entre os bairros.",
    },
  };
  const pedidos: URL[] = [];

  beforeEach(() => {
    pedidos.length = 0;
    servidor.use(
      http.get(`${API}/api/v1/indicadores/externos/populacao`, ({ request }) => {
        pedidos.push(new URL(request.url));
        return HttpResponse.json(COLECAO);
      }),
    );
  });

  it("fica no grupo Contexto, desligada por padrão, sem baixar nada e sem seletor", async () => {
    const mapa = await abrirMapa();
    const grupo = (await screen.findByText("Contexto (fontes externas)")).closest("details")!;
    const caixa = within(grupo).getByRole("checkbox", { name: /População e renda por bairro/ });
    expect(caixa).not.toBeChecked();
    expect(within(grupo).queryByRole("combobox", { name: "Indicador por bairro" })).toBeNull();
    expect(pedidos).toHaveLength(0);
    for (const id of ["populacao-preenchimento", "populacao-sem-dado"])
      expect(mapa.setLayoutProperty).not.toHaveBeenCalledWith(id, "visibility", "visible");
    expect(screen.queryByRole("region", { name: "Legenda da população e renda" })).toBeNull();
  });

  it("ao ligar, carrega uma vez e mostra legenda com classes por quantis, fonte e sem dado", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(
      await screen.findByRole("checkbox", { name: /População e renda por bairro/ }),
    );
    await vi.waitFor(() => expect(mapa.dadosDe("populacao-bairros").features).toHaveLength(2));
    expect(pedidos).toHaveLength(1);
    // Os indicadores e a estimativa não viram feição do mapa.
    expect(
      (mapa.dadosDe("populacao-bairros") as unknown as Record<string, unknown>).indicadores,
    ).toBeUndefined();
    for (const id of ["populacao-preenchimento", "populacao-sem-dado"])
      expect(mapa.setLayoutProperty).toHaveBeenCalledWith(id, "visibility", "visible");

    const legenda = await screen.findByRole("region", { name: "Legenda da população e renda" });
    expect(await within(legenda).findByText("Menos de 5.688 hab/km²")).toBeInTheDocument();
    expect(within(legenda).getByText("14.008 hab/km² ou mais")).toBeInTheDocument();
    expect(within(legenda).getByText("Sem dado")).toBeInTheDocument();
    expect(
      within(legenda).getByText(/Fonte: IBGE, Censo Demográfico 2022 · dados de 2022/),
    ).toBeInTheDocument();
    expect(within(legenda).getByText(/quintis/)).toBeInTheDocument();
    // Densidade não é provisória.
    expect(within(legenda).queryByText("Provisório")).toBeNull();
    // A cor segue as quebras (quantis) da API.
    await vi.waitFor(() =>
      expect(mapa.setPaintProperty).toHaveBeenCalledWith(
        "populacao-preenchimento",
        "fill-color",
        expect.arrayContaining(["step", ["get", "densidade"], 5688, 8722, 11023, 14008]),
      ),
    );
  });

  it("árvores por 1.000 habitantes leva o selo provisório e a ressalva do inventário", async () => {
    const usuario = userEvent.setup();
    const mapa = await abrirMapa("/mapa?populacao=densidade");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    await usuario.selectOptions(
      screen.getByRole("combobox", { name: "Indicador por bairro" }),
      "arvores_por_mil",
    );
    const legenda = await screen.findByRole("region", { name: "Legenda da população e renda" });
    expect(await within(legenda).findByText("Provisório")).toBeInTheDocument();
    expect(
      within(legenda).getByText(/pode indicar falta de cadastro, não falta de árvores/),
    ).toBeInTheDocument();
    expect(within(legenda).getByText(/não é índice oficial/)).toBeInTheDocument();
    await vi.waitFor(() =>
      expect(mapa.setFilter).toHaveBeenCalledWith("populacao-sem-dado", [
        "==",
        ["typeof", ["get", "arvores_por_mil"]],
        "null",
      ]),
    );
    expect(pedidos).toHaveLength(1); // trocar o indicador não baixa de novo
  });

  it("o IDH mostra o ano e o aviso de que não é atual", async () => {
    const usuario = userEvent.setup();
    await abrirMapa("/mapa?populacao=idh");
    const legenda = await screen.findByRole("region", { name: "Legenda da população e renda" });
    expect(await within(legenda).findByText(/Dado de 2010/)).toBeInTheDocument();
    expect(within(legenda).getByText(/não é atual/)).toBeInTheDocument();
    expect(usuario).toBeTruthy();
  });

  it("clicar no bairro mostra os valores, a estimativa iTree com a hipótese e a proveniência", async () => {
    const mapa = await abrirMapa("/mapa?populacao=densidade");
    await vi.waitFor(() => expect(mapa.dadosDe("populacao-bairros").features).toHaveLength(2));
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 1, y: 1 }, features: [{ properties: COLECAO.features[0]!.properties }] },
        "populacao-preenchimento",
      ),
    );
    const painel = await screen.findByRole("complementary", {
      name: "População e renda do bairro",
    });
    expect(within(painel).getByText("42.580 pessoas")).toBeInTheDocument();
    expect(within(painel).getByText("10.987 hab/km²")).toBeInTheDocument();
    expect(within(painel).getByText("0,867")).toBeInTheDocument();
    expect(
      within(painel).getByText(/Estimativa iTree para 2026: cerca de 45.274 pessoas/),
    ).toBeInTheDocument();
    expect(within(painel).getByText(/supõe crescimento uniforme/)).toBeInTheDocument();
    expect(within(painel).getByText(/Definição vinda da API/)).toBeInTheDocument();
  });

  it("Fontes dos dados mostra a estimativa com a hipótese e a fonte desatualizada", async () => {
    servidor.use(
      http.get(`${API}/api/v1/mapa/camadas`, () =>
        HttpResponse.json({
          territorios: [],
          areas_verdes: [],
          iluminacao: null,
          populacao: [
            {
              fonte: "estimativa_populacao",
              nome: "Estimativa anual da população de Fortaleza (IBGE)",
              versao: "20261029",
              ultima_conferencia: "2026-09-01T10:00:00Z",
              falhou: false,
              desatualizada: true,
            },
          ],
          arvores: null,
          ocorrencias: null,
          limites_escopo: null,
        }),
      ),
    );
    await abrirMapa("/mapa?populacao=densidade");
    await vi.waitFor(() => expect(pedidos).toHaveLength(1));
    expect(
      await screen.findByText(/Estimativa iTree por bairro \(não é dado oficial\)/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Estimativa anual da população de Fortaleza \(IBGE\): versão 20261029/),
    ).toHaveTextContent("desatualizada");
  });
});

describe("árvores mapeadas pela prefeitura (SEFIN)", () => {
  const PONTO = {
    id: "1",
    ano: "2023",
    bairro: "Meireles",
    fonte: "Fonte sintética da SEFIN",
    data: "2023-07-01",
  };
  const FRASE = "Ponto de levantamento aéreo. Não foi conferido em campo e não informa a espécie.";

  function importadas(...edicoes: string[]) {
    servidor.use(
      http.get(`${API}/api/v1/mapa/camadas`, () =>
        HttpResponse.json({
          territorios: [],
          areas_verdes: [],
          iluminacao: null,
          populacao: [],
          arvores: null,
          ocorrencias: null,
          limites_escopo: null,
          levantamentos: ["2016", "2023"].map((edicao) => ({
            edicao,
            sem_dado: !edicoes.includes(edicao),
          })),
        }),
      ),
    );
  }

  const caixa = (ano: string) =>
    screen.findByRole("checkbox", {
      name: new RegExp(`Árvores mapeadas pela prefeitura, ${ano}`),
    });

  it("duas camadas independentes, desligadas por padrão, com símbolos diferentes", async () => {
    importadas("2016", "2023");
    const mapa = await abrirMapa();
    for (const ano of ["2016", "2023"]) {
      expect(await caixa(ano)).not.toBeChecked();
      const camada = mapa.camadaDe(`levantamento-${ano}`)!;
      expect(camada.minzoom).toBe(15);
      expect(camada.layout!.visibility).toBe("none");
      expect(mapa.fontes.get(`levantamento-${ano}`)!.tiles![0]).toContain(
        `/api/v1/mapa/tiles/levantamento_${ano}/`,
      );
    }
    // Forma, não só cor: anel vazado em 2016, ponto cheio menor em 2023.
    const anel = mapa.camadaDe("levantamento-2016")!.paint!;
    const ponto = mapa.camadaDe("levantamento-2023")!.paint!;
    expect(anel["circle-color"]).toBe("rgba(0, 0, 0, 0)");
    expect(ponto["circle-color"]).not.toBe(anel["circle-color"]);
    expect(ponto["circle-radius"]).not.toEqual(anel["circle-radius"]);
    const ordem = mapa.camadas.map((c) => c.id);
    expect(ordem.indexOf("levantamento-2023")).toBeLessThan(ordem.indexOf("arvores-pontos"));
  });

  it("ao ligar, mostra só a edição escolhida e pede para aproximar", async () => {
    importadas("2016", "2023");
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    await usuario.click(await caixa("2016"));
    await vi.waitFor(() =>
      expect(mapa.setLayoutProperty).toHaveBeenCalledWith(
        "levantamento-2016",
        "visibility",
        "visible",
      ),
    );
    expect(mapa.setLayoutProperty).not.toHaveBeenCalledWith(
      "levantamento-2023",
      "visibility",
      "visible",
    );
    expect(
      screen.getByText(/Aproxime o mapa para ver as árvores mapeadas pela prefeitura/),
    ).toBeInTheDocument();
    expect(await screen.findByTestId("legenda-levantamentos")).toHaveTextContent(
      "Árvores mapeadas pela prefeitura, 2016",
    );
  });

  it("o clique mostra ano, bairro, fonte, data e a frase do ponto não conferido", async () => {
    importadas("2023");
    const mapa = await abrirMapa("/mapa?levantamento_2023=1&zoom=16");
    await vi.waitFor(() => expect(mapa.getLayer("levantamento-2023")).toBeDefined());
    act(() =>
      mapa.emitir(
        "click",
        { point: { x: 5, y: 5 }, features: [{ properties: PONTO }] },
        "levantamento-2023",
      ),
    );
    const painel = await screen.findByRole("complementary", {
      name: "Detalhes do ponto de levantamento",
    });
    for (const texto of ["2023", "Meireles", "Fonte sintética da SEFIN", "01/07/2023", FRASE])
      expect(painel).toHaveTextContent(texto);
    expect(screen.queryByText(/Aproxime o mapa para ver as árvores mapeadas/)).toBeNull();
  });

  it("sem importação, as camadas e o calor aparecem como indisponíveis, sem erro", async () => {
    importadas();
    await abrirMapa();
    await vi.waitFor(async () => expect(await caixa("2016")).toBeDisabled());
    expect(await caixa("2023")).toBeDisabled();
    expect(
      screen.getByText("Indisponível: o levantamento de 2023 ainda não foi importado."),
    ).toBeInTheDocument();
    const usuario = userEvent.setup();
    const botao = screen.getByRole("button", { name: "Legenda" });
    if (botao.getAttribute("aria-expanded") === "false") await usuario.click(botao);
    expect(await screen.findByTestId("legenda-calor")).toHaveTextContent(
      "Mapa de calor indisponível: o levantamento de 2023 ainda não foi importado.",
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("o seletor da legenda troca a edição do mapa de calor", async () => {
    importadas("2016", "2023");
    const usuario = userEvent.setup();
    const mapa = await abrirMapa();
    const botao = await screen.findByRole("button", { name: "Legenda" });
    if (botao.getAttribute("aria-expanded") === "false") await usuario.click(botao);
    const seletor = await screen.findByRole("group", { name: "Edição do mapa de calor" });
    expect(within(seletor).getByRole("button", { name: "2023" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const fonte = mapa.fontes.get("calor")!;
    await usuario.click(within(seletor).getByRole("button", { name: "2016" }));
    await vi.waitFor(() => expect(fonte.tiles![0]).toContain("edicao=2016"));
    expect(screen.getByTestId("legenda-calor")).toHaveTextContent("(SEFIN, 2016)");
  });
});
