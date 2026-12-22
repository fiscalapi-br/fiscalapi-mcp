# FiscalAPI MCP

Servidor MCP para consultar inscrição estadual (SINTEGRA) nos 27 estados, CNPJ na Receita Federal e certidões (CND estadual, CND Federal, CNDT, CRF/FGTS) dentro do Claude, do Cursor e do VS Code. No ChatGPT, o conector valida inscrição estadual e mostra a cobertura por estado. É o servidor [MCP](https://modelcontextprotocol.io) oficial da [FiscalAPI](https://fiscalapi.com.br).

Também consulta Simples Nacional e NFS-e pela chave, baixa o XML de NF-e só com a chave de acesso, sem certificado, coloca chaves de NF-e no Monitor de NF-e e faz a triagem IBS/CBS do produtor rural pelo CPF, usando a sua conta da FiscalAPI.

**Endereço:** `https://mcp.fiscalapi.com.br/mcp` (Streamable HTTP). No registro oficial de servidores MCP: `io.github.fiscalapi-br/fiscalapi-mcp`.

**Documentação:** [docs.fiscalapi.com.br/docs/getting-started/mcp](https://docs.fiscalapi.com.br/docs/getting-started/mcp)

Duas ferramentas funcionam sem chave e não cobram nada: `validar_inscricao_estadual` e `cobertura`. As outras usam a sua chave da FiscalAPI e cobram do saldo da conta, como a API REST.

Para consultar dados reais: crie a chave em [app.fiscalapi.com.br](https://app.fiscalapi.com.br) e tenha plano ou créditos extras (planos a partir de R$ 50 por mês).

## Configurar

A chave vai no header `X-API-Key` (também aceita `Authorization: Bearer <chave>`). Troque `fapi_sua_chave` pela sua.

### Claude Code

```bash
claude mcp add --transport http fiscalapi https://mcp.fiscalapi.com.br/mcp --header "X-API-Key: fapi_sua_chave"
```

Para não deixar a chave no histórico do terminal, guarde-a numa variável de ambiente e use `--header "X-API-Key: $FISCALAPI_API_KEY"`.

### Cursor

`.cursor/mcp.json` (no projeto) ou `~/.cursor/mcp.json` (global):

```json
{
  "mcpServers": {
    "fiscalapi": {
      "url": "https://mcp.fiscalapi.com.br/mcp",
      "headers": {
        "X-API-Key": "${env:FISCALAPI_API_KEY}"
      }
    }
  }
}
```

### VS Code

`.vscode/mcp.json`. O VS Code pede a chave na primeira vez e guarda de forma segura:

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "fiscalapi-chave",
      "description": "Chave da FiscalAPI",
      "password": true
    }
  ],
  "servers": {
    "fiscalapi": {
      "type": "http",
      "url": "https://mcp.fiscalapi.com.br/mcp",
      "headers": {
        "X-API-Key": "${input:fiscalapi-chave}"
      }
    }
  }
}
```

### ChatGPT (modo desenvolvedor)

Crie um conector com a URL `https://mcp.fiscalapi.com.br/mcp`, sem autenticação. Os conectores do ChatGPT aceitam só OAuth ou nenhuma autenticação, não uma chave de API em header, então por lá funcionam só as ferramentas sem chave (`validar_inscricao_estadual` e `cobertura`). Para as consultas pagas, use um cliente que envia o header, como os de cima.

## Ferramentas

O saldo da conta é em créditos (1 crédito = R$ 1), e cada consulta desconta o preço dela. Preço de 1 consulta por plano, com os créditos do plano (com créditos extras entre parênteses): Starter R$ 0,10 (R$ 0,12); Pro R$ 0,065 (R$ 0,085); Enterprise R$ 0,025 (R$ 0,035). Como funcionam os créditos: https://fiscalapi.com.br/creditos/ . Consulta que termina em erro não é cobrada; resposta sem inscrição encontrada, `sem_certidao` ou `nao_contribuinte` conta como consulta.

| Ferramenta | O que faz | Custo | Rota na API REST |
|---|---|---|---|
| `validar_inscricao_estadual` | Confere formato e dígito verificador da IE na UF. Não diz se a IE existe ou está ativa. | Sem chave, sem custo | Não usa a API |
| `cobertura` | O que a FiscalAPI consulta, por produto e UF, e os limites da API. | Sem chave, sem custo | Não usa a API |
| `consultar_ie` | [Inscrição Estadual](https://fiscalapi.com.br/consulta-inscricao-estadual/) numa UF, por CPF, CNPJ ou IE (por CPF, todos os estados menos SP). | 1 consulta | [`GET /api/consultar`](https://docs.fiscalapi.com.br/docs/consulta-ie/consultar-ie) |
| `consultar_ie_todos_estados` | Inscrições nos 27 estados numa chamada, por CPF, CNPJ ou IE. | 1 consulta | [`GET /api/consultar-ie-todos`](https://docs.fiscalapi.com.br/docs/consulta-ie/consultar-ie-todos) |
| `consultar_cnpj` | [Cadastro público do CNPJ](https://fiscalapi.com.br/consulta-cnpj/) na Receita Federal, com Simples, MEI e [regime tributário](https://fiscalapi.com.br/consulta-regime-tributario-cnpj/) (Simples, MEI, Lucro Presumido, Lucro Real). `ao_vivo=true` consulta na hora. | 1 consulta; ao vivo, R$ 0,30 (Starter), R$ 0,195 (Pro) ou R$ 0,075 (Enterprise) | [`GET /api/consultar-cnpj`](https://docs.fiscalapi.com.br/docs/enriquecimento/consultar-cnpj) |
| `consultar_simples_nacional` | Situação do CNPJ no [Simples Nacional](https://fiscalapi.com.br/consulta-simples-nacional/), SIMEI e regimes IBS/CBS. | 1 consulta | [`GET /api/consultar-simples-nacional`](https://docs.fiscalapi.com.br/docs/enriquecimento/consultar-simples-nacional) |
| `consultar_nfse` | [NFS-e](https://fiscalapi.com.br/consulta-nfse/) do padrão nacional pela chave de 50 dígitos, sem certificado. O PDF do DANFSe fica na API REST. | R$ 0,30 (Starter), R$ 0,195 (Pro) ou R$ 0,05 (Enterprise) por nota; só a nota entregue | [`GET /api/consultar-nfse`](https://docs.fiscalapi.com.br/docs/nfse/consultar-nfse) |
| `consultar_cnd_estadual` | [CND estadual](https://fiscalapi.com.br/cnd-estadual/) (ICMS) de CPF ou CNPJ na UF. | 1 consulta | [`GET /api/consultar-cnd`](https://docs.fiscalapi.com.br/docs/cnd/consultar-cnd) |
| `consultar_cndt` | [CNDT](https://fiscalapi.com.br/cndt/), Certidão Negativa de Débitos Trabalhistas. | 1 consulta | [`GET /api/consultar-cndt`](https://docs.fiscalapi.com.br/docs/certidoes-federais/consultar-cndt) |
| `consultar_cnd_federal` | [CND Federal](https://fiscalapi.com.br/cnd-federal/), certidão de tributos federais e Dívida Ativa da União (CPF exige `data_nascimento`). | 1 consulta | [`GET /api/consultar-cnd-federal`](https://docs.fiscalapi.com.br/docs/certidoes-federais/consultar-cnd-federal) |
| `consultar_crf_fgts` | [CRF/FGTS](https://fiscalapi.com.br/crf-fgts/), Certificado de Regularidade do FGTS. | 1 consulta | [`GET /api/consultar-crf-fgts`](https://docs.fiscalapi.com.br/docs/certidoes-federais/consultar-crf-fgts) |
| `baixar_xml_nfe_sem_certificado` | [XML de uma NF-e sem certificado](https://fiscalapi.com.br/xml-nfe-sem-certificado/) (modelo 55), pela chave de acesso, com os mesmos dados da nota autorizada. Não serve para validar a assinatura. | R$ 0,30 (Starter), R$ 0,195 (Pro) ou R$ 0,05 (Enterprise) por chave | [`POST /api/consultar-nfe-xml-sem-certificado`](https://docs.fiscalapi.com.br/docs/nfe/consultar-nfe-xml-sem-certificado) |
| `triagem_ibs_cbs_produtor` | [Triagem IBS/CBS do produtor rural](https://fiscalapi.com.br/triagem-ibs-cbs-produtor-rural/) pelo CPF (no corpo): nível de 1 a 4, motivos com base legal, perguntas ao produtor e quando reverificar. Com a declaração do produtor, o nível 1 traz a condição. Não substitui o cadastro oficial. | 20 consultas: R$ 2,00 (Starter), R$ 1,30 (Pro) ou R$ 0,50 (Enterprise), mais 1 consulta por empresa conferida no Simples Nacional (até 3) | [`POST /api/triagem-ibs-cbs-produtor`](https://docs.fiscalapi.com.br/docs/triagem-ibs-cbs/produtor-rural) |
| `monitorar_chaves_nfe` | Coloca até 1.000 chaves de NF-e no [Monitor](https://fiscalapi.com.br/monitor-nfe/): a FiscalAPI acompanha cada nota na SEFAZ por até 180 dias e avisa no webhook da conta quando ela é cancelada, denegada ou recebe um evento. | R$ 0,03 (Starter), R$ 0,02 (Pro) ou R$ 0,015 (Enterprise) por chave aceita, uma vez; chave já monitorada ou inválida não cobra | [`POST /api/monitor-nfe/chaves`](https://docs.fiscalapi.com.br/docs/monitor-nfe/cadastrar-chaves) |
| `listar_chaves_monitoradas_nfe` | Chaves do monitor com situação, fim previsto, próxima verificação e avisos que falharam (paginada por cursor). | Não cobra | [`GET /api/monitor-nfe/chaves`](https://docs.fiscalapi.com.br/docs/monitor-nfe/consultar-chaves) |
| `consultar_chave_monitorada_nfe` | Situação, eventos registrados e próxima verificação de uma chave do monitor. | Não cobra | [`GET /api/monitor-nfe/chaves/{chave}`](https://docs.fiscalapi.com.br/docs/monitor-nfe/consultar-chaves) |
| `remover_chaves_monitoradas_nfe` | Para de monitorar as chaves (sem estorno; monitorar de novo cobra outra vez). | Não cobra | [`POST /api/monitor-nfe/chaves/remover`](https://docs.fiscalapi.com.br/docs/monitor-nfe/remover-chaves) |
| `saldo` | Saldo em créditos (do plano, extras, guardados e disponível) e quanto ele ainda rende, em consultas e em notas. | Não consome consulta | [`GET /api/saldo`](https://docs.fiscalapi.com.br/docs/referencia/consultar-saldo) |

Pelo MCP toda consulta pede plano ou créditos extras, a partir de R$ 50 por mês. As 10 consultas grátis do mês são só no painel (app.fiscalapi.com.br). O XML de NF-e sem certificado cobra também a chave cuja nota não foi encontrada (menos a mesma chave repetida logo depois).

O XML de [NF-e](https://fiscalapi.com.br/nfe-por-chave/) e de [CT-e](https://fiscalapi.com.br/cte-por-chave/) com certificado e o [DIFAL de saída](https://fiscalapi.com.br/consulta-difal/) não existem no MCP: o certificado e a senha passariam pelo contexto do modelo. Use a API REST ([NF-e](https://docs.fiscalapi.com.br/docs/nfe/consultar-nfe-chave), [CT-e](https://docs.fiscalapi.com.br/docs/cte/consultar-cte-xml), [DIFAL](https://docs.fiscalapi.com.br/docs/difal/consultar-difal-saida)) ou o painel.

A [emissão de NFS-e](https://fiscalapi.com.br/emissao-nfse/) Nacional também não existe no MCP, pelo mesmo motivo: a nota é assinada com o certificado A1 da empresa, que não pode passar pelo modelo. Emita pela [API REST](https://docs.fiscalapi.com.br/docs/emissao-nfse/visao-geral) ou pelos SDKs ([Python](https://github.com/fiscalapi-br/fiscalapi-python), [Node.js](https://github.com/fiscalapi-br/fiscalapi-node), [PHP](https://github.com/fiscalapi-br/fiscalapi-php)). A ferramenta `cobertura` explica isso ao agente.

O webhook do Monitor de NF-e (URL e segredo da assinatura) também fica fora do MCP: o segredo passaria pelo contexto do modelo. Cadastre pela API REST (`PUT /api/monitor-nfe/webhook`); sem webhook, o monitor funciona e o agente acompanha pela listagem.

O PDF das certidões não volta pelo MCP (é grande demais para o modelo). Na [API REST](https://docs.fiscalapi.com.br/docs/certidoes-federais/consultar-cnd-federal) ele vem no campo `pdf_base64`; repetir a consulta lá cobra de novo.

A consulta de [NFC-e](https://fiscalapi.com.br/consulta-nfce/) e as de imóvel rural ([CNIR/CAFIR](https://fiscalapi.com.br/cnir-cafir/), [CAR](https://fiscalapi.com.br/consulta-car/), [ONR](https://fiscalapi.com.br/consulta-onr/) e [SIGEF](https://docs.fiscalapi.com.br/docs/sigef/parcelas)) ainda não têm ferramenta aqui: use a API REST.

### NFC-e pela API REST

A NFC-e (cupom fiscal eletrônico, modelo 65) sai só com a chave de acesso, sem certificado:

```bash
curl --max-time 100 -X POST "https://api.fiscalapi.com.br/api/consultar-nfce" \
  -H "X-API-Key: $FISCALAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"chave":"35261199999999000191650010000000011000000017"}'
```

A chave de acesso do exemplo é fictícia: com a [chave de homologação](https://docs.fiscalapi.com.br/docs/getting-started/homologacao) (`fapi_test_`), ela devolve um cupom de teste, sem custo. Trate a resposta pelo campo `status`: em `ok`, `situacao.codigo` vem `autorizada` ou `cancelada` (ou `desconhecida`, se não deu para conferir na hora) e `nota` traz `emitente`, `itens`, `valor_total` e `pagamentos`. Os outros valores são `nao_encontrado`, `erro` e `uf_indisponivel`.

| Rota | O que volta | Estados | Starter | Pro | Enterprise |
|---|---|---|---|---|---|
| [`POST /api/consultar-nfce`](https://docs.fiscalapi.com.br/docs/nfce/consultar-nfce) | Nota completa: emitente, itens, totais, pagamentos e situação | 24 (em AC, ES e RR, só a situação) | R$ 0,20 | R$ 0,13 | R$ 0,07 |
| [`POST /api/consultar-nfce-situacao`](https://docs.fiscalapi.com.br/docs/nfce/consultar-nfce-situacao) | Se o cupom existe, está autorizado ou foi cancelado | 27 | R$ 0,04 | R$ 0,025 | R$ 0,01 |

Preço por nota encontrada, com os créditos do plano. Nota não encontrada e falha não são cobradas. As duas rotas cobrem, em geral, notas dos últimos 6 meses; em SC e na PB, a nota completa vai até 5 anos. Limite por conta: 30 consultas por minuto e 6 ao mesmo tempo, somando as duas rotas.

### Freios

- Toda ferramenta que cobra tem o parâmetro `confirmo_custo`. Sem `confirmo_custo=true`, ela só explica o custo e não consulta nada. O agente deve mostrar o custo e esperar o seu OK.
- Este servidor aceita até 30 consultas pagas por hora por chave (chave recusada pela API não conta). Para volume, use a API REST direto.
- Valem também os limites da sua conta: por minuto, Starter 20, Pro 60 e Enterprise 120 consultas (conta sem plano: 5); XML de NF-e sem certificado, 2 consultas simultâneas.

## Segurança

- A chave só é repassada à API da FiscalAPI (`https://api.fiscalapi.com.br`) no header `X-API-Key`, a cada chamada. O servidor não tem banco de dados, não registra headers e não guarda a chave: para contar o teto por hora, mantém em memória só um hash (SHA-256) dela, descartado depois que a janela de 1 hora passa (ou quando a chave é recusada pela API).
- O servidor só fala com `api.fiscalapi.com.br`; os caminhos são fixos no código e o que você informa vai como parâmetro.
- O código está aqui, com licença MIT.

## Desenvolvimento

Requer [uv](https://docs.astral.sh/uv/) e Python 3.12.

```bash
uv sync
uv run ruff check .
uv run pytest -q
uv run python -m fiscalapi_mcp   # sobe em http://localhost:8000/mcp (porta em PORT)
```

Os testes não chamam a API de verdade: as respostas são simuladas.

## Licença

MIT. Veja [LICENSE](LICENSE).
