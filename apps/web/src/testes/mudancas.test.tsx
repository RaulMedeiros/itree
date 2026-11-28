import { configurarCliente, type Eu, type LinhaMudanca, type Mudancas } from "@itree/api-client";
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
vi.mock("../mapa/Mapa", () => ({ Mapa: () => null }));

const API = "http://api.teste";

const GESTOR: Eu = {
  id: "u-g",
  nome: "Gil Gestor",
  email: "gil@itree.teste",
  papeis: ["gestor"],
  permissoes: ["relatorios.ler", "inventario.ler"],
  territorios: [{ id: "t", nome: "Fortaleza", tipo: "municipio" }],
  ambiente: "desenvolvimento",
};

const ZERO = {
  plantadas: 0,
  novas_deteccao: 0,
  novas_cadastro: 0,
  removidas: 0,
  mortas: 0,
  possiveis_remocoes: 0,
  pontos_berco_vazio: 0,
  pontos_toco: 0,
  mudas_urbfor: 0,
};

function linha(nome: string, id: string | null, extra: Partial<LinhaMudanca>): LinhaMudanca {
  const l = { ...ZERO, territorio_id: id, nome, ...extra } as LinhaMudanca;
  const ganhos = l.plantadas + l.novas_deteccao + l.novas_cadastro;
  const perdas = l.removidas + l.mortas;
  return { ...l, ganhos, perdas, saldo: ganhos - perdas, movimento: ganhos + perdas };
}

const ALDEOTA = linha("Aldeota", "b-1", { plantadas: 30, removidas: 4, mortas: 1 });
const CENTRO = linha("Centro", "b-2", { novas_cadastro: 10, novas_deteccao: 5, removidas: 12 });
const SEM_BAIRRO = linha("Sem bairro identificado", null, { novas_cadastro: 2 });
const MUITOS = Array.from({ length: 25 }, (_, i) =>
  linha(`Bairro ${String(i + 1).padStart(2, "0")}`, `m-${i}`, { plantadas: 100 - i }),
);

function corpo(bairros: LinhaMudanca[], extra: Partial<Mudancas> = {}): Mudancas {
  const soma = (campo: keyof typeof ZERO) => bairros.reduce((t, b) => t + b[campo], 0);
  const total = linha(
    "Total",
    null,
    Object.fromEntries(Object.keys(ZERO).map((c) => [c, soma(c as keyof typeof ZERO)])),
  );
  return {
    periodo: { inicio: "2025-11-20", fim: "2026-11-20" },
    contagem: "todas",
    calculado_em: "2026-11-20T15:00:00Z",
    cidade: {
      ...total,
      possiveis_remocoes: 3,
      pontos_berco_vazio: 7,
      pontos_toco: 2,
      mudas_urbfor: 120,
    },
    bairros,
    serie_mensal: {
      meses: ["2026-09", "2026-10", "2026-11"],
      series: [
        { id: "ganhos", rotulo: "Ganhos", valores: [5, 10, 20] },
        { id: "perdas", rotulo: "Perdas", valores: [1, 4, 12] },
      ],
    },
    definicao: "Ganhos: plantadas e novas. Perdas: removidas ou mortas.",
    ressalvas: [
      "O saldo depende da cobertura do inventário e das passagens da detecção.",
      "Possíveis remoções da detecção ficam pendentes de revisão.",
    ],
    fonte: "Registros da plataforma",
    ...extra,
  };
}

let eu: Eu = GESTOR;
let resposta: Mudancas = corpo([ALDEOTA, CENTRO, SEM_BAIRRO]);
const consultas: URL[] = [];

const servidor = criarServidor(
  http.get(`${API}/api/v1/eu`, () => HttpResponse.json(eu)),
  http.get(`${API}/api/v1/mudancas`, ({ request }) => {
    consultas.push(new URL(request.url));
    return HttpResponse.json(resposta);
  }),
);

beforeAll(() => {
  servidor.listen({ onUnhandledRequest: "error" });
  configurarCliente({ urlBase: API, origem: "web", obterToken: () => "t" });
});
afterEach(() => {
  servidor.resetHandlers();
  eu = GESTOR;
  resposta = corpo([ALDEOTA, CENTRO, SEM_BAIRRO]);
  consultas.length = 0;
});
afterAll(() => servidor.close());

async function abrir(caminho = "/mudancas") {
  const { criarRoteador } = await import("../rotas");
  let roteador!: ReturnType<typeof criarRoteador>;
  const historia = createMemoryHistory({ initialEntries: [caminho] });
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <RouterProvider router={(roteador = criarRoteador(historia))} />
    </QueryClientProvider>,
  );
  return { busca: () => new URLSearchParams(roteador.state.location.search as string) };
}

describe("tela Mudanças", () => {
  it("mostra ganhos, perdas e saldo da cidade, com a ressalva do saldo", async () => {
    await abrir();
    const ganhos = await screen.findByRole("region", { name: "Ganhos" });
    // 30 plantadas + 15 novas do Centro + 2 sem bairro.
    expect(within(ganhos).getByText("47")).toBeVisible();
    expect(within(ganhos).getByText(/30 plantadas · 12 novas no cadastro/)).toBeVisible();
    expect(within(ganhos).getByText(/5 novas por detecção automática/)).toBeVisible();
    const perdas = screen.getByRole("region", { name: "Perdas" });
    expect(within(perdas).getByText("17")).toBeVisible();
    expect(within(perdas).getByText(/16 removidas · 1 aparentemente mortas/)).toBeVisible();
    expect(screen.getByRole("region", { name: "Saldo" })).toHaveTextContent("+30");
    const ressalvas = screen.getByRole("list", { name: "Ressalvas" });
    expect(within(ressalvas).getByText(/depende da cobertura do inventário/)).toBeVisible();
    // Fora do saldo: possíveis remoções, pontos de plantio e URBFOR.
    expect(screen.getByRole("region", { name: /Possíveis remoções/ })).toHaveTextContent("3");
    expect(screen.getByRole("region", { name: /Pontos de plantio possível/ })).toHaveTextContent(
      "9",
    );
    expect(screen.getByRole("region", { name: /URBFOR/ })).toHaveTextContent("120");
  });

  it("pede à API o período padrão e muda a contagem pela URL", async () => {
    const usuario = userEvent.setup();
    const { busca } = await abrir();
    await screen.findByRole("region", { name: "Ganhos" });
    expect(consultas[0]!.searchParams.get("contagem")).toBeNull();
    await usuario.click(screen.getByRole("button", { name: "Só confirmadas" }));
    await vi.waitFor(() => expect(busca().get("contagem")).toBe("confirmadas"));
    await vi.waitFor(() =>
      expect(consultas.at(-1)!.searchParams.get("contagem")).toBe("confirmadas"),
    );
  });

  it("usa o período da URL", async () => {
    await abrir("/mudancas?inicio=2026-01-01&fim=2026-06-30");
    await screen.findByRole("region", { name: "Ganhos" });
    expect(consultas[0]!.searchParams.get("inicio")).toBe("2026-01-01");
    expect(consultas[0]!.searchParams.get("fim")).toBe("2026-06-30");
  });

  it("barras divergentes: cada bairro é um link para a ficha, com os números em texto", async () => {
    await abrir();
    const grafico = await screen.findByRole("list", { name: "Ganhos e perdas por bairro" });
    const aldeota = within(grafico).getByRole("link", {
      name: "Aldeota: 30 ganhos, 5 perdas, saldo +25",
    });
    expect(aldeota).toHaveAttribute("href", "/bairros/b-1");
    expect(
      within(grafico).getByRole("link", { name: "Centro: 15 ganhos, 12 perdas, saldo +3" }),
    ).toHaveAttribute("href", "/bairros/b-2");
    // A linha sem bairro não leva a lugar nenhum.
    expect(within(grafico).getByRole("group", { name: /Sem bairro identificado/ })).toBeVisible();
    expect(screen.getByText("Perdas (à esquerda)")).toBeVisible();
  });

  it("o gráfico mostra os 20 bairros de maior movimento e a tabela mostra todos", async () => {
    resposta = corpo(MUITOS);
    await abrir();
    const grafico = await screen.findByTestId("grafico-divergente");
    expect(within(grafico).getAllByRole("listitem")).toHaveLength(20);
    expect(within(grafico).getByText("Bairro 01")).toBeVisible();
    expect(within(grafico).queryByText("Bairro 25")).toBeNull();
    const tabela = screen.getByRole("table");
    expect(within(tabela).getByRole("link", { name: "Bairro 25" })).toHaveAttribute(
      "href",
      "/bairros/m-24",
    );
    expect(within(tabela).getAllByRole("row")).toHaveLength(1 + 25 + 1); // cabeçalho, bairros, total
  });

  it("a série mensal da cidade traz ganhos e perdas", async () => {
    await abrir();
    expect(await screen.findByRole("heading", { name: "Mês a mês na cidade" })).toBeVisible();
    const legenda = screen.getAllByRole("list", { name: "Legenda" });
    expect(
      legenda.some((l) => /Ganhos/.test(l.textContent ?? "") && /Perdas/.test(l.textContent ?? "")),
    ).toBe(true);
  });

  it("baixa o CSV com ressalvas, colunas e o total", async () => {
    const blobs: Blob[] = [];
    URL.createObjectURL = vi.fn((b: Blob) => {
      blobs.push(b);
      return "blob:csv";
    });
    URL.revokeObjectURL = vi.fn();
    const usuario = userEvent.setup();
    await abrir();
    await usuario.click(await screen.findByRole("button", { name: /Baixar CSV/ }));
    const texto = await blobs[0]!.text();
    expect(texto).toContain("# ressalva: O saldo depende da cobertura do inventário");
    expect(texto).toContain("Bairro;Plantadas (data de plantio);Novas no cadastro e importação");
    expect(texto).toMatch(/Aldeota;30;0;0;30;4;1;5;25;0;0;0;0/);
    expect(texto).toMatch(/Total;/);
  });

  it("sem movimento, diz isso em vez de mostrar gráficos vazios", async () => {
    resposta = corpo([]);
    await abrir();
    expect(await screen.findByText("Sem mudanças no período")).toBeVisible();
    expect(screen.queryByTestId("grafico-divergente")).toBeNull();
  });

  it("quem não pode ver relatórios não acessa a tela", async () => {
    eu = { ...GESTOR, permissoes: ["inventario.ler"] };
    await abrir();
    expect(await screen.findByText(/Você não tem permissão|Sem permissão/i)).toBeVisible();
    expect(consultas).toHaveLength(0);
  });
});
