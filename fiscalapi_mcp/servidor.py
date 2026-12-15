"""Servidor MCP da FiscalAPI (Streamable HTTP em /mcp, sem estado, um processo).

Ferramentas pagas repassam a chave do cliente MCP à API da FiscalAPI; nada é
guardado. Ferramentas sem chave rodam aqui mesmo, sem chamar a API.
"""

import logging
import math
import os
import re
from collections.abc import Mapping
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from validador_ie import validar_ie

from fiscalapi_mcp import __version__, textos
from fiscalapi_mcp.api import ClienteFiscalAPI, ErroDaAPI
from fiscalapi_mcp.limites import JanelaDeslizante, hash_da_chave

# A chave viaja em header: nenhum logger de HTTP pode registrar requisição em detalhe.
for _nome in ("httpx", "httpcore", "httpx2", "httpcore2"):
    logging.getLogger(_nome).setLevel(logging.WARNING)
# O SDK loga cada ToolError em INFO com a mensagem; as nossas já vêm sem chave e
# com documentos mascarados, mas o log da ferramenta abaixo basta.
logging.getLogger("mcp.server.mcpserver.server").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

URL_PUBLICA = "https://mcp.fiscalapi.com.br/mcp"
URL_DOCUMENTACAO = "https://github.com/fiscalapi-br/fiscalapi-mcp#readme"

TETO_PAGAS_POR_HORA = 30
LIMITE_SEM_CHAVE_POR_MINUTO = 60
# Todas as chamadas com chave somadas: impede usar este servidor como repetidor.
LIMITE_COM_CHAVE_POR_MINUTO = 120

# Módulo-nível de propósito: os testes trocam por versões com transporte falso
# ou janelas novas.
cliente_api = ClienteFiscalAPI()
TETO_PAGO = JanelaDeslizante(TETO_PAGAS_POR_HORA, 3600)
LIMITE_SEM_CHAVE = JanelaDeslizante(LIMITE_SEM_CHAVE_POR_MINUTO, 60)
LIMITE_COM_CHAVE = JanelaDeslizante(LIMITE_COM_CHAVE_POR_MINUTO, 60)

# As chaves da FiscalAPI são `fapi_` + hexadecimal; aqui só se exige texto ASCII
# simples, sem espaço nem nada que possa virar outro header.
_FORMATO_CHAVE = re.compile(r"[A-Za-z0-9_-]{16,128}")
_NAO_ALFANUMERICO = re.compile(r"[^0-9A-Za-z]")

UF = Literal[
    "AC",
    "AL",
    "AM",
    "AP",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MG",
    "MS",
    "MT",
    "PA",
    "PB",
    "PE",
    "PI",
    "PR",
    "RJ",
    "RN",
    "RO",
    "RR",
    "RS",
    "SC",
    "SE",
    "SP",
    "TO",
]

INSTRUCOES = (
    "Servidor MCP da FiscalAPI: Inscrição Estadual (27 UFs), CNPJ, Simples Nacional, NFS-e, CND estadual, CNDT, "
    "CND Federal, CRF/FGTS, XML de NF-e sem certificado (só a chave; mesmos dados da nota autorizada) e "
    "triagem IBS/CBS do produtor rural por CPF. "
    "validar_inscricao_estadual e cobertura não precisam de chave nem cobram. As demais usam a chave da "
    "FiscalAPI do usuário (header X-API-Key ou Authorization: Bearer) e as de consulta cobram do saldo dele: "
    "antes de chamá-las, diga ao usuário o custo que está na descrição da ferramenta e só passe "
    "confirmo_custo=true depois que ele aceitar. O monitor de NF-e (monitorar_chaves_nfe) acompanha notas "
    "na SEFAZ e avisa no webhook da conta; listar, consultar e remover chaves do monitor não cobram. "
    "A emissão de NFS-e da FiscalAPI não existe neste servidor (o certificado A1 não pode passar pelo "
    "modelo): para emitir, indique a API REST ou os SDKs. " + textos.CHAMADA_PARA_CHAVE + "."
)

mcp = MCPServer(
    "fiscalapi",
    title="FiscalAPI",
    description="Inscrição Estadual, CNPJ, certidões e XML de NF-e pela chave, pela API da FiscalAPI.",
    instructions=INSTRUCOES,
    website_url="https://fiscalapi.com.br",
    version=__version__,
)

_SOMENTE_LEITURA = ToolAnnotations(read_only_hint=True, open_world_hint=False)

CampoCPF = Annotated[
    str | None, Field(description="CPF, com ou sem pontuação (informe só um documento).", max_length=20)
]
CampoCNPJ = Annotated[
    str | None, Field(description="CNPJ, com ou sem pontuação (informe só um documento).", max_length=24)
]
CampoIE = Annotated[
    str | None, Field(description="Número da Inscrição Estadual (informe só um documento).", max_length=24)
]
CampoSecundarias = Annotated[
    bool,
    Field(
        description=(
            "Busca também as atividades secundárias de cada inscrição. Pode somar de alguns a dezenas de "
            "segundos, conforme o estado."
        )
    ),
]
CampoConfirmo = Annotated[
    bool,
    Field(
        description=(
            "Obrigatório para executar: true só depois que o usuário aceitou o custo descrito na ferramenta. "
            "Sem isso a ferramenta só explica o custo e não consulta nada."
        )
    ),
]


# --- chave -----------------------------------------------------------------


def _headers_da_requisicao(ctx: Context) -> Mapping[str, str]:
    return ctx.headers or {}


def chave_dos_headers(headers: Mapping[str, str]) -> str | None:
    """A chave da FiscalAPI vinda do cliente MCP: X-API-Key ou Authorization: Bearer.

    Valor fora do formato (espaço, acento, caractere de controle, curto ou comprido
    demais) é descartado: nunca vai para outro header. Nada daqui é logado.
    """
    normalizados = {str(k).lower(): str(v) for k, v in headers.items()}
    valor = normalizados.get("x-api-key", "").strip()
    if not valor:
        esquema, _, token = normalizados.get("authorization", "").strip().partition(" ")
        if esquema.lower() == "bearer":
            valor = token.strip()
    if not _FORMATO_CHAVE.fullmatch(valor):
        return None
    return valor


def _chave_ou_erro(ctx: Context) -> str:
    chave = chave_dos_headers(_headers_da_requisicao(ctx))
    if chave is None:
        raise ToolError(
            "Esta ferramenta precisa da chave da FiscalAPI. "
            + textos.COMO_CONFIGURAR_CHAVE
            + " "
            + textos.CHAMADA_PARA_CHAVE
            + "."
        )
    return chave


# --- parâmetros ------------------------------------------------------------


def _limpo(valor: str | None) -> str | None:
    if valor is None:
        return None
    limpo = _NAO_ALFANUMERICO.sub("", valor).upper()
    return limpo or None


def _um_documento(**documentos: str | None) -> dict[str, str]:
    informados = {nome: _limpo(valor) for nome, valor in documentos.items()}
    informados = {nome: valor for nome, valor in informados.items() if valor}
    if len(informados) != 1:
        nomes = ", ".join(documentos)
        raise ToolError(f"Informe exatamente um documento: {nomes}.")
    return informados


def _sem_pdf(dados: Any) -> Any:
    """Tira o PDF em base64 (centenas de KB) que não serve ao modelo."""
    if isinstance(dados, list):
        return [_sem_pdf(item) for item in dados]
    if not isinstance(dados, dict):
        return dados
    saida: dict[str, Any] = {}
    for campo, valor in dados.items():
        if campo == "pdf_base64" and isinstance(valor, str) and valor:
            saida[campo] = ""
            saida["pdf_omitido"] = (
                "O PDF não vem pelo MCP (grande demais para o modelo). Na API REST ele vem no campo "
                "pdf_base64, mas repetir a consulta lá cobra de novo."
            )
        else:
            saida[campo] = _sem_pdf(valor)
    return saida


# --- execução --------------------------------------------------------------


async def _consulta_paga(
    ctx: Context,
    operacao: str,
    custo: str,
    confirmo_custo: bool,
    params: dict[str, Any] | None = None,
    corpo: dict[str, Any] | None = None,
) -> dict[str, Any]:
    chave = _chave_ou_erro(ctx)
    if not confirmo_custo:
        raise ToolError(
            f"Consulta paga, nada foi consultado. {custo} Mostre o custo ao usuário e, só se ele aceitar, "
            "chame de novo com confirmo_custo=true."
        )
    identificador = hash_da_chave(chave)
    espera = TETO_PAGO.tentar(identificador)
    if espera:
        minutos = max(1, math.ceil(espera / 60))
        raise ToolError(
            f"Este servidor MCP aceita até {TETO_PAGAS_POR_HORA} consultas pagas por hora por chave. "
            f"Tente de novo em {minutos} min. Para volume, use a API REST direto."
        )
    try:
        return _sem_pdf(await _chamar_api(operacao, chave, params=params, corpo=corpo))
    except ToolError as erro:
        # Chave recusada não ocupa o teto de ninguém (e não deixa o hash guardado).
        if getattr(erro.__cause__, "status", None) in (401, 403):
            TETO_PAGO.desfazer(identificador)
        raise


async def _chamar_api(
    operacao: str,
    chave: str,
    params: dict[str, Any] | None = None,
    corpo: dict[str, Any] | None = None,
    chave_nfe: str | None = None,
) -> dict[str, Any]:
    if LIMITE_COM_CHAVE.tentar("global"):
        raise ToolError("Muitas chamadas neste servidor agora. Tente de novo em 1 minuto.")
    logger.info("ferramenta=%s", operacao)
    try:
        if chave_nfe is not None:
            return await cliente_api.chamar(operacao, chave, params=params, corpo=corpo, chave_nfe=chave_nfe)
        return await cliente_api.chamar(operacao, chave, params=params, corpo=corpo)
    except ErroDaAPI as erro:
        raise ToolError(str(erro)) from erro


def _limite_sem_chave() -> None:
    if LIMITE_SEM_CHAVE.tentar("global"):
        raise ToolError("Muitas chamadas neste servidor agora. Tente de novo em 1 minuto.")


# --- ferramentas sem chave -------------------------------------------------


@mcp.tool(
    title="Validar Inscrição Estadual (formato e dígito)",
    description=(
        "Confere o formato e o dígito verificador de uma Inscrição Estadual na UF informada. Não precisa de "
        "chave e não cobra. Não diz se a IE existe, está ativa ou a quem pertence: isso só a consulta real "
        "(consultar_ie) responde. Devolve valida, motivo da recusa, a IE formatada e quantos zeros à "
        "esquerda foram completados."
    ),
    annotations=_SOMENTE_LEITURA,
)
async def validar_inscricao_estadual(
    uf: Annotated[UF, Field(description="Sigla da UF da inscrição, ex.: MT.")],
    ie: Annotated[str, Field(description="Número da IE, com ou sem pontuação.", max_length=30)],
) -> dict[str, Any]:
    _limite_sem_chave()
    resultado = validar_ie(ie, uf)
    return {
        "uf": uf,
        "ie": ie,
        "valida": resultado.valida,
        "motivo": resultado.motivo,
        "formatada": resultado.formatada,
        "zeros_completados": resultado.zeros_completados,
        "aviso": "Confere só o formato e o dígito verificador, não a situação cadastral.",
        "proximo_passo": textos.CHAMADA_PARA_CHAVE,
    }


@mcp.tool(
    title="O que a FiscalAPI consulta",
    description=(
        "Resumo do que a FiscalAPI consulta por produto e UF, o que cada ferramenta devolve, os limites "
        "da API e o que fica só na API REST, como a emissão de NFS-e e as consultas com certificado. "
        "Não precisa de chave e não cobra."
    ),
    annotations=_SOMENTE_LEITURA,
)
async def cobertura() -> dict[str, Any]:
    _limite_sem_chave()
    return {**textos.COBERTURA, "proximo_passo": textos.CHAMADA_PARA_CHAVE}


# --- ferramentas com chave -------------------------------------------------


@mcp.tool(
    title="Consultar Inscrição Estadual numa UF",
    description=(
        "Consulta a Inscrição Estadual na UF informada, por CPF, CNPJ ou IE (um só). Devolve os dados "
        "cadastrais de cada inscrição: número, razão social, situação, tipo, endereço, CNAE, regime e datas. "
        "Por CPF não funciona em SP (lá, use CNPJ ou IE). " + textos.CUSTO_CONSULTA_GRATIS
    ),
)
async def consultar_ie(
    ctx: Context,
    uf: Annotated[UF, Field(description="Sigla da UF, ex.: MT.")],
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    ie: CampoIE = None,
    secundarias: CampoSecundarias = False,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = {"uf": uf, **_um_documento(cpf=cpf, cnpj=cnpj, ie=ie)}
    if secundarias:
        params["secundarias"] = "true"
    return await _consulta_paga(ctx, "consultar_ie", textos.CUSTO_CONSULTA_GRATIS, confirmo_custo, params=params)


@mcp.tool(
    title="Consultar Inscrição Estadual em todos os estados",
    description=(
        "Procura inscrições estaduais nos 27 estados numa chamada, por CPF, CNPJ ou IE (um só), sem informar "
        "a UF. Devolve, por UF, as inscrições encontradas e o campo complete (false = algum estado não "
        "respondeu, então ausência não prova que não existe inscrição). Conta como 1 consulta. " + textos.CUSTO_IE_TODOS
    ),
)
async def consultar_ie_todos_estados(
    ctx: Context,
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    ie: CampoIE = None,
    secundarias: CampoSecundarias = False,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = dict(_um_documento(cpf=cpf, cnpj=cnpj, ie=ie))
    if secundarias:
        params["secundarias"] = "true"
    return await _consulta_paga(ctx, "consultar_ie_todos_estados", textos.CUSTO_IE_TODOS, confirmo_custo, params=params)


@mcp.tool(
    title="Consultar CNPJ",
    description=(
        "Consulta o cadastro público de um CNPJ na Receita Federal: razão social, situação cadastral, abertura, "
        "CNAE, endereço, telefones, e-mail, quadro societário, opção pelo Simples e pelo MEI (base mensal da "
        "Receita Federal) e regime tributário (Simples, MEI, Lucro Presumido, Lucro Real). Com ao_vivo=true "
        "consulta a Receita Federal na hora (mais lento; Simples e MEI "
        "voltam vazios). " + textos.CUSTO_CNPJ
    ),
)
async def consultar_cnpj(
    ctx: Context,
    cnpj: Annotated[str, Field(description="CNPJ, com ou sem pontuação.", max_length=24)],
    ao_vivo: Annotated[
        bool, Field(description="Consulta a Receita Federal na hora, ignorando o cache. Tem preço próprio (ver Custo).")
    ] = False,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = dict(_um_documento(cnpj=cnpj))
    if ao_vivo:
        params["force_fresh"] = "true"
    return await _consulta_paga(ctx, "consultar_cnpj", textos.CUSTO_CNPJ, confirmo_custo, params=params)


@mcp.tool(
    title="Consultar CND estadual",
    description=(
        "Consulta a Certidão Negativa de Débitos estadual (ICMS) de um CPF ou CNPJ (um só) na UF informada. "
        "Devolve o status (negativa, positiva, positiva_com_efeitos_de_negativa, nao_contribuinte, "
        "sem_certidao ou erro), emissão, validade e protocolo. O PDF não vem pelo MCP. " + textos.CUSTO_CONSULTA_GRATIS
    ),
)
async def consultar_cnd_estadual(
    ctx: Context,
    uf: Annotated[UF, Field(description="Sigla da UF, ex.: MT.")],
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = {"uf": uf, **_um_documento(cpf=cpf, cnpj=cnpj)}
    return await _consulta_paga(
        ctx, "consultar_cnd_estadual", textos.CUSTO_CONSULTA_GRATIS, confirmo_custo, params=params
    )


@mcp.tool(
    title="Consultar CNDT (débitos trabalhistas)",
    description=(
        "Consulta a Certidão Negativa de Débitos Trabalhistas (TST) de um CPF ou CNPJ (um só). Devolve status, "
        "emissão, validade e protocolo. O PDF não vem pelo MCP. " + textos.CUSTO_CONSULTA_GRATIS
    ),
)
async def consultar_cndt(
    ctx: Context,
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params = _um_documento(cpf=cpf, cnpj=cnpj)
    return await _consulta_paga(ctx, "consultar_cndt", textos.CUSTO_CONSULTA_GRATIS, confirmo_custo, params=params)


@mcp.tool(
    title="Consultar CND Federal",
    description=(
        "Consulta a certidão de débitos de tributos federais e Dívida Ativa da União (Receita Federal e PGFN) "
        "de um CPF ou CNPJ (um só). Para CPF, a Receita exige a data de nascimento do titular "
        "(data_nascimento). Se já existe certidão que vale por mais de 3 dias, devolve essa "
        "(modo=consulta); senão, emite uma nova (modo=emissao). Com emitir_nova=true, emite sempre. Devolve "
        "status, emissão, validade e protocolo. O PDF não vem pelo MCP. " + textos.CUSTO_CONSULTA_GRATIS
    ),
)
async def consultar_cnd_federal(
    ctx: Context,
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    data_nascimento: Annotated[
        str | None,
        Field(
            description="Data de nascimento do titular, obrigatória para CPF (DD/MM/AAAA ou AAAA-MM-DD).",
            max_length=10,
        ),
    ] = None,
    emitir_nova: Annotated[bool, Field(description="Emite uma certidão nova mesmo que já exista uma válida.")] = False,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = dict(_um_documento(cpf=cpf, cnpj=cnpj))
    if "cpf" in params:
        nascimento = (data_nascimento or "").strip()
        if not nascimento:
            raise ToolError("Informe data_nascimento: a CND Federal de CPF exige a data de nascimento do titular.")
        params["data_nascimento"] = nascimento
    if emitir_nova:
        params["emitir_nova"] = "true"
    return await _consulta_paga(
        ctx, "consultar_cnd_federal", textos.CUSTO_CONSULTA_GRATIS, confirmo_custo, params=params
    )


@mcp.tool(
    title="Consultar CRF/FGTS",
    description=(
        "Consulta o Certificado de Regularidade do FGTS (Caixa) de um CPF ou CNPJ (um só). Devolve status, "
        "emissão, validade e protocolo. O PDF não vem pelo MCP. " + textos.CUSTO_CONSULTA_GRATIS
    ),
)
async def consultar_crf_fgts(
    ctx: Context,
    cpf: CampoCPF = None,
    cnpj: CampoCNPJ = None,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params = _um_documento(cpf=cpf, cnpj=cnpj)
    return await _consulta_paga(ctx, "consultar_crf_fgts", textos.CUSTO_CONSULTA_GRATIS, confirmo_custo, params=params)


@mcp.tool(
    title="Baixar XML de NF-e sem certificado",
    description=(
        "Devolve o XML de UMA NF-e (modelo 55) a partir da chave de acesso de 44 posições, sem certificado "
        "digital. Traz os mesmos dados da nota autorizada (chave, protocolo, emitente, itens e valores). "
        "assinado=false (tipo_xml=leitura): não serve para validar a assinatura; para isso, use a consulta "
        "com certificado, no painel ou na API REST. Status por chave: ok (com o XML), nao_encontrado ou "
        "erro. " + textos.CUSTO_NFE_SEM_CERT
    ),
)
async def baixar_xml_nfe_sem_certificado(
    ctx: Context,
    chave: Annotated[
        str, Field(description="Chave de acesso da NF-e (44 posições); separadores são ignorados.", max_length=60)
    ],
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    chave_nfe = _limpo(chave)
    if not chave_nfe or len(chave_nfe) != 44:
        raise ToolError("A chave de acesso tem 44 posições. Confira e tente de novo.")
    return await _consulta_paga(
        ctx, "baixar_xml_nfe_sem_certificado", textos.CUSTO_NFE_SEM_CERT, confirmo_custo, corpo={"chave": chave_nfe}
    )


@mcp.tool(
    title="Consultar Simples Nacional",
    description=(
        "Consulta a situação de um CNPJ no Simples Nacional (com a data da opção), no SIMEI e nos regimes "
        "regulares de IBS e CBS, com os eventos futuros. Para filiais, a situação é a da matriz. "
        + textos.CUSTO_SIMPLES
    ),
)
async def consultar_simples_nacional(
    ctx: Context,
    cnpj: Annotated[str, Field(description="CNPJ, com ou sem pontuação.", max_length=24)],
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    params: dict[str, Any] = dict(_um_documento(cnpj=cnpj))
    return await _consulta_paga(ctx, "consultar_simples_nacional", textos.CUSTO_SIMPLES, confirmo_custo, params=params)


@mcp.tool(
    title="Consultar NFS-e por chave",
    description=(
        "Consulta UMA NFS-e do padrão nacional pela chave de acesso de 50 dígitos, sem certificado digital: "
        "emitente, tomador, serviço, tributação municipal e federal e situação de geração (situacao não "
        "indica cancelamento). Uma consulta nova leva de 30 a 60 segundos. O PDF do DANFSe não vem por aqui. "
        + textos.CUSTO_NFSE
    ),
)
async def consultar_nfse(
    ctx: Context,
    chave: Annotated[
        str, Field(description="Chave de acesso da NFS-e (50 dígitos); separadores são ignorados.", max_length=70)
    ],
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    chave_nfse = _limpo(chave)
    if not chave_nfse or len(chave_nfse) != 50 or not chave_nfse.isdigit():
        raise ToolError("A chave de acesso da NFS-e tem 50 dígitos. Confira e tente de novo.")
    return await _consulta_paga(ctx, "consultar_nfse", textos.CUSTO_NFSE, confirmo_custo, params={"chave": chave_nfse})


# --- triagem IBS/CBS do produtor --------------------------------------------

Finalidade = Literal["compra_de_produtor", "venda_de_insumo", "cadastro"]
_CPF = re.compile(r"[0-9]{11}")


@mcp.tool(
    title="Triagem IBS/CBS do produtor rural",
    description=(
        "Triagem IBS/CBS de UM produtor rural pessoa física pelo CPF (LC 214/2025, arts. 164 e 165). Devolve "
        "nivel de 1 a 4 (1 confirmado_pelo_produtor, 2 indicios_de_contribuinte, 3 indicios_de_nao_contribuinte, "
        "4 sem_indicios_suficientes), motivos com base legal e data do dado, pendencias com as perguntas a "
        "fazer ao produtor, reverificar_em e as inscrições estaduais e empresas compatíveis achadas. Com a "
        "declaracao do produtor, o nível 1 traz condicao, condicao_desde e condicao_vigente. Sem declaração é "
        "indício, não confirmação: sempre repita ao usuário o aviso da resposta. Empresas compatíveis não são "
        "vínculo confirmado. Pode levar até 90 segundos. " + textos.CUSTO_TRIAGEM
    ),
)
async def triagem_ibs_cbs_produtor(
    ctx: Context,
    cpf: Annotated[str, Field(description="CPF do produtor, com ou sem pontuação.", max_length=20)],
    finalidade: Annotated[
        Finalidade,
        Field(description="Para que a triagem é feita. Fica no registro e não muda o resultado."),
    ],
    nome: Annotated[
        str | None,
        Field(description="Nome do produtor, opcional: só confirma o nome da inscrição estadual.", max_length=150),
    ] = None,
    declaracao: Annotated[
        dict[str, Any] | None,
        Field(
            description=(
                "Declaração assinada pelo produtor, só se o usuário tiver. Campos da API: modelo_versao, data "
                "(AAAA-MM-DD), ano, optou, receita_2024_acima_do_limite, acumulado_ano (reais), integracao, "
                "tem_cnpj_pf; opcionais data_pedido_opcao, inicio_atividade, cnpjs_declarados, mes_do_excesso, "
                "acumulado_ano_anterior, mes_do_excesso_anterior. Campo desconhecido é recusado."
            )
        ),
    ] = None,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    digitos = _NAO_ALFANUMERICO.sub("", cpf)
    if not _CPF.fullmatch(digitos):
        raise ToolError("O CPF tem 11 dígitos. Confira e tente de novo.")
    corpo: dict[str, Any] = {"cpf": digitos, "finalidade": finalidade}
    if nome and nome.strip():
        corpo["nome"] = nome.strip()
    if declaracao is not None:
        corpo["declaracao"] = declaracao
    # O CPF vai no corpo JSON, nunca na URL.
    return await _consulta_paga(ctx, "triagem_ibs_cbs_produtor", textos.CUSTO_TRIAGEM, confirmo_custo, corpo=corpo)


@mcp.tool(
    title="Saldo da conta",
    description=(
        "Saldo da conta em créditos (1 crédito = R$ 1) e quanto ele ainda rende. creditos traz plano "
        "(créditos do plano que restam no ciclo), extras (créditos extras, não vencem), guardados (créditos "
        "do plano que sobraram quando o plano venceu; voltam ao assinar um plano) e disponivel (plano + extras). "
        "consultas_restantes (IE, CNPJ, certidões) e notas_restantes (XML de NF-e) dividem o mesmo saldo. "
        "notas_restantes conta o XML com certificado; no Enterprise o XML sem certificado custa o dobro. "
        "Usa a chave da FiscalAPI e não consome consulta."
    ),
)
async def saldo(ctx: Context) -> dict[str, Any]:
    return await _chamar_api("saldo", _chave_ou_erro(ctx))


# --- monitor de NF-e -------------------------------------------------------

MAX_CHAVES_MONITOR = 1000
MAX_ITENS_LISTAGEM = 200

StatusMonitor = Literal[
    "autorizada",
    "autorizada_fora_prazo",
    "denegada",
    "cancelada",
    "cancelada_fora_prazo",
    "nao_encontrada",
    "chave_divergente",
]

CampoChavesMonitor = Annotated[
    list[Annotated[str, Field(max_length=60)]],
    Field(
        description="Chaves de acesso de NF-e (44 dígitos cada; separadores são ignorados), de 1 a 1.000.",
        min_length=1,
        max_length=MAX_CHAVES_MONITOR,
    ),
]


def _chave_nfe(chave: str) -> str:
    """44 dígitos, sem separador nem o prefixo "NFe"; senão ToolError."""
    digitos = "".join(c for c in chave if c in "0123456789")
    if len(digitos) != 44:
        raise ToolError("Cada chave de acesso da NF-e tem 44 dígitos. Confira e tente de novo.")
    return digitos


def _chaves_nfe(chaves: list[str]) -> list[str]:
    if not chaves:
        raise ToolError("Informe ao menos uma chave de acesso.")
    if len(chaves) > MAX_CHAVES_MONITOR:
        raise ToolError(f"Envie no máximo {MAX_CHAVES_MONITOR} chaves por chamada.")
    return [_chave_nfe(c) for c in chaves]


@mcp.tool(
    title="Monitorar chaves de NF-e",
    description=(
        "Coloca chaves de NF-e (modelo 55) no monitor da conta: a FiscalAPI acompanha cada nota na SEFAZ "
        "por até 180 dias (prazo_dias, padrão 180) e avisa no webhook da conta quando ela é cancelada, "
        "denegada ou recebe um evento (carta de correção, por exemplo). Sem certificado. O webhook é "
        "cadastrado pela API REST (PUT /api/monitor-nfe/webhook); sem ele, acompanhe pela listagem. "
        "Devolve, por chave, aceita, ja_monitorada ou invalida (com motivo), as aceitas e o valor cobrado. "
        + textos.CUSTO_MONITOR
    ),
)
async def monitorar_chaves_nfe(
    ctx: Context,
    chaves: CampoChavesMonitor,
    prazo_dias: Annotated[
        int | None, Field(description="Dias de monitoramento, de 1 a 180 (padrão: 180).", ge=1, le=180)
    ] = None,
    status_conhecido: Annotated[
        StatusMonitor | None,
        Field(description="Situação que o usuário já conhece (padrão: autorizada). O 1º aviso só sai se mudar."),
    ] = None,
    confirmo_custo: CampoConfirmo = False,
) -> dict[str, Any]:
    itens: list[dict[str, Any]] = []
    for chave_nfe in _chaves_nfe(chaves):
        item: dict[str, Any] = {"chave": chave_nfe}
        if status_conhecido:
            item["status_conhecido"] = status_conhecido
        itens.append(item)
    corpo: dict[str, Any] = {"chaves": itens}
    if prazo_dias is not None:
        corpo["prazo_dias"] = prazo_dias
    return await _consulta_paga(ctx, "monitorar_chaves_nfe", textos.CUSTO_MONITOR, confirmo_custo, corpo=corpo)


@mcp.tool(
    title="Listar chaves monitoradas de NF-e",
    description=(
        "Lista as chaves do monitor de NF-e da conta, do menos ao mais recentemente alterado: situação, "
        "se o monitoramento está ativo, fim previsto, próxima verificação e avisos que o webhook não "
        "recebeu (entregas_falhas). Passe proximo_cursor em cursor para a próxima página. Com "
        "alterado_desde, só o que mudou desde então (pode repetir itens). Usa a chave da FiscalAPI e não cobra."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
async def listar_chaves_monitoradas_nfe(
    ctx: Context,
    status: Annotated[StatusMonitor | None, Field(description="Só notas nesta situação.")] = None,
    ativo: Annotated[
        bool | None, Field(description="true: só monitoramentos correndo; false: só os encerrados.")
    ] = None,
    alterado_desde: Annotated[
        str | None,
        Field(description="ISO 8601, ex.: 2026-11-21T00:00:00-03:00 (sem fuso: horário de Brasília).", max_length=40),
    ] = None,
    cursor: Annotated[str | None, Field(description="proximo_cursor da página anterior.", max_length=200)] = None,
    limite: Annotated[int, Field(description="Itens por página, de 1 a 200.", ge=1, le=MAX_ITENS_LISTAGEM)] = 50,
) -> dict[str, Any]:
    chave = _chave_ou_erro(ctx)
    params: dict[str, Any] = {"limite": limite}
    if status:
        params["status"] = status
    if ativo is not None:
        params["ativo"] = "true" if ativo else "false"
    if alterado_desde and alterado_desde.strip():
        params["alterado_desde"] = alterado_desde.strip()
    if cursor and cursor.strip():
        params["cursor"] = cursor.strip()
    return await _chamar_api("listar_chaves_monitoradas_nfe", chave, params=params)


@mcp.tool(
    title="Consultar uma chave monitorada de NF-e",
    description=(
        "Situação atual de uma NF-e do monitor da conta, os eventos registrados na nota (cancelamento, "
        "carta de correção...), a próxima verificação, o fim do monitoramento e os avisos que o webhook não "
        "recebeu. Usa a chave da FiscalAPI e não cobra."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
async def consultar_chave_monitorada_nfe(
    ctx: Context,
    chave: Annotated[
        str, Field(description="Chave de acesso da NF-e (44 dígitos); separadores são ignorados.", max_length=60)
    ],
) -> dict[str, Any]:
    chave_api = _chave_ou_erro(ctx)
    return await _chamar_api("consultar_chave_monitorada_nfe", chave_api, chave_nfe=_chave_nfe(chave))


@mcp.tool(
    title="Parar de monitorar chaves de NF-e",
    description=(
        "Encerra o monitoramento das chaves informadas. Não há estorno, não sai aviso no webhook e "
        "monitorar a mesma chave de novo cobra outra vez: confirme com o usuário antes. Devolve quantas "
        "foram removidas e as que não estavam no monitor. Usa a chave da FiscalAPI e não cobra."
    ),
    annotations=ToolAnnotations(destructive_hint=True, open_world_hint=False),
)
async def remover_chaves_monitoradas_nfe(ctx: Context, chaves: CampoChavesMonitor) -> dict[str, Any]:
    chave = _chave_ou_erro(ctx)
    return await _chamar_api("remover_chaves_monitoradas_nfe", chave, corpo={"chaves": _chaves_nfe(chaves)})


# --- rotas HTTP fora do MCP ------------------------------------------------


@mcp.custom_route("/", methods=["GET"])
async def raiz(request: Request) -> Response:
    return JSONResponse(
        {
            "nome": "fiscalapi-mcp",
            "versao": __version__,
            "mcp": URL_PUBLICA,
            "documentacao": URL_DOCUMENTACAO,
        }
    )


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> Response:
    return JSONResponse({"status": "ok"})


def hosts_permitidos() -> list[str]:
    """Host aceitos em /mcp (proteção contra DNS rebinding). O domínio público
    do Railway vem da variável que o próprio Railway injeta no serviço."""
    hosts = ["mcp.fiscalapi.com.br", "localhost", "127.0.0.1"]
    # Com domínio próprio cadastrado, o Railway passa a injetar o domínio
    # próprio em RAILWAY_PUBLIC_DOMAIN; o *.up.railway.app vem em MCP_HOSTS_EXTRA
    # (lista separada por vírgula) para não cair enquanto o DNS não aponta.
    candidatos = [os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")]
    candidatos += os.environ.get("MCP_HOSTS_EXTRA", "").split(",")
    for host in candidatos:
        host = host.strip().lower()
        if host.endswith(".up.railway.app") and re.fullmatch(r"[a-z0-9.-]+", host) and host not in hosts:
            hosts.append(host)
    return [h for host in hosts for h in (host, f"{host}:*")]


seguranca = TransportSecuritySettings(
    allowed_hosts=hosts_permitidos(),
    allowed_origins=["https://mcp.fiscalapi.com.br", "http://localhost:*", "http://127.0.0.1:*"],
)

app = mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=seguranca)
