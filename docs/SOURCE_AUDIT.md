# SOURCE_AUDIT

## Palmas — Prefeitura de Palmas
- nome: Diário Oficial de Palmas
- entidade: Prefeitura de Palmas
- URL oficial: https://diariooficial.palmas.to.gov.br/
- tipo de portal: portal institucional com busca pública por texto, edição e datas
- existência de busca: sim
- existência de filtro por data: sim, via formulário público `resultado-pesquisa/`
- existência de filtro por palavra: sim, via parâmetro `texto`
- existência de API: não identificada nesta auditoria
- existência de PDF: sim, os diários são disponibilizados como PDF para download
- PDF contém texto ou imagem: depende da edição; o portal disponibiliza PDF com conteúdo textual, possivelmente com OCR não necessário para o MVP
- paginação: sim, a página de resultados possui paginação
- necessidade de JavaScript: baixa; o formulário de busca usa GET e a página de resultados é HTML estático
- necessidade de Playwright: não necessária para esta fase
- método escolhido: coleta via HTML público e download oficial do PDF
- limitações: a página de resultado não expõe necessariamente todos os metadados do conteúdo; o download é oficial e deve ser validado por edição
- data da última validação: 2026-08-11
- status: ACTIVE

### Estratégia implementada
- Usar a busca oficial do portal via `https://diariooficial.palmas.to.gov.br/resultado-pesquisa/`
- Passar `opcao`, `texto`/`dt_inicial`/`dt_final` conforme a pesquisa
- Extrair edições listadas na página de resultados
- Download oficial via `/download/diario/<id>/`

### Observações
- Não foi identificado endpoint API estruturado para esta fonte.
- A estratégia não usa navegador nem automação agressiva.

## Cariri do Tocantins — Prefeitura e Previdência

- URL oficial: https://dom.cariri.to.gov.br/
- plataforma: NúcleoGov;
- pesquisa: API pública JSON `/api/materias`, com texto, situação e paginação;
- edição: metadados JSON e PDF oficial em armazenamento público;
- método implementado: `nucleogov_api`, compartilhado com Formoso do Araguaia;
- caso real validado: MAYSA NOBRE ALVES, edição 113/2026, 09/07/2026;
- status: ACTIVE;
- última validação: 2026-08-25.

## Formoso do Araguaia — Prefeitura e Previdência

- URL oficial: https://diario.formosodoaraguaia.to.gov.br/
- plataforma: NúcleoGov;
- pesquisa: API pública JSON `/api/materias`;
- edição: metadados JSON e PDF oficial;
- método implementado: configuração da fonte sobre `nucleogov_api`;
- caso real validado: MATHEUS HENRIQUE DE SOUSA VIEIRA, edição 144/2026,
  24/08/2026;
- status: ACTIVE;
- última validação: 2026-08-25.

## São José dos Campos — Prefeitura e Previdência

- URL oficial: https://diariodomunicipio.sjc.sp.gov.br/
- pesquisa: endpoint JSON do portal, com termo, intervalo e paginação;
- edição: API de consulta por data e PDF em `/portal/edicoes/download/{id}`;
- método implementado: `sjc_portal`;
- caso real validado: MARIA BENEDITA DOS SANTOS, edição 3773, 24/08/2026,
  classificada como pensão no escopo previdenciário;
- status: ACTIVE;
- última validação: 2026-08-25.

## Guaraí — Prefeitura e Previdência

- URL oficial: https://guarai.to.gov.br/portal/
- plataforma: WordPress;
- pesquisa: API REST pública, categoria 90, termo, período e paginação;
- conteúdo: texto oficial incorporado ao post nas edições recentes e fallback para
  o PDF oficial quando o nome não está presente no HTML;
- método implementado: `wordpress_diary`;
- caso real validado: MARIA DE FATIMA COELHO NUNES, edição 2361, 24/08/2026;
- status: ACTIVE;
- última validação: 2026-08-25.

## Ariquemes — Prefeitura e Previdência

- URL oficial: https://www.diariomunicipal.com.br/arom/pesquisar
- plataforma: SIGPub/AROM;
- pesquisa: formulário público com sessão, token CSRF, entidade 1211, texto,
  período e paginação;
- conteúdo: ato individual oficial em HTML, evitando analisar publicações de
  outros municípios no PDF estadual completo;
- método implementado: `sigpub_portal`;
- caso real validado: MARIA DO CARMO SOUZA DE SALES MELO, edição 4289,
  03/08/2026;
- status: ACTIVE;
- última validação: 2026-08-25.

## Resultado da validação conjunta

Os cinco Diários localizaram e processaram a edição esperada. Os dez escopos
lógicos terminaram como `COMPLETED`. Os atos positivos usados na aceitação foram
salvos apenas no escopo compatível com sua categoria; atos sem evento funcional
relevante terminaram sem resultado, sem serem tratados como falha.
