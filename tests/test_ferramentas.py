import json

import pytest

from fiscalapi_mcp import servidor
from tests.ajuda import dados, texto

pytestmark = pytest.mark.anyio

PAGAS = {
    "consultar_ie",
    "consultar_ie_todos_estados",
    "consultar_cnpj",
    "consultar_simples_nacional",
    "consultar_nfse",
    "consultar_cnd_estadual",
    "consultar_cndt",
    "consultar_cnd_federal",
    "consultar_crf_fgts",
    "baixar_xml_nfe_sem_certificado",
    "monitorar_chaves_nfe",
    "triagem_ibs_cbs_produtor",
}
MONITOR_SEM_CUSTO = {
    "listar_chaves_monitoradas_nfe",
    "consultar_chave_monitorada_nfe",
    "remover_chaves_monitoradas_nfe",
}
SEM_CHAVE = {"validar_inscricao_estadual", "cobertura"}
CHAVE = "fapi_chave_de_teste_123"


async def test_tools_list_tem_todas_as_ferramentas(cliente):
    resultado = await cliente.list_tools()
    por_nome = {ferramenta.name: ferramenta for ferramenta in resultado.tools}

    assert set(por_nome) == PAGAS | SEM_CHAVE | MONITOR_SEM_CUSTO | {"saldo"}
    for nome in SEM_CHAVE:
        assert por_nome[nome].annotations is not None
        assert por_nome[nome].annotations.read_only_hint is True
    for nome in PAGAS | {"saldo"}:
        anotacoes = por_nome[nome].annotations
        assert anotacoes is None or not anotacoes.read_only_hint
    for nome in PAGAS:
        assert "confirmo_custo" in por_nome[nome].input_schema["properties"]
        assert "R$" in (por_nome[nome].description or "")


async def test_validar_ie_valida(cliente, api_falsa):
    resultado = await cliente.call_tool("validar_inscricao_estadual", {"uf": "SP", "ie": "110.042.490.114"})

    assert not resultado.is_error
    corpo = dados(resultado)
    assert corpo["valida"] is True
    assert corpo["formatada"] == "110.042.490.114"
    assert "plano ou créditos extras" in corpo["proximo_passo"]
    assert api_falsa.requisicoes == []


async def test_validar_ie_invalida(cliente, api_falsa):
    resultado = await cliente.call_tool("validar_inscricao_estadual", {"uf": "MG", "ie": "0623079040082"})

    assert not resultado.is_error
    corpo = dados(resultado)
    assert corpo["valida"] is False
    assert "dígito" in corpo["motivo"]
    assert api_falsa.requisicoes == []


async def test_cobertura_nao_chama_a_api(cliente, api_falsa):
    resultado = await cliente.call_tool("cobertura", {})

    assert not resultado.is_error
    corpo = dados(resultado)
    assert len(corpo["inscricao_estadual"]["ufs"]) == 27
    assert "app.fiscalapi.com.br" in corpo["proximo_passo"]
    assert api_falsa.requisicoes == []


async def test_cobertura_manda_xml_de_cte_para_a_api_rest(cliente, api_falsa):
    resultado = await cliente.call_tool("cobertura", {})

    corpo = dados(resultado)
    assert "CT-e com certificado" in corpo["fora_deste_servidor"]
    assert api_falsa.requisicoes == []


async def test_cobertura_manda_difal_de_saida_para_a_api_rest(cliente, api_falsa):
    resultado = await cliente.call_tool("cobertura", {})

    corpo = dados(resultado)
    assert "DIFAL de saída" in corpo["fora_deste_servidor"]
    assert api_falsa.requisicoes == []


async def test_cobertura_manda_emissao_de_nfse_para_a_api_rest(cliente, api_falsa):
    resultado = await cliente.call_tool("cobertura", {})

    corpo = dados(resultado)
    assert corpo["emissao_nfse"]["ferramentas"] == []
    assert "certificado A1" in corpo["emissao_nfse"]["observacoes"][0]
    assert "emissão de NFS-e" in corpo["fora_deste_servidor"]
    assert api_falsa.requisicoes == []


async def test_nenhuma_ferramenta_emite_nfse(cliente):
    nomes = {f.name for f in (await cliente.list_tools()).tools}

    assert not any("emit" in nome for nome in nomes)


async def test_paga_sem_confirmo_custo_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("consultar_ie", {"uf": "MT", "cnpj": "12.345.678/0001-95"})

    assert resultado.is_error
    assert "confirmo_custo" in texto(resultado)
    assert "R$" in texto(resultado)
    assert api_falsa.requisicoes == []


async def test_paga_com_confirmo_custo_false_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("baixar_xml_nfe_sem_certificado", {"chave": "1" * 44, "confirmo_custo": False})

    assert resultado.is_error
    assert api_falsa.requisicoes == []


async def test_paga_sem_chave_explica_como_configurar(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({})

    resultado = await cliente.call_tool("consultar_cnpj", {"cnpj": "12345678000195", "confirmo_custo": True})

    assert resultado.is_error
    assert "X-API-Key" in texto(resultado)
    assert api_falsa.requisicoes == []


async def test_bearer_vira_x_api_key(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"Authorization": f"Bearer {CHAVE}"})
    api_falsa.corpo = {"request_id": "r1", "cnpj": "12345678000195", "result": {"razao_social": "EXEMPLO LTDA"}}

    resultado = await cliente.call_tool("consultar_cnpj", {"cnpj": "12.345.678/0001-95", "confirmo_custo": True})

    assert not resultado.is_error
    assert dados(resultado)["result"]["razao_social"] == "EXEMPLO LTDA"
    [requisicao] = api_falsa.requisicoes
    assert requisicao.headers["x-api-key"] == CHAVE
    assert "authorization" not in requisicao.headers
    assert requisicao.headers["user-agent"].startswith("fiscalapi-mcp/")
    assert requisicao.url.host == "api.fiscalapi.com.br"
    assert requisicao.url.path == "/api/consultar-cnpj"
    assert dict(requisicao.url.params) == {"cnpj": "12345678000195"}


async def test_x_api_key_tem_precedencia_sobre_bearer():
    headers = {"X-API-Key": "fapi_da_x_api_key_01", "Authorization": "Bearer fapi_do_bearer_000001"}
    assert servidor.chave_dos_headers(headers) == "fapi_da_x_api_key_01"


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer "},
        {"X-API-Key": "tem espaco"},
        {"X-API-Key": "x" * 300},
        {"X-API-Key": "fapi_chave_com_acentuação"},
        {"X-API-Key": "curta"},
    ],
)
async def test_chave_ausente_ou_malformada_vira_none(headers):
    assert servidor.chave_dos_headers(headers) is None


async def test_402_vira_mensagem_clara(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 402
    api_falsa.corpo = {
        "error": "LIMITE_ATINGIDO",
        "message": (
            "Seu saldo do plano Starter não cobre esta consulta. "
            "Compre créditos extras no painel ou mude de plano para continuar."
        ),
    }

    resultado = await cliente.call_tool("consultar_ie_todos_estados", {"cpf": "123.456.789-09", "confirmo_custo": True})

    assert resultado.is_error
    mensagem = texto(resultado)
    assert "Compre créditos extras no painel ou mude de plano" in mensagem
    assert "toda consulta pede plano ou créditos extras" in mensagem
    assert "app.fiscalapi.com.br" in mensagem
    assert CHAVE not in mensagem


async def test_403_nao_ecoa_a_chave(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 403
    api_falsa.corpo = {"title": "API_KEY_ERROR", "detail": "Invalid API key", "status": 403}

    resultado = await cliente.call_tool("consultar_cndt", {"cnpj": "12345678000195", "confirmo_custo": True})

    assert resultado.is_error
    assert "recusou a chave" in texto(resultado)
    assert CHAVE not in texto(resultado)


async def test_teto_de_consultas_pagas_por_hora(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    argumentos = {"uf": "MT", "cnpj": "12345678000195", "confirmo_custo": True}

    for _ in range(servidor.TETO_PAGAS_POR_HORA):
        resultado = await cliente.call_tool("consultar_cnd_estadual", argumentos)
        assert not resultado.is_error

    resultado = await cliente.call_tool("consultar_cnd_estadual", argumentos)

    assert resultado.is_error
    assert str(servidor.TETO_PAGAS_POR_HORA) in texto(resultado)
    assert len(api_falsa.requisicoes) == servidor.TETO_PAGAS_POR_HORA


async def test_teto_e_por_chave(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    for _ in range(servidor.TETO_PAGAS_POR_HORA):
        await cliente.call_tool("consultar_crf_fgts", {"cnpj": "12345678000195", "confirmo_custo": True})

    headers_do_cliente({"X-API-Key": "fapi_outra_chave"})
    resultado = await cliente.call_tool("consultar_crf_fgts", {"cnpj": "12345678000195", "confirmo_custo": True})

    assert not resultado.is_error


async def test_nfe_sem_certificado_manda_so_a_chave_no_corpo(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    chave_nfe = "35" + "1" * 42
    api_falsa.corpo = {
        "request_id": "r1",
        "total": 1,
        "com_dado": 1,
        "creditos_cobrados": 3,
        "resultados": [{"chave": chave_nfe, "status": "ok", "xml": "<nfeProc/>", "assinado": False}],
    }

    resultado = await cliente.call_tool(
        "baixar_xml_nfe_sem_certificado", {"chave": f"{chave_nfe[:4]} {chave_nfe[4:]}", "confirmo_custo": True}
    )

    assert not resultado.is_error
    [requisicao] = api_falsa.requisicoes
    assert requisicao.method == "POST"
    assert requisicao.url.path == "/api/consultar-nfe-xml-sem-certificado"
    assert json.loads(requisicao.content) == {"chave": chave_nfe}


async def test_um_documento_so(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool(
        "consultar_ie", {"uf": "MT", "cpf": "12345678909", "cnpj": "12345678000195", "confirmo_custo": True}
    )

    assert resultado.is_error
    assert api_falsa.requisicoes == []


async def test_pdf_base64_nao_vai_para_o_modelo(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.corpo = {
        "request_id": "r1",
        "result": {"tipo": "cndt", "status": "negativa", "pdf_base64": "JVBERi0xLjQK" * 1000},
    }

    resultado = await cliente.call_tool("consultar_cndt", {"cpf": "12345678909", "confirmo_custo": True})

    assert not resultado.is_error
    certidao = dados(resultado)["result"]
    assert certidao["pdf_base64"] == ""
    assert "pdf_omitido" in certidao
    assert "JVBERi0" not in texto(resultado)


async def test_saldo_nao_pede_confirmo_custo(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"Authorization": f"bearer {CHAVE}"})
    api_falsa.corpo = {
        "consultas_restantes": 1500,
        "notas_restantes": 500,
        "creditos": {"plano": 97.5, "extras": 0.0, "guardados": 0.0, "disponivel": 97.5},
    }

    resultado = await cliente.call_tool("saldo", {})

    assert not resultado.is_error
    assert dados(resultado) == api_falsa.corpo
    [requisicao] = api_falsa.requisicoes
    assert requisicao.url.path == "/api/saldo"
    assert requisicao.headers["x-api-key"] == CHAVE


async def test_chave_recusada_nao_ocupa_o_teto(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 403
    api_falsa.corpo = {"title": "API_KEY_ERROR", "detail": "Invalid API key", "status": 403}

    for _ in range(servidor.TETO_PAGAS_POR_HORA + 1):
        resultado = await cliente.call_tool("consultar_cndt", {"cnpj": "12345678000195", "confirmo_custo": True})
        assert "recusou a chave" in texto(resultado)

    assert len(api_falsa.requisicoes) == servidor.TETO_PAGAS_POR_HORA + 1


async def test_erro_da_api_nao_ecoa_documento(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 400
    api_falsa.corpo = {"title": "DOCUMENTO_INVALIDO", "detail": "Documento inválido: 12345678909", "status": 400}

    resultado = await cliente.call_tool("consultar_cndt", {"cpf": "12345678909", "confirmo_custo": True})

    assert resultado.is_error
    assert "12345678909" not in texto(resultado)
    assert "Documento inválido" in texto(resultado)


async def test_429_traz_o_motivo_e_a_espera(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 429
    api_falsa.corpo = {"error": "RATE_LIMIT_EXCEEDED", "message": "Limite de requisicoes do plano excedido."}
    api_falsa.headers = {"Retry-After": "12"}

    resultado = await cliente.call_tool("consultar_cnpj", {"cnpj": "12345678000195", "confirmo_custo": True})

    assert resultado.is_error
    assert "Limite de requisicoes do plano excedido." in texto(resultado)
    assert "12 s" in texto(resultado)


CHAVE_NFSE = "35503082211222333000181000000000012326100000045676"


async def test_simples_nacional_chama_a_rota_com_cnpj_limpo(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.corpo = {"request_id": "r1", "cnpj": "11222333000181", "optante_simples": True}

    resultado = await cliente.call_tool(
        "consultar_simples_nacional", {"cnpj": "11.222.333/0001-81", "confirmo_custo": True}
    )

    assert not resultado.is_error
    assert dados(resultado)["optante_simples"] is True
    [requisicao] = api_falsa.requisicoes
    assert requisicao.url.path == "/api/consultar-simples-nacional"
    assert dict(requisicao.url.params) == {"cnpj": "11222333000181"}


async def test_simples_nacional_sem_confirmo_custo_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("consultar_simples_nacional", {"cnpj": "11222333000181"})

    assert resultado.is_error
    assert api_falsa.requisicoes == []


async def test_nfse_chama_a_rota_com_a_chave_so_em_digitos(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.corpo = {"request_id": "r1", "chave": CHAVE_NFSE, "cached": False}

    com_espaco = CHAVE_NFSE[:25] + " " + CHAVE_NFSE[25:]
    resultado = await cliente.call_tool("consultar_nfse", {"chave": com_espaco, "confirmo_custo": True})

    assert not resultado.is_error
    [requisicao] = api_falsa.requisicoes
    assert requisicao.url.path == "/api/consultar-nfse"
    assert dict(requisicao.url.params) == {"chave": CHAVE_NFSE}


async def test_nfse_chave_com_tamanho_errado_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("consultar_nfse", {"chave": "1" * 44, "confirmo_custo": True})

    assert resultado.is_error
    assert "50 dígitos" in texto(resultado)
    assert api_falsa.requisicoes == []


async def test_cnd_federal_cpf_manda_data_de_nascimento(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool(
        "consultar_cnd_federal",
        {"cpf": "123.456.789-09", "data_nascimento": "12/04/1985", "confirmo_custo": True},
    )

    assert not resultado.is_error
    [requisicao] = api_falsa.requisicoes
    assert requisicao.url.path == "/api/consultar-cnd-federal"
    assert dict(requisicao.url.params) == {"cpf": "12345678909", "data_nascimento": "12/04/1985"}


async def test_cnd_federal_cpf_sem_data_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("consultar_cnd_federal", {"cpf": "12345678909", "confirmo_custo": True})

    assert resultado.is_error
    assert api_falsa.requisicoes == []


async def test_cnd_federal_cnpj_ignora_data_de_nascimento(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool(
        "consultar_cnd_federal",
        {"cnpj": "11222333000181", "data_nascimento": "12/04/1985", "confirmo_custo": True},
    )

    assert not resultado.is_error
    [requisicao] = api_falsa.requisicoes
    assert dict(requisicao.url.params) == {"cnpj": "11222333000181"}


# CPF fictício com dígito verificador válido.
CPF_PRODUTOR = "529.982.247-25"


async def test_triagem_manda_o_cpf_so_no_corpo(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.corpo = {
        "nivel": 3,
        "nivel_codigo": "indicios_de_nao_contribuinte",
        "aviso": "Triagem com evidência datada. Não substitui o cadastro oficial.",
    }
    declaracao = {
        "modelo_versao": "2026.1",
        "data": "2026-12-18",
        "ano": 2026,
        "optou": False,
        "receita_2024_acima_do_limite": False,
        "acumulado_ano": 3900000.0,
        "integracao": False,
        "tem_cnpj_pf": False,
    }

    resultado = await cliente.call_tool(
        "triagem_ibs_cbs_produtor",
        {
            "cpf": CPF_PRODUTOR,
            "finalidade": "compra_de_produtor",
            "nome": " Produtor Exemplo ",
            "declaracao": declaracao,
            "confirmo_custo": True,
        },
    )

    assert not resultado.is_error
    assert dados(resultado)["nivel"] == 3
    [requisicao] = api_falsa.requisicoes
    assert requisicao.method == "POST"
    assert requisicao.url.path == "/api/triagem-ibs-cbs-produtor"
    assert requisicao.url.query == b""
    assert json.loads(requisicao.content) == {
        "cpf": "52998224725",
        "finalidade": "compra_de_produtor",
        "nome": "Produtor Exemplo",
        "declaracao": declaracao,
    }


async def test_triagem_sem_confirmo_custo_explica_o_preco(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool("triagem_ibs_cbs_produtor", {"cpf": CPF_PRODUTOR, "finalidade": "cadastro"})

    assert resultado.is_error
    assert "R$ 2,00" in texto(resultado)
    assert api_falsa.requisicoes == []


async def test_triagem_cpf_com_tamanho_errado_nao_chama_a_api(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})

    resultado = await cliente.call_tool(
        "triagem_ibs_cbs_produtor", {"cpf": "529.982.247", "finalidade": "cadastro", "confirmo_custo": True}
    )

    assert resultado.is_error
    assert api_falsa.requisicoes == []


async def test_triagem_422_diz_o_campo_sem_ecoar_o_pedido(cliente, api_falsa, headers_do_cliente):
    headers_do_cliente({"X-API-Key": CHAVE})
    api_falsa.status = 422
    api_falsa.corpo = {
        "title": "PAYLOAD_INVALIDO",
        "detail": "Parâmetros inválidos",
        "status": 422,
        "erros": [{"campo": "declaracao.ano", "mensagem": "Input should be greater than or equal to 2026"}],
    }

    resultado = await cliente.call_tool(
        "triagem_ibs_cbs_produtor",
        {"cpf": CPF_PRODUTOR, "finalidade": "cadastro", "declaracao": {"ano": 2025}, "confirmo_custo": True},
    )

    assert resultado.is_error
    assert "declaracao.ano" in texto(resultado)
    assert "52998224725" not in texto(resultado)


async def test_cobertura_lista_a_triagem(cliente, api_falsa):
    resultado = await cliente.call_tool("cobertura", {})

    corpo = dados(resultado)
    assert corpo["triagem_ibs_cbs_produtor"]["ferramentas"] == ["triagem_ibs_cbs_produtor"]
    assert api_falsa.requisicoes == []
