import { configurarCliente, type Eu, type Pacote } from "@itree/api-client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { codificarArea } from "../mapa/areaUrl";
import type { PoligonoGeoJson } from "../mapa/desenho";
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
vi.mock("maplibre-gl", () => ({ setWorkerUrl: () => undefined }));
// O andamento é consultado de novo a cada 2 s; no teste, a cada 40 ms.
vi.mock("../paginas/analises/pacotePesquisa", async (original) => ({
  ...(await original<typeof import("../paginas/analises/pacotePesquisa")>()),
  INTERVALO_ANDAMENTO_MS: 40,
}));

const API = "http://api.teste";

const ANALISTA: Eu = {
  id: "u-ana",
  nome: "Ana Analista",
  email: "ana@itree.teste",
  papeis: ["analista_ambiental"],
  permissoes: ["inventario.ler", "relatorios.ler", "relatorios.exportar", "mapa.ler"],
  territorios: [{ id: "t", nome: "Fortaleza", tipo: "municipio" }],
  ambiente: "desenvolvimento",
};
let eu: Eu = ANALISTA;

const BAIRROS = [
  { id: "b-aldeota", nome: "Aldeota" },
  { id: "b-coco", nome: "Cocó" },
  { id: "b-meireles", nome: "Meireles" },
];

function camada(
  id: string,
  titulo: string,
  linhas: number,
  extra: Partial<{ padrao: boolean; permitida: boolean; bytes_estimados: number }> = {},
) {
  return {
    id,
    titulo,
    descricao: `Descrição de ${titulo}.`,
    linhas,
    bytes_estimados: linhas * 300,
    padrao: ["arvores", "bairros", "areas_verdes"].includes(id),
    permitida: true,
    ...extra,
  };
}
const CAMADAS = [
  camada("arvores", "Árvores", 4200),
  camada("bairros", "Bairros e indicadores", 121, { bytes_estimados: 700_000 }),
  camada("areas_verdes", "Áreas verdes", 300),
  camada("ocorrencias", "Ocorrências", 80),
  camada("deteccoes", "Detecções (observações)", 12),
  camada("edificacoes", "Edificações", 695_000, { bytes_estimados: 292_000_000 }),
  camada("iluminacao", "Iluminação pública", 1500),
];

function pacote(extra: Partial<Pacote> = {}): Pacote {
  return {
    id: "p-1",
    estado: "concluido",
    recorte_descricao: "Todo o escopo territorial da pessoa (cidade)",
    contagem: "todas",
    camadas: ["arvores", "bairros", "areas_verdes"],
    etapa: "Pronto",
    camadas_prontas: 3,
    camadas_total: 3,
    linhas_por_camada: { arvores: 4200 },
    nome_arquivo: "itree-pesquisa-20261128-abcd1234.zip",
    tamanho_bytes: 1_572_864,
    sha256: "a".repeat(64),
    erro: "",
    criado_em: "2026-11-28T12:00:00Z",
    concluido_em: "2026-11-28T12:01:00Z",
    expira_em: "2026-12-05T12:01:00Z",
    url_download: "https://s3.teste/pacote.zip?X-Amz-Signature=abc",
    sintetico: false,
    ...extra,
  };
}

const estimativas: Record<string, unknown>[] = [];
const pedidos: Record<string, unknown>[] = [];
let historico: Pacote[] = [];
let respostaCriar: { status: number; corpo: object } | null = null;
let falhaEstimativa: { status: number; corpo: object } | null = null;

const servidor = criarServidor(
  http.get(`${API}/api/v1/eu`, () => HttpResponse.json(eu)),
  http.get(`${API}/api/v1/territorios`, () =>
    HttpResponse.json({ count: 3, next: null, previous: null, results: BAIRROS }),
  ),
  http.get(`${API}/api/v1/relatorios/catalogo`, () =>
    HttpResponse.json({
      analises: [{ id: "arvores_por_bairro", titulo: "Árvores por bairro", definicao: "d" }],
    }),
  ),
  http.get(`${API}/api/v1/relatorios/analise`, () =>
    HttpResponse.json({
      id: "arvores_por_bairro",
      titulo: "Árvores por bairro",
      definicao: "d",
      fonte: "Registros da plataforma",
      periodo: { inicio: "2025-11-10", fim: "2026-11-10" },
      calculado_em: "2026-11-10T12:00:00Z",
      por_bairro: true,
      linhas: [{ rotulo: "Aldeota", valor: 88 }],
      total: 88,
    }),
  ),
  http.post(`${API}/api/v1/exportacoes/pacote/estimativa`, async ({ request }) => {
    estimativas.push((await request.json()) as Record<string, unknown>);
    if (falhaEstimativa) {
      return HttpResponse.json(falhaEstimativa.corpo, { status: falhaEstimativa.status });
    }
    return HttpResponse.json({
      recorte: "Todo o escopo",
      contagem: "todas",
      camadas: CAMADAS,
      limite_imediato: 20000,
    });
  }),
  http.post(`${API}/api/v1/exportacoes/pacote`, async ({ request }) => {
    pedidos.push((await request.json()) as Record<string, unknown>);
    const r = respostaCriar ?? { status: 201, corpo: pacote() };
    return HttpResponse.json(r.corpo, { status: r.status });
  }),
  http.get(`${API}/api/v1/exportacoes/pacotes`, () => HttpResponse.json(historico)),
);

beforeAll(() => {
  servidor.listen({ onUnhandledRequest: "error" });
  configurarCliente({ urlBase: API, origem: "web", obterToken: () => "t" });
});
afterEach(() => {
  servidor.resetHandlers();
  eu = ANALISTA;
  estimativas.length = 0;
  pedidos.length = 0;
  historico = [];
  respostaCriar = null;
  falhaEstimativa = null;
});
afterAll(() => servidor.close());

async function abrir(caminho = "/analises") {
  const { criarRoteador } = await import("../rotas");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <RouterProvider router={criarRoteador(createMemoryHistory({ initialEntries: [caminho] }))} />
    </QueryClientProvider>,
  );
  return screen.findByRole("region", { name: "Pacote para pesquisa" });
}

const POLIGONO: PoligonoGeoJson = {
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
};

describe("seção Pacote para pesquisa", () => {
  it("aparece para quem exporta e some para quem só lê", async () => {
    const secao = await abrir();
    expect(within(secao).getByText(/Sem dados pessoais nem fotos/)).toBeVisible();
    expect(within(secao).getByRole("button", { name: "Gerar pacote" })).toBeVisible();
  });

  it("não aparece sem a permissão de exportar", async () => {
    eu = { ...ANALISTA, permissoes: ["inventario.ler", "relatorios.ler"] };
    const { criarRoteador } = await import("../rotas");
    render(
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider
          router={criarRoteador(createMemoryHistory({ initialEntries: ["/analises"] }))}
        />
      </QueryClientProvider>,
    );
    await screen.findByRole("heading", { name: "Análises e relatórios" });
    expect(screen.queryByRole("region", { name: "Pacote para pesquisa" })).toBeNull();
    expect(estimativas).toHaveLength(0);
  });

  it("estima linhas e tamanho de cada camada, com as camadas padrão marcadas", async () => {
    const secao = await abrir();
    const arvores = await within(secao).findByRole("checkbox", { name: /Árvores/ });
    expect(arvores).toBeChecked();
    expect(within(secao).getByRole("checkbox", { name: /Bairros e indicadores/ })).toBeChecked();
    expect(within(secao).getByRole("checkbox", { name: /Áreas verdes/ })).toBeChecked();
    expect(within(secao).getByRole("checkbox", { name: /Ocorrências/ })).not.toBeChecked();
    expect(within(secao).getByRole("checkbox", { name: /Edificações/ })).not.toBeChecked();
    expect(within(secao).getByText(/4\.200 linhas/)).toBeVisible();
    // 4.200 + 121 + 300 linhas; 1.260.000 + 700.000 + 90.000 bytes
    expect(within(secao).getByText(/Total estimado/)).toHaveTextContent(
      /4\.621\s+linhas, cerca de\s+2 MB/,
    );
    expect(estimativas[0]).toEqual({ recorte: { tipo: "cidade" }, contagem: "todas" });
  });

  it("a camada de edificações avisa do tamanho e da fila", async () => {
    const usuario = userEvent.setup();
    const secao = await abrir();
    await within(secao).findByRole("checkbox", { name: /Edificações/ });
    const aviso = within(secao).getByRole("note");
    expect(aviso).toHaveTextContent(/Camada pesada: 695\.000 contornos/);
    expect(aviso).toHaveTextContent(/278 MB/);
    expect(aviso).toHaveTextContent(/vai para a fila/);
    await usuario.click(within(secao).getByRole("checkbox", { name: /Edificações/ }));
    expect(within(secao).getByText(/Total estimado/)).toHaveTextContent(
      /699\.621\s+linhas, cerca de\s+280 MB/,
    );
  });

  it("camada sem permissão fica desabilitada e fora do pedido", async () => {
    const usuario = userEvent.setup();
    const original = CAMADAS[3]!;
    CAMADAS[3] = { ...original, permitida: false };
    try {
      const secao = await abrir();
      const ocorrencias = await within(secao).findByRole("checkbox", { name: /Ocorrências/ });
      expect(ocorrencias).toBeDisabled();
      expect(within(secao).getByText(/Você não tem permissão para esta camada/)).toBeVisible();
      await usuario.click(within(secao).getByRole("button", { name: "Gerar pacote" }));
      await waitFor(() => expect(pedidos).toHaveLength(1));
      expect(pedidos[0]!.camadas).not.toContain("ocorrencias");
    } finally {
      CAMADAS[3] = original;
    }
  });

  it("escolhe bairros com busca e envia os ids no recorte", async () => {
    const usuario = userEvent.setup();
    const secao = await abrir();
    await usuario.click(within(secao).getByRole("radio", { name: "Bairros" }));
    expect(within(secao).getByRole("button", { name: "Gerar pacote" })).toBeDisabled();
    expect(within(secao).getByText("Escolha ao menos um bairro.")).toBeVisible();
    await usuario.type(within(secao).getByLabelText("Buscar bairro"), "coco");
    const lista = within(secao).getByRole("list", { name: "Bairros" });
    expect(within(lista).getAllByRole("checkbox")).toHaveLength(1); // sem acento nem caixa
    await usuario.click(within(lista).getByRole("checkbox", { name: "Cocó" }));
    await usuario.clear(within(secao).getByLabelText("Buscar bairro"));
    await usuario.click(within(lista).getByRole("checkbox", { name: "Meireles" }));
    expect(within(secao).getByText("2 bairros escolhidos.")).toBeVisible();
    await waitFor(() =>
      expect(estimativas.at(-1)).toEqual({
        recorte: { tipo: "bairros", bairros: ["b-coco", "b-meireles"] },
        contagem: "todas",
      }),
    );
    await usuario.click(await within(secao).findByRole("button", { name: "Gerar pacote" }));
    await waitFor(() => expect(pedidos).toHaveLength(1));
    expect(pedidos[0]).toMatchObject({
      recorte: { tipo: "bairros", bairros: ["b-coco", "b-meireles"] },
      contagem: "todas",
      camadas: ["arvores", "bairros", "areas_verdes"],
    });
  });

  it("sem área na URL, não oferece a área do mapa; com ela, usa a área desenhada", async () => {
    const semArea = await abrir();
    expect(within(semArea).queryByRole("radio", { name: /área selecionada no mapa/ })).toBeNull();
  });

  it("com a área do mapa na URL, ela vem escolhida e vai como geometria", async () => {
    const secao = await abrir(`/analises?area=${codificarArea(POLIGONO)}`);
    const opcao = within(secao).getByRole("radio", { name: "Usar a área selecionada no mapa" });
    expect(opcao).toBeChecked();
    await within(secao).findByRole("checkbox", { name: /Árvores/ });
    expect(estimativas[0]).toMatchObject({ recorte: { tipo: "area" }, contagem: "todas" });
    const geometria = (estimativas[0]!.recorte as { geometria: PoligonoGeoJson }).geometria;
    expect(geometria.type).toBe("Polygon");
    expect(geometria.coordinates[0]).toEqual(POLIGONO.coordinates[0]);
  });

  it("a contagem escolhida vai na estimativa e no pedido", async () => {
    const usuario = userEvent.setup();
    const secao = await abrir();
    await within(secao).findByRole("checkbox", { name: /Árvores/ });
    await usuario.click(within(secao).getByRole("button", { name: "Só confirmadas" }));
    await waitFor(() => expect(estimativas.at(-1)).toMatchObject({ contagem: "confirmadas" }));
    await usuario.click(await within(secao).findByRole("button", { name: "Gerar pacote" }));
    await waitFor(() => expect(pedidos).toHaveLength(1));
    expect(pedidos[0]).toMatchObject({ recorte: { tipo: "cidade" }, contagem: "confirmadas" });
  });

  it("começa com a contagem da URL", async () => {
    const secao = await abrir("/analises?contagem=confirmadas");
    await within(secao).findByRole("checkbox", { name: /Árvores/ });
    expect(estimativas[0]).toMatchObject({ contagem: "confirmadas" });
  });

  it("mostra o erro da estimativa", async () => {
    falhaEstimativa = {
      status: 400,
      corpo: { recorte: ["A área desenhada não alcança o seu escopo."] },
    };
    const secao = await abrir();
    expect(await within(secao).findByRole("alert")).toBeVisible();
    expect(within(secao).getByRole("button", { name: "Gerar pacote" })).toBeDisabled();
  });

  it("avisa que o ambiente de demonstração tem dados sintéticos", async () => {
    eu = { ...ANALISTA, ambiente: "demonstracao" };
    const secao = await abrir();
    expect(
      within(secao).getByText(/árvores, ocorrências e detecções são sintéticas/),
    ).toBeVisible();
  });
});

describe("andamento e download", () => {
  it("pacote pequeno sai pronto e o histórico traz o download", async () => {
    const usuario = userEvent.setup();
    const pronto = pacote();
    respostaCriar = { status: 201, corpo: pronto };
    const secao = await abrir();
    historico = [];
    historico = [pronto];
    await usuario.click(await within(secao).findByRole("button", { name: "Gerar pacote" }));
    expect(await within(secao).findByText("Pacote pronto: baixe abaixo.")).toBeVisible();
    const link = await within(secao).findByRole("link", { name: /Baixar itree-pesquisa/ });
    expect(link).toHaveAttribute("href", pronto.url_download);
    expect(link).toHaveTextContent("1,5 MB");
    expect(within(secao).getByText(/Disponível até/)).toBeVisible();
    expect(within(secao).getByText("Pronto")).toBeVisible();
  });

  it("pacote grande vai para a fila e o andamento aparece até o download", async () => {
    const usuario = userEvent.setup();
    const secao = await abrir();
    const fila = pacote({
      estado: "pendente",
      etapa: "",
      camadas_prontas: 0,
      url_download: null,
      tamanho_bytes: null,
    });
    respostaCriar = { status: 202, corpo: fila };
    historico = [fila];
    await usuario.click(await within(secao).findByRole("button", { name: "Gerar pacote" }));
    expect(await within(secao).findByText(/Pacote grande: está sendo gerado/)).toBeVisible();
    expect(await within(secao).findByText(/Na fila: começa/)).toBeVisible();
    expect(within(secao).queryByRole("link", { name: /Baixar/ })).toBeNull();

    historico = [{ ...fila, estado: "em_andamento", etapa: "Árvores", camadas_prontas: 1 }];
    const andamento = await within(secao).findByText("Árvores: 1 de 3 camadas prontas.");
    expect(andamento).toBeVisible();
    const barra = within(secao).getByRole("progressbar", { name: "Andamento do pacote" });
    expect(barra).toHaveAttribute("value", "1");
    expect(barra).toHaveAttribute("max", "3");

    historico = [pacote()];
    const link = await within(secao).findByRole("link", { name: /Baixar itree-pesquisa/ });
    expect(link).toHaveAttribute("href", pacote().url_download!);
    expect(within(secao).queryByRole("progressbar")).toBeNull();
  });

  it("para de consultar quando nenhum pacote está em andamento", async () => {
    let consultas = 0;
    servidor.use(
      http.get(`${API}/api/v1/exportacoes/pacotes`, () => {
        consultas++;
        return HttpResponse.json([pacote()]);
      }),
    );
    const secao = await abrir();
    await within(secao).findByRole("link", { name: /Baixar itree-pesquisa/ });
    const antes = consultas;
    await new Promise((r) => setTimeout(r, 200));
    expect(consultas).toBe(antes);
  });

  it("histórico: pacote expirado não tem download e pacote que falhou mostra o motivo", async () => {
    historico = [
      pacote({ id: "p-exp", estado: "expirado", url_download: null }),
      pacote({
        id: "p-erro",
        estado: "falhou",
        erro: "Não foi possível gerar o pacote. Tente de novo.",
        url_download: null,
        recorte_descricao: "Bairros: Aldeota",
      }),
    ];
    const secao = await abrir();
    const lista = await within(secao).findByRole("list", { name: "Seus pacotes" });
    expect(within(lista).getAllByRole("listitem")).toHaveLength(2);
    expect(within(lista).queryByRole("link")).toBeNull();
    expect(within(lista).getByText("Expirado")).toBeVisible();
    expect(within(lista).getByText(/O arquivo expirou e foi apagado/)).toBeVisible();
    expect(within(lista).getByRole("alert")).toHaveTextContent(/Não foi possível gerar o pacote/);
    expect(within(lista).getByText("Falhou")).toBeVisible();
  });

  it("histórico vazio diz que ainda não há pacotes", async () => {
    const secao = await abrir();
    expect(await within(secao).findByText("Você ainda não gerou nenhum pacote.")).toBeVisible();
  });

  it("pacote de demonstração é marcado como sintético no histórico", async () => {
    historico = [pacote({ sintetico: true })];
    const secao = await abrir();
    expect(await within(secao).findByText("Dados sintéticos")).toBeVisible();
  });

  it("mostra o erro do pedido (por exemplo, pacotes demais em geração)", async () => {
    const usuario = userEvent.setup();
    respostaCriar = {
      status: 429,
      corpo: { detail: "Você já tem pacotes demais em geração." },
    };
    const secao = await abrir();
    await usuario.click(await within(secao).findByRole("button", { name: "Gerar pacote" }));
    expect(await within(secao).findByText("Você já tem pacotes demais em geração.")).toBeVisible();
  });
});
