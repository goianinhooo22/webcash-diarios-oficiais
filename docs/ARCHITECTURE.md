# Arquitetura do Motor Central de Consultas

A arquitetura preserva a separação entre coleta, parsing, domínio, persistência,
API e interface, mas concentra o fluxo comum das fontes no Motor Central.

## Fundamentos

- `SourceConfigService` carrega e valida a definição da fonte física;
- `DynamicSearchEngine` expõe o contrato já esperado pelos serviços;
- estratégias de transporte e portal executam GET/POST, JSON, HTML e PDF;
- `SearchService` continua responsável por cache, classificação e persistência;
- `registry.py` separa o Diário físico dos escopos lógicos Prefeitura/Previdência;
- adapters antigos permanecem disponíveis para fontes excepcionais e compatibilidade.

## Fluxo de alto nível

1. O cliente cria uma pesquisa nominal via `POST /api/searches` ou uma pesquisa
   mensal de aposentados via `POST /api/searches/retirements`.
2. `SearchService` persiste a pesquisa e agrupa os escopos pela fonte física.
3. O registro resolve `DynamicSearchEngine` e a configuração validada da fonte.
4. A estratégia pesquisa o portal e devolve candidatos normalizados.
5. O serviço carrega o texto oficial em HTML ou baixa e extrai o PDF.
6. Nome, categoria e escopo são confirmados antes de salvar o resultado.
7. Edição, publicação, evidência e hash são persistidos pelo repositório.
8. A API e a interface exibem progresso e falhas por fonte.

## Pesquisa mensal de aposentados

Esse modo é uma especialização pequena do mesmo Motor Central, não um segundo
sistema de consulta:

1. recebe um mês `YYYY-MM` e exatamente um convênio lógico;
2. transforma o mês no intervalo completo, incluindo anos bissextos;
3. consulta variações de aposentadoria no índice da fonte ou lista as edições
   quando o portal exige inspeção local;
4. reutiliza o carregamento de HTML/PDF, cache de edição, parser e hash;
5. confirma que o trecho representa aposentadoria efetiva;
6. rejeita menção genérica, indeferimento, revogação, cancelamento ou suspensão;
7. extrai e normaliza o nome do aposentado do ato oficial;
8. persiste apenas `RETIREMENT`, mantendo o convênio escolhido no resultado.

O campo `search_type` diferencia `NAMED_PERSON` de `MONTHLY_RETIREMENT`. A
migration preenche as pesquisas antigas como `NAMED_PERSON`, preservando o
histórico existente.

```text
Convênio lógico
  -> Fonte física configurada
    -> DynamicSearchEngine
      -> Estratégia do portal
        -> Candidato normalizado
          -> HTML oficial ou PDF
            -> Classificação + evidência + resultado
```

## Comportamentos reutilizáveis

- `generic`: GET/POST e parsing HTML/JSON dirigidos por configuração;
- `nucleogov_api`: API JSON usada por Cariri e Formoso do Araguaia;
- `sjc_portal`: busca JSON e PDF do Diário de São José dos Campos;
- `wordpress_diary`: posts oficiais e fallback para PDF em Guaraí;
- `sigpub_portal`: sessão e token público do SIGPub/AROM em Ariquemes;
- `araguaina_api` e `gurupi_portal`: protocolos excepcionais já existentes.

As estratégias nunca desativam a validação TLS. URLs de resposta e download passam
pela allowlist e nenhuma credencial é armazenada na configuração pública.

## Fonte física e escopo lógico

Prefeitura e Previdência podem apontar para o mesmo Diário Oficial. O cache da
pesquisa usa a fonte física para impedir consulta, download e parsing duplicados.
Depois, `category_allowed_for_scope` mantém atos funcionais na Prefeitura e atos de
aposentadoria/pensão no escopo previdenciário.

## Extensibilidade

- Diferenças simples entram como configuração versionada em
  `app/search_engine/source_config_service.py`.
- Um comportamento reutilizável só é criado quando uma plataforma tem protocolo
  próprio; um adapter inteiro fica reservado para exceções reais.
- Fontes ativas podem ser habilitadas por `DIARY_SOURCE_CODES`.
- `GET /api/sources/{source_id}/diagnostic` valida a configuração; com `live=true`,
  também verifica a conexão pública.
