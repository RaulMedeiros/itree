import type { PermissaoEnum } from "@itree/api-client";
import { PapelEnum, TipoNotificacaoEnum } from "@itree/api-client";
import {
  Link,
  Navigate,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  type RouterHistory,
} from "@tanstack/react-router";
import type { ReactNode } from "react";
import { z } from "zod";

import { ProvedorUsuario, usePermissao, useUsuario } from "./acesso/ContextoUsuario";
import { MODULOS, SECOES_ADMIN, modulosVisiveis, type Modulo } from "./acesso/modulos";
import { ExigirLogin } from "./autenticacao/ExigirLogin";
import { config } from "./config";
import { Shell } from "./layout/Shell";
import { EmConstrucao } from "./paginas/EmConstrucao";
import { AuditoriaPagina } from "./paginas/administracao/AuditoriaPagina";
import { EquipesPagina } from "./paginas/administracao/EquipesPagina";
import { LayoutAdministracao } from "./paginas/administracao/LayoutAdministracao";
import { TerritoriosPagina } from "./paginas/administracao/TerritoriosPagina";
import { UsuarioDetalhePagina } from "./paginas/administracao/UsuarioDetalhePagina";
import { UsuariosPagina } from "./paginas/administracao/UsuariosPagina";
import { EspeciesPagina, TiposOcorrenciaPagina } from "./paginas/administracao/CatalogosPaginas";
import { ArvoreDetalhePagina } from "./paginas/inventario/ArvoreDetalhePagina";
import { ArvoresPagina } from "./paginas/inventario/ArvoresPagina";
import { ORDENACOES_ARVORES } from "./paginas/inventario/ordenacao";
import { ArvoresIluminacaoPagina } from "./paginas/inventario/ArvoresIluminacaoPagina";
import { DeteccoesPagina } from "./paginas/inventario/DeteccoesPagina";
import { DuplicidadesPagina } from "./paginas/inventario/DuplicidadesPagina";
import { LoteDeteccaoPagina } from "./paginas/inventario/LoteDeteccaoPagina";
import {
  EspecieDetalhePagina,
  EspeciesCatalogoPagina,
} from "./paginas/inventario/EspeciesCatalogoPagina";
import { ImportacoesPagina } from "./paginas/inventario/ImportacoesPagina";
import { LayoutInventario } from "./paginas/inventario/LayoutInventario";
import { MapaPagina } from "./paginas/mapa/MapaPagina";
import { OcorrenciaDetalhePagina } from "./paginas/ocorrencias/OcorrenciaDetalhePagina";
import { OcorrenciasPagina } from "./paginas/ocorrencias/OcorrenciasPagina";
import { InspecaoDetalhePagina } from "./paginas/inspecoes/InspecaoDetalhePagina";
import { InspecoesPagina } from "./paginas/inspecoes/InspecoesPagina";
import { TarefaDetalhePagina } from "./paginas/tarefas/TarefaDetalhePagina";
import { TarefasPagina } from "./paginas/tarefas/TarefasPagina";
import { VisaoGeralPagina } from "./paginas/visao-geral/VisaoGeralPagina";
import { AlertaDetalhePagina } from "./paginas/alertas/AlertaDetalhePagina";
import { AlertasPagina } from "./paginas/alertas/AlertasPagina";
import { AnalisesPagina } from "./paginas/analises/AnalisesPagina";
import { MudancasPagina } from "./paginas/mudancas/MudancasPagina";
import { AjudaPagina } from "./paginas/ajuda/AjudaPagina";
import { BairroFichaPagina } from "./paginas/bairros/BairroFichaPagina";
import { BairrosPagina } from "./paginas/bairros/BairrosPagina";
import { PlanejamentoPagina } from "./paginas/planejamento/PlanejamentoPagina";
import { MinhaContaPagina } from "./paginas/conta/MinhaContaPagina";
import { NotificacoesPagina } from "./paginas/notificacoes/NotificacoesPagina";
import { IntegracoesPagina } from "./paginas/administracao/IntegracoesPagina";
import { QualidadePagina } from "./paginas/inventario/QualidadePagina";
import { SemPermissao } from "./ui/estados";

/** Basta uma das permissões (a mesma regra do painel da visão geral). */
function ExigeUma({ permissoes, children }: { permissoes: PermissaoEnum[]; children: ReactNode }) {
  const eu = useUsuario();
  return permissoes.some((p) => eu.permissoes.includes(p)) ? children : <SemPermissao />;
}

function Exige({ permissao, children }: { permissao: PermissaoEnum; children: ReactNode }) {
  return usePermissao(permissao) ? children : <SemPermissao />;
}

function NaoEncontrada() {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-lg font-semibold">Página não encontrada</h1>
      <p className="mt-1 text-sm text-texto-suave">O endereço pode ter mudado ou não existe.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-marca-escura hover:underline">
        Ir para o início
      </Link>
    </div>
  );
}

/** "/" leva ao primeiro módulo entregue que o usuário pode ver. */
function Inicio() {
  const eu = useUsuario();
  const destino =
    modulosVisiveis(eu.permissoes, false)[0] ?? modulosVisiveis(eu.permissoes, true)[0];
  if (!destino) return <SemPermissao />;
  return <Navigate to={destino.caminho} replace />;
}

function InicioAdministracao() {
  const eu = useUsuario();
  const secao = SECOES_ADMIN.find((s) => eu.permissoes.includes(s.permissao));
  return secao ? <Navigate to={secao.caminho} replace /> : <SemPermissao />;
}

function ModuloFuturo({ modulo }: { modulo: Modulo }) {
  const eu = useUsuario();
  const visivel = modulosVisiveis(eu.permissoes, config.mostrarModulosFuturos).some(
    (m) => m.id === modulo.id,
  );
  if (!config.mostrarModulosFuturos) return <NaoEncontrada />;
  return visivel ? <EmConstrucao modulo={modulo} /> : <SemPermissao />;
}

const raiz = createRootRoute({ component: Outlet, notFoundComponent: NaoEncontrada });

const autenticado = createRoute({
  getParentRoute: () => raiz,
  id: "autenticado",
  component: () => (
    <ExigirLogin>
      <ProvedorUsuario>
        <Shell />
      </ProvedorUsuario>
    </ExigirLogin>
  ),
});

const inicio = createRoute({ getParentRoute: () => autenticado, path: "/", component: Inicio });

const administracao = createRoute({
  getParentRoute: () => autenticado,
  path: "administracao",
  component: LayoutAdministracao,
});

const administracaoInicio = createRoute({
  getParentRoute: () => administracao,
  path: "/",
  component: InicioAdministracao,
});

/**
 * Valor fixo vindo da URL. O roteador converte "1" em número e "true" em
 * booleano ao ler a URL, então o valor é normalizado para texto antes.
 */
const bandeira = <T extends string>(valor: T) =>
  z
    .preprocess((v) => (v === undefined ? v : String(v)), z.literal(valor))
    .optional()
    .catch(undefined);

const paginaOpcional = z.coerce.number().int().positive().optional().catch(undefined);
const textoOpcional = z.string().optional().catch(undefined);
/** Quais árvores entram nas contagens dos indicadores; ausente = todas. */
const contagemOpcional = z.enum(["confirmadas"]).optional().catch(undefined);
/** Raio das árvores próximas de um alerta: só os valores oferecidos na tela. */
const raioOpcional = z.coerce
  .number()
  .refine((v) => [50, 100, 250, 500].includes(v))
  .optional()
  .catch(undefined);

const usuarios = createRoute({
  getParentRoute: () => administracao,
  path: "usuarios",
  validateSearch: z.object({
    busca: textoOpcional,
    papel: z
      .enum(Object.values(PapelEnum) as [PapelEnum, ...PapelEnum[]])
      .optional()
      .catch(undefined),
    situacao: z.enum(["ativos", "desativados"]).optional().catch(undefined),
    pagina: paginaOpcional,
  }),
  component: () => (
    <Exige permissao="admin.usuarios">
      <UsuariosPagina />
    </Exige>
  ),
});

const usuarioDetalhe = createRoute({
  getParentRoute: () => administracao,
  path: "usuarios/$id",
  component: () => (
    <Exige permissao="admin.usuarios">
      <UsuarioDetalhePagina />
    </Exige>
  ),
});

const equipes = createRoute({
  getParentRoute: () => administracao,
  path: "equipes",
  component: () => (
    <Exige permissao="admin.equipes">
      <EquipesPagina />
    </Exige>
  ),
});

const territorios = createRoute({
  getParentRoute: () => administracao,
  path: "territorios",
  component: () => (
    <Exige permissao="admin.territorios">
      <TerritoriosPagina />
    </Exige>
  ),
});

const dataOpcional = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .optional()
  .catch(undefined);

const auditoria = createRoute({
  getParentRoute: () => administracao,
  path: "auditoria",
  validateSearch: z.object({
    entidade: textoOpcional,
    origem: textoOpcional,
    objeto: textoOpcional,
    codigo: textoOpcional,
    desde: dataOpcional,
    ate: dataOpcional,
    pagina: paginaOpcional,
  }),
  component: () => (
    <Exige permissao="admin.auditoria">
      <AuditoriaPagina />
    </Exige>
  ),
});

const especies = createRoute({
  getParentRoute: () => administracao,
  path: "especies",
  component: () => (
    <Exige permissao="admin.configuracao">
      <EspeciesPagina />
    </Exige>
  ),
});

const tiposOcorrencia = createRoute({
  getParentRoute: () => administracao,
  path: "tipos-ocorrencia",
  component: () => (
    <Exige permissao="admin.configuracao">
      <TiposOcorrenciaPagina />
    </Exige>
  ),
});

// --- F1: mapa, inventário e ocorrências ---------------------------------------

const numeroOpcional = z.coerce.number().optional().catch(undefined);
const mesOpcional = z
  .string()
  .regex(/^\d{4}-(0[1-9]|1[0-2])$/)
  .optional()
  .catch(undefined);

const mapa = createRoute({
  getParentRoute: () => autenticado,
  path: "mapa",
  validateSearch: z.object({
    lon: numeroOpcional,
    lat: numeroOpcional,
    zoom: numeroOpcional,
    base: z.enum(["ruas", "satelite"]).optional().catch(undefined),
    camada: z.enum(["arvores", "ocorrencias"]).optional().catch(undefined),
    arvores: bandeira("0"),
    ocorrencias: bandeira("0"),
    bairros: bandeira("0"),
    areas_verdes: bandeira("1"),
    supressao_anual: bandeira("1"),
    iluminacao: bandeira("1"),
    /** Árvores mapeadas pela SEFIN (pontos, a partir do zoom 15); desligadas por padrão. */
    levantamento_2016: bandeira("1"),
    levantamento_2023: bandeira("1"),
    /** Edição do mapa de calor; ausente = 2023. */
    calor_edicao: bandeira("2016"),
    ilha_calor: bandeira("1"),
    /** Camadas de contexto de imóveis: edificações (zoom 15), uso por lote (SEFIN) e macrozoneamento. */
    edificacoes: bandeira("1"),
    uso_lote: bandeira("1"),
    macrozona: bandeira("1"),
    /** Subtipo das praças mostrado na camada de áreas verdes; vazio mostra todos. */
    subtipo_praca: z
      .enum(["praca", "areninha", "calcadao", "rotatoria", "sem_denominacao"])
      .optional()
      .catch(undefined),
    /** Na camada de áreas verdes, só as praças com termo de adoção. */
    adotadas: bandeira("1"),
    arborizacao_entorno: bandeira("1"),
    /** Camada "População e renda por bairro" e o indicador escolhido; ausente = desligada. */
    populacao: z
      .enum([
        "densidade",
        "arvores_por_mil",
        "renda",
        "idh",
        "iptu_medio",
        "iptu_inscricoes",
        "area_residencial",
        "area_comercial",
        "regra_3",
        "regra_30",
        "regra_300",
      ])
      .optional()
      .catch(undefined),
    tarefas: bandeira("1"),
    alertas: bandeira("1"),
    /** Pontos de plantio possível (berços vazios e tocos vistos por detecção automática). */
    plantio: bandeira("1"),
    /** Linha do tempo (AAAA-MM): situação ao fim do mês; ausente = o mapa mostra o presente. */
    ate: mesOpcional,
    /** Linha do tempo no modo intervalo: do começo deste mês ao fim de `ate`. */
    desde: mesOpcional,
    /** Cortina "antes e depois": a data escolhida de um lado e hoje do outro. */
    comparar: bandeira("1"),
    sem_inspecao_dias: z.coerce.number().int().positive().optional().catch(undefined),
    especie_estado: z
      .enum(["confirmada", "sugerida_ia", "informada", "nao_identificada"])
      .optional()
      .catch(undefined),
    localizacao_origem: z
      .enum(["gps_campo", "importada", "estimada_web", "geocodificada", "detectada"])
      .optional()
      .catch(undefined),
    estado: z.enum(["abertas", "todas"]).optional().catch(undefined),
    condicao_aparente: z
      .enum(["boa", "regular", "ruim", "morta", "sem"])
      .optional()
      .catch(undefined),
    cor: z.enum(["origem"]).optional().catch(undefined),
    selecao: textoOpcional,
    destaque: textoOpcional,
    /** Área da seleção por área, em microgrados (ver `mapa/areaUrl.ts`). */
    area: textoOpcional,
  }),
  component: () => (
    <Exige permissao="mapa.ler">
      <MapaPagina />
    </Exige>
  ),
});

const inventario = createRoute({
  getParentRoute: () => autenticado,
  path: "inventario",
  component: () => (
    <Exige permissao="inventario.ler">
      <LayoutInventario />
    </Exige>
  ),
});

const inventarioInicio = createRoute({
  getParentRoute: () => inventario,
  path: "/",
  component: () => <Navigate to="/inventario/arvores" replace />,
});

const arvores = createRoute({
  getParentRoute: () => inventario,
  path: "arvores",
  validateSearch: z.object({
    busca: textoOpcional,
    especie: textoOpcional,
    especie_estado: z
      .enum(["confirmada", "sugerida_ia", "informada", "nao_identificada", "nao_confirmada"])
      .optional()
      .catch(undefined),
    // Só registros válidos (RN-INV-001, provisório): vem da Visão geral, onde as
    // contagens de espécie são sobre as árvores válidas.
    valida: z
      .union([z.literal("true"), z.literal(true)])
      .transform(() => true as const)
      .optional()
      .catch(undefined),
    bairro: textoOpcional,
    localizacao_origem: z
      .enum(["gps_campo", "importada", "estimada_web", "geocodificada", "detectada"])
      .optional()
      .catch(undefined),
    situacao: z.enum(["ativa", "excluida", "fundida", "todas"]).optional().catch(undefined),
    /** "false" = só as detectadas e ainda sem revisão humana. */
    confirmada: z
      .union([z.literal("false"), z.literal(false)])
      .transform(() => false as const)
      .optional()
      .catch(undefined),
    /** Origem da detecção automática; "qualquer" = de qualquer detecção. */
    deteccao: z.enum(["satelite", "video_rua", "qualquer"]).optional().catch(undefined),
    sem_inspecao_dias: z.coerce.number().int().positive().optional().catch(undefined),
    condicao_aparente: textoOpcional,
    // Área do mapa (M-24): mesmo formato compacto do parâmetro `area` da URL do mapa.
    area: textoOpcional,
    ordenar: z.enum(ORDENACOES_ARVORES).optional().catch(undefined),
    pagina: paginaOpcional,
  }),
  component: ArvoresPagina,
});

const arvoreDetalhe = createRoute({
  getParentRoute: () => inventario,
  path: "arvores/$id",
  component: ArvoreDetalhePagina,
});

const importacoes = createRoute({
  getParentRoute: () => inventario,
  path: "importacoes",
  component: () => (
    <Exige permissao="inventario.importar">
      <ImportacoesPagina />
    </Exige>
  ),
});

const especiesCatalogo = createRoute({
  getParentRoute: () => inventario,
  path: "especies",
  validateSearch: z.object({ busca: textoOpcional, todas: bandeira("1") }),
  component: EspeciesCatalogoPagina,
});

const especieDetalhe = createRoute({
  getParentRoute: () => inventario,
  path: "especies/$id",
  component: EspecieDetalhePagina,
});

const arvoresIluminacao = createRoute({
  getParentRoute: () => inventario,
  path: "iluminacao",
  validateSearch: z.object({
    busca: textoOpcional,
    bairro: textoOpcional,
    altura_poste_max_m: z.coerce.number().positive().optional().catch(undefined),
    pagina: paginaOpcional,
  }),
  component: ArvoresIluminacaoPagina,
});

const deteccoes = createRoute({
  getParentRoute: () => inventario,
  path: "deteccoes",
  validateSearch: z.object({ aba: z.enum(["remocoes"]).optional().catch(undefined) }),
  component: () => (
    <Exige permissao="deteccao.ler">
      <DeteccoesPagina />
    </Exige>
  ),
});

const loteDeteccao = createRoute({
  getParentRoute: () => inventario,
  path: "deteccoes/$id",
  component: () => (
    <Exige permissao="deteccao.ler">
      <LoteDeteccaoPagina />
    </Exige>
  ),
});

const duplicidades = createRoute({
  getParentRoute: () => inventario,
  path: "duplicidades",
  component: DuplicidadesPagina,
});

const ocorrencias = createRoute({
  getParentRoute: () => autenticado,
  path: "ocorrencias",
  component: () => (
    <Exige permissao="ocorrencias.ler">
      <Outlet />
    </Exige>
  ),
});

const ocorrenciasLista = createRoute({
  getParentRoute: () => ocorrencias,
  path: "/",
  validateSearch: z.object({
    busca: textoOpcional,
    estado: textoOpcional,
    tipo: textoOpcional,
    prioridade: z.enum(["baixa", "media", "alta", "urgente", "sem"]).optional().catch(undefined),
    bairro: textoOpcional,
    equipe: textoOpcional,
    atrasadas: bandeira("true"),
    pagina: paginaOpcional,
  }),
  component: OcorrenciasPagina,
});

const ocorrenciaDetalhe = createRoute({
  getParentRoute: () => ocorrencias,
  path: "$id",
  component: OcorrenciaDetalhePagina,
});

// --- F2: inspeções, tarefas e visão geral -------------------------------------

const dataOpcionalF2 = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .optional()
  .catch(undefined);

const visaoGeral = createRoute({
  getParentRoute: () => autenticado,
  path: "visao-geral",
  validateSearch: z.object({
    inicio: dataOpcionalF2,
    fim: dataOpcionalF2,
    bairro: textoOpcional,
    equipe: textoOpcional,
    contagem: contagemOpcional,
  }),
  component: VisaoGeralPagina,
});

const PERMISSOES_BAIRROS: PermissaoEnum[] = ["relatorios.ler", "inventario.ler"];

const bairros = createRoute({
  getParentRoute: () => autenticado,
  path: "bairros",
  component: () => (
    <ExigeUma permissoes={PERMISSOES_BAIRROS}>
      <Outlet />
    </ExigeUma>
  ),
});

const bairrosLista = createRoute({
  getParentRoute: () => bairros,
  path: "/",
  validateSearch: z.object({ busca: textoOpcional }),
  component: BairrosPagina,
});

const bairroFicha = createRoute({
  getParentRoute: () => bairros,
  path: "$id",
  validateSearch: z.object({ contagem: contagemOpcional }),
  component: BairroFichaPagina,
});

const inspecoes = createRoute({
  getParentRoute: () => autenticado,
  path: "inspecoes",
  component: () => (
    <Exige permissao="inspecoes.ler">
      <Outlet />
    </Exige>
  ),
});

const inspecoesLista = createRoute({
  getParentRoute: () => inspecoes,
  path: "/",
  validateSearch: z.object({
    estado: textoOpcional,
    bairro: textoOpcional,
    desde: dataOpcionalF2,
    ate: dataOpcionalF2,
    condicao: textoOpcional,
    requer_encaminhamento: bandeira("true"),
    ordenar: textoOpcional,
    pagina: paginaOpcional,
  }),
  component: InspecoesPagina,
});

const inspecaoDetalhe = createRoute({
  getParentRoute: () => inspecoes,
  path: "$id",
  component: InspecaoDetalhePagina,
});

const tarefas = createRoute({
  getParentRoute: () => autenticado,
  path: "equipes-tarefas",
  component: () => (
    <Exige permissao="tarefas.ler">
      <Outlet />
    </Exige>
  ),
});

const tarefasLista = createRoute({
  getParentRoute: () => tarefas,
  path: "/",
  validateSearch: z.object({
    responsavel: bandeira("eu"),
    estado: textoOpcional,
    tipo: z.enum(["inspecao_arvore", "atendimento_ocorrencia"]).optional().catch(undefined),
    equipe: textoOpcional,
    atrasadas: bandeira("true"),
    pagina: paginaOpcional,
  }),
  component: TarefasPagina,
});

const tarefaDetalhe = createRoute({
  getParentRoute: () => tarefas,
  path: "$id",
  component: TarefaDetalhePagina,
});

// --- F3: alertas, análises, qualidade e integrações ----------------------------

const alertas = createRoute({
  getParentRoute: () => autenticado,
  path: "alertas",
  component: () => (
    <Exige permissao="alertas.ler">
      <Outlet />
    </Exige>
  ),
});

const alertasLista = createRoute({
  getParentRoute: () => alertas,
  path: "/",
  validateSearch: z.object({
    status: textoOpcional,
    fonte: z.enum(["inpe_focos", "inpe_deter", "mapbiomas"]).optional().catch(undefined),
    bairro: textoOpcional,
    raio: raioOpcional,
    junto_area_verde: z.enum(["1"]).optional().catch(undefined),
    deteccao_desde: dataOpcionalF2,
    deteccao_ate: dataOpcionalF2,
    ordem: z
      .enum([
        "data_deteccao",
        "arvores_proximas",
        "-arvores_proximas",
        "ocorrencias_proximas",
        "-ocorrencias_proximas",
      ])
      .optional()
      .catch(undefined),
    pagina: paginaOpcional,
  }),
  component: AlertasPagina,
});

const alertaDetalhe = createRoute({
  getParentRoute: () => alertas,
  path: "$id",
  validateSearch: z.object({ raio: raioOpcional }),
  component: AlertaDetalhePagina,
});

const analises = createRoute({
  getParentRoute: () => autenticado,
  path: "analises",
  validateSearch: z.object({
    analise: textoOpcional,
    inicio: dataOpcionalF2,
    fim: dataOpcionalF2,
    contagem: contagemOpcional,
    area: textoOpcional,
  }),
  component: () => (
    <Exige permissao="relatorios.ler">
      <AnalisesPagina />
    </Exige>
  ),
});

const mudancas = createRoute({
  getParentRoute: () => autenticado,
  path: "mudancas",
  validateSearch: z.object({
    inicio: dataOpcionalF2,
    fim: dataOpcionalF2,
    contagem: contagemOpcional,
  }),
  component: () => (
    <Exige permissao="relatorios.ler">
      <MudancasPagina />
    </Exige>
  ),
});

const pesoOpcional = z.coerce.number().int().min(0).max(5).optional().catch(undefined);

const planejamento = createRoute({
  getParentRoute: () => autenticado,
  path: "planejamento",
  validateSearch: z.object({
    arborizacao: pesoOpcional,
    densidade: pesoOpcional,
    renda: pesoOpcional,
    arvores: pesoOpcional,
    verde: pesoOpcional,
    calor: pesoOpcional,
    vegetacao: pesoOpcional,
    tres: pesoOpcional,
    verde300: pesoOpcional,
    bairro: textoOpcional,
    contagem: contagemOpcional,
  }),
  component: () => (
    <Exige permissao="relatorios.ler">
      <PlanejamentoPagina />
    </Exige>
  ),
});

const qualidade = createRoute({
  getParentRoute: () => inventario,
  path: "qualidade",
  component: QualidadePagina,
});

const integracoes = createRoute({
  getParentRoute: () => administracao,
  path: "integracoes",
  component: () => (
    <Exige permissao="admin.configuracao">
      <IntegracoesPagina />
    </Exige>
  ),
});

const ENTREGUES = new Set([
  "analises",
  "mudancas",
  "planejamento",
  "administracao",
  "mapa",
  "inventario",
  "ocorrencias",
  "visao-geral",
  "inspecoes",
  "equipes-tarefas",
]);

const modulosFuturos = MODULOS.filter((m) => !ENTREGUES.has(m.id)).map((m) =>
  createRoute({
    getParentRoute: () => autenticado,
    path: m.caminho.slice(1),
    component: () => <ModuloFuturo modulo={m} />,
  }),
);

const notificacoes = createRoute({
  getParentRoute: () => autenticado,
  path: "notificacoes",
  validateSearch: z.object({
    tipo: z
      .enum(Object.values(TipoNotificacaoEnum) as [TipoNotificacaoEnum, ...TipoNotificacaoEnum[]])
      .optional()
      .catch(undefined),
    lida: z
      .preprocess((v) => (v === undefined ? v : String(v)), z.enum(["true", "false"]))
      .optional()
      .catch(undefined),
    pagina: paginaOpcional,
  }),
  component: NotificacoesPagina,
});

const minhaConta = createRoute({
  getParentRoute: () => autenticado,
  path: "minha-conta",
  component: MinhaContaPagina,
});

const ajuda = createRoute({
  getParentRoute: () => autenticado,
  path: "ajuda",
  component: AjudaPagina,
});

const arvore = raiz.addChildren([
  autenticado.addChildren([
    inicio,
    administracao.addChildren([
      administracaoInicio,
      usuarios,
      usuarioDetalhe,
      equipes,
      territorios,
      especies,
      tiposOcorrencia,
      integracoes,
      auditoria,
    ]),
    mapa,
    inventario.addChildren([
      inventarioInicio,
      arvores,
      arvoreDetalhe,
      especiesCatalogo,
      especieDetalhe,
      importacoes,
      deteccoes,
      loteDeteccao,
      duplicidades,
      arvoresIluminacao,
      qualidade,
    ]),
    ocorrencias.addChildren([ocorrenciasLista, ocorrenciaDetalhe]),
    visaoGeral,
    bairros.addChildren([bairrosLista, bairroFicha]),
    inspecoes.addChildren([inspecoesLista, inspecaoDetalhe]),
    tarefas.addChildren([tarefasLista, tarefaDetalhe]),
    alertas.addChildren([alertasLista, alertaDetalhe]),
    analises,
    mudancas,
    planejamento,
    notificacoes,
    ajuda,
    minhaConta,
    ...modulosFuturos,
  ]),
]);

export function criarRoteador(history?: RouterHistory) {
  return createRouter({ routeTree: arvore, defaultPreload: "intent", history });
}

export const roteador = criarRoteador();

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof roteador;
  }
}
