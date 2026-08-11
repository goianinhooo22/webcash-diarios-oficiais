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
