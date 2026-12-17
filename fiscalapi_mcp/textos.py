"""Textos fixos: custos, cobertura e mensagens.

Valores conferidos no backend da FiscalAPI em 15/11/2026 (saldo em créditos,
1 crédito = R$ 1, e preço em R$ de cada tipo, com os créditos do plano e com os
créditos extras). Mudou o preço lá, muda aqui.
"""

CHAMADA_PARA_CHAVE = (
    "Para consultar dados reais: crie a chave em app.fiscalapi.com.br e tenha plano ou créditos extras "
    "(planos a partir de R$ 50 por mês)"
)

COMO_CONFIGURAR_CHAVE = (
    "Configure no cliente MCP o header X-API-Key: <sua chave> "
    "(ou Authorization: Bearer <sua chave>). A chave fica em app.fiscalapi.com.br, em Chave API."
)

# Preço de UMA consulta, por plano: com os créditos do plano e, entre parênteses, com os créditos extras.
_PRECO_1 = "Starter R$ 0,10 (R$ 0,12 com créditos extras); Pro R$ 0,065 (R$ 0,085); Enterprise R$ 0,025 (R$ 0,035)"
_PRECO_AO_VIVO = (
    "Starter R$ 0,30 (R$ 0,36 com créditos extras); Pro R$ 0,195 (R$ 0,255); Enterprise R$ 0,075 (R$ 0,105)"
)
_PRECO_NFE_SEM_CERT = (
    "Starter R$ 0,30 (R$ 0,36 com créditos extras); Pro R$ 0,195 (R$ 0,255); Enterprise R$ 0,05 (R$ 0,05)"
)

# O saldo é em créditos; cada consulta desconta dele o preço do tipo.
_DO_SALDO = "descontado do saldo em créditos (1 crédito = R$ 1)"

_COBRANCA = (
    "Erro não é cobrado. Resposta sem inscrição encontrada, sem_certidao ou nao_contribuinte conta como consulta."
)
_GRATIS = "Exige plano ou créditos extras: as 10 consultas grátis do mês são só no painel, não valem pelo MCP."

CUSTO_CONSULTA = f"Custo por consulta, {_DO_SALDO}: {_PRECO_1}. {_COBRANCA}"
CUSTO_CONSULTA_GRATIS = f"{CUSTO_CONSULTA} {_GRATIS}"
CUSTO_IE_TODOS = f"{CUSTO_CONSULTA} Exige plano ou créditos extras."
CUSTO_CNPJ = f"Custo por consulta, {_DO_SALDO}: {_PRECO_1}; com ao_vivo=true, {_PRECO_AO_VIVO}. {_COBRANCA} {_GRATIS}"
CUSTO_NFE_SEM_CERT = (
    f"Custo por chave, {_DO_SALDO}: {_PRECO_NFE_SEM_CERT}. "
    "Cobra o XML entregue e também a chave cuja nota não foi encontrada (nao_encontrado); a mesma chave "
    "repetida logo depois de um nao_encontrado, chave inválida e erro não são cobrados. Precisa de plano ou "
    "créditos extras."
)

CUSTO_SIMPLES = f"Custo por consulta, {_DO_SALDO}: {_PRECO_1}. Erro não é cobrado. {_GRATIS}"
CUSTO_NFSE = (
    f"Custo por nota, {_DO_SALDO}: {_PRECO_NFE_SEM_CERT}. Cobra só a NFS-e "
    f"entregue; chave inválida, nota não encontrada e erro não são cobrados. {_GRATIS}"
)

# Triagem IBS/CBS do produtor: 20 consultas comuns por triagem, mais 1 por empresa do produtor
# conferida no Simples Nacional (até 3). O saldo precisa cobrir 23 antes de começar.
_PRECO_TRIAGEM = "Starter R$ 2,00 (R$ 2,40 com créditos extras); Pro R$ 1,30 (R$ 1,70); Enterprise R$ 0,50 (R$ 0,70)"
CUSTO_TRIAGEM = (
    f"Custo por triagem, {_DO_SALDO}: {_PRECO_TRIAGEM} (20 consultas), mais 1 consulta por empresa do produtor "
    "conferida no Simples Nacional, até 3. O saldo precisa cobrir 23 consultas antes de começar; cobra só o "
    "usado. Erro não é cobrado. Exige plano ou créditos extras: as consultas grátis do mês não valem aqui."
)

_PRECO_MONITOR = "Starter R$ 0,03; Pro R$ 0,02; Enterprise R$ 0,015 (mesmo preço com créditos extras)"
CUSTO_MONITOR = (
    f"Custo por chave aceita, {_DO_SALDO}: {_PRECO_MONITOR}, uma vez, cobrindo todo o acompanhamento. "
    "Chave já monitorada pela conta e chave inválida não são cobradas. Sem saldo para todas as aceitas, "
    "nenhuma entra. Precisa de plano ou créditos extras."
)

LIMITES_DA_API = (
    "Limite por minuto da conta: Starter 20, Pro 60, Enterprise 120 consultas "
    "(conta sem plano: 5). XML de NF-e sem certificado: até 2 consultas simultâneas por conta."
)

UFS = (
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
)

COBERTURA = {
    "inscricao_estadual": {
        "ferramentas": ["consultar_ie", "consultar_ie_todos_estados"],
        "ufs": list(UFS),
        "busca_por": ["CPF", "CNPJ", "IE"],
        "o_que_devolve": (
            "Dados cadastrais de cada inscrição: número, razão social, situação, tipo de IE, endereço, "
            "CNAE principal, regime de apuração e data de início; atividades secundárias sob pedido "
            "(secundarias=true)."
        ),
        "observacoes": [
            "Por CPF em todos os estados menos SP, que busca só por CNPJ ou IE.",
            "consultar_ie_todos_estados procura nos 27 estados numa chamada e conta como 1 consulta.",
        ],
    },
    "cnpj": {
        "ferramentas": ["consultar_cnpj"],
        "o_que_devolve": (
            "Cadastro público do CNPJ na Receita Federal: razão social, nome fantasia, situação cadastral "
            "e motivo, abertura, matriz ou filial, CNAE principal e secundários, natureza jurídica, "
            "capital social, endereço, telefones, e-mail, quadro societário, opção pelo Simples Nacional "
            "e pelo MEI (da base mensal da Receita Federal) e regime tributário (Simples, MEI, Lucro "
            "Presumido, Lucro Real; o Lucro vem da última declaração anual da empresa). Com ao_vivo=true, "
            "consulta a Receita Federal "
            "na hora; nesse modo Simples e MEI voltam vazios."
        ),
    },
    "cnd_estadual": {
        "ferramentas": ["consultar_cnd_estadual"],
        "ufs": list(UFS),
        "busca_por": ["CPF", "CNPJ"],
        "o_que_devolve": (
            "Situação da Certidão Negativa de Débitos estadual (ICMS) na UF: negativa, positiva, "
            "positiva_com_efeitos_de_negativa, nao_contribuinte ou sem_certidao, com emissão, validade "
            "e protocolo."
        ),
        "observacoes": ["Alguns estados respondem nao_contribuinte quando o documento não tem inscrição lá."],
    },
    "simples_nacional": {
        "ferramentas": ["consultar_simples_nacional"],
        "busca_por": ["CNPJ"],
        "o_que_devolve": (
            "Situação do CNPJ no Simples Nacional (com a data da opção), no SIMEI e nos regimes regulares "
            "de IBS e CBS, com eventos futuros. Para filiais, a situação é a da matriz."
        ),
    },
    "nfse_por_chave": {
        "ferramentas": ["consultar_nfse"],
        "o_que_devolve": (
            "NFS-e do padrão nacional pela chave de acesso de 50 dígitos, sem certificado: emitente, tomador, "
            "serviço, tributação municipal e federal e situação de geração. Uma consulta nova leva de 30 a 60 "
            "segundos. O PDF do DANFSe não vem pelo MCP; está na API REST (danfse=true)."
        ),
    },
    "certidoes_federais": {
        "ferramentas": ["consultar_cndt", "consultar_cnd_federal", "consultar_crf_fgts"],
        "busca_por": ["CPF", "CNPJ"],
        "o_que_devolve": {
            "cndt": "Certidão Negativa de Débitos Trabalhistas (TST).",
            "cnd_federal": "Certidão de débitos de tributos federais e Dívida Ativa da União (Receita Federal e PGFN).",
            "crf_fgts": "Certificado de Regularidade do FGTS (Caixa).",
        },
    },
    "xml_nfe_sem_certificado": {
        "ferramentas": ["baixar_xml_nfe_sem_certificado"],
        "o_que_devolve": (
            "XML de uma NF-e (modelo 55) a partir da chave de acesso de 44 posições, sem certificado, com os "
            "mesmos dados da nota autorizada (chave, protocolo, emitente, itens e valores). Não serve para "
            "validar a assinatura; para isso, use a consulta com certificado, no painel ou na API REST."
        ),
    },
    "monitor_nfe": {
        "ferramentas": [
            "monitorar_chaves_nfe",
            "listar_chaves_monitoradas_nfe",
            "consultar_chave_monitorada_nfe",
            "remover_chaves_monitoradas_nfe",
        ],
        "ufs": list(UFS),
        "o_que_devolve": (
            "Acompanha cada NF-e (modelo 55) na SEFAZ por até 180 dias e avisa no webhook da conta quando a "
            "nota é cancelada, denegada ou recebe um evento (carta de correção, por exemplo). Sem certificado. "
            "A listagem e a consulta por chave mostram a situação atual, os eventos e a próxima verificação."
        ),
        "observacoes": [
            "O webhook (URL e segredo da assinatura) é cadastrado pela API REST: PUT /api/monitor-nfe/webhook.",
            "Chave com mais de 180 dias da emissão é recusada sem cobrança.",
        ],
    },
    "emissao_nfse": {
        "ferramentas": [],
        "onde": "API REST (https://docs.fiscalapi.com.br/docs/emissao-nfse/visao-geral) e SDKs oficiais",
        "o_que_faz": (
            "Emite a NFS-e do padrão nacional pela empresa do cliente, assinada com o certificado A1 dela: "
            "cadastro de empresas e do certificado, emissão, consulta, cancelamento, substituição, XML, DANFSe "
            "e aviso por webhook assinado. Homologação grátis (1.000 notas por mês); em produção, cobra só a "
            "nota autorizada (Starter R$ 0,15, Pro R$ 0,10, Enterprise R$ 0,07)."
        ),
        "observacoes": [
            "Não há ferramenta de emissão neste servidor: o certificado A1 e a senha passariam pelo contexto "
            "do modelo. Emita pela API REST ou pelos SDKs (Python, Node.js, PHP) e pelo node do n8n.",
            "A consulta de NFS-e emitida por terceiros, pela chave de acesso, é a ferramenta consultar_nfse.",
        ],
    },
    "triagem_ibs_cbs_produtor": {
        "ferramentas": ["triagem_ibs_cbs_produtor"],
        "busca_por": ["CPF"],
        "o_que_devolve": (
            "Indício de que o produtor rural pessoa física é ou não contribuinte do IBS e da CBS (LC 214/2025, "
            "arts. 164 e 165): nível de 1 a 4, motivos com base legal e data do dado, perguntas a fazer ao "
            "produtor e quando reverificar. Com a declaração do produtor, o nível 1 traz a condição e a data de "
            "efeito. Triagem com evidência datada: não substitui o cadastro oficial."
        ),
        "observacoes": [
            "Limites por conta: 2.000 triagens por dia e 3 ao mesmo tempo. Pode levar até 90 segundos.",
            "Em lote (planilha de até 5.000 CPFs), só no painel.",
        ],
    },
    "sem_chave": {
        "ferramentas": ["validar_inscricao_estadual", "cobertura"],
        "o_que_devolve": "Conferência do formato e do dígito verificador da IE nas 27 UFs, e este resumo.",
    },
    "fora_deste_servidor": (
        "As demais consultas da API (CND de todos os estados de uma vez, XML de NF-e e de CT-e com certificado, "
        "DIFAL de saída por UF de destino com o certificado do emitente, emissão de NFS-e com o certificado A1 "
        "da empresa, cadastro do webhook do monitor de NF-e, consulta em massa e outras) estão na API REST: "
        "https://docs.fiscalapi.com.br"
    ),
    "limites": LIMITES_DA_API,
}

# {motivo} = o texto que a API mandou no 402 (saldo em créditos que não cobre a
# consulta, ou conta sem plano nem créditos). Vazio, fica só o geral.
MSG_402 = (
    "A FiscalAPI não liberou esta consulta pelo saldo da conta{motivo}. Pelo MCP e pela API, toda consulta pede "
    "plano ou créditos extras (planos a partir de R$ 50 por mês). Assine um plano em app.fiscalapi.com.br; "
    "quem já tem plano pode comprar créditos extras lá."
)
MSG_CHAVE_RECUSADA = "A FiscalAPI recusou a chave: ausente, inválida ou revogada. " + COMO_CONFIGURAR_CHAVE
MSG_5XX = (
    "A FiscalAPI não conseguiu concluir a consulta agora (HTTP {status}). "
    "Erro não é cobrado; tente de novo em alguns minutos."
)
MSG_TIMEOUT = (
    "A consulta passou de 95 segundos sem resposta. Se a FiscalAPI concluir depois, ela pode ser cobrada: "
    "confira o saldo (ferramenta saldo) antes de repetir."
)
MSG_REDE = "Não foi possível falar com a FiscalAPI agora. Tente de novo em alguns minutos."
