# WebCash — Pesquisa Inteligente em Diários Oficiais

Aplicativo local em Python e FastAPI para pesquisar nomes em Diários Oficiais,
identificar atos administrativos relevantes e preservar a evidência oficial de
cada resultado.

Versão atual: **0.4.1 Beta**. Não exige login, senha ou serviço de IA para
funcionar. A interface, o processamento e o banco SQLite permanecem na máquina
do usuário.

## O que mudou na versão 0.4.1 Beta

- consulta exata interrompe variações de nome redundantes após encontrar candidatos;
- falhas de descoberta também são compartilhadas entre Prefeitura e Previdência;
- Cariri e Formoso processam o texto oficial retornado pela API NúcleoGov, sem
  baixar o Diário inteiro para cada ato;
- São José dos Campos reaproveita o conteúdo e a página retornados pela busca e
  só baixa PDF quando o índice não contém o nome completo;
- Ariquemes divide períodos longos em blocos aceitos pelo SIGPub, reutiliza o
  token da sessão e carrega os atos com concorrência limitada;
- Guaraí filtra o texto oficial antes do fallback para PDF e sinaliza cobertura
  histórica parcial quando documentos antigos exigem indexação em lote;
- Gurupi deixou de transferir o mesmo PDF durante a resolução e o download;
- períodos maiores que a capacidade síncrona de Araguaína e Gurupi retornam
  `INCOMPLETE_RANGE`, sem travar ou apresentar falso sucesso;
- erros em variações posteriores não descartam candidatos já encontrados;
- página do ato fornecida pela API é preservada na evidência e no relatório.

A versão mantém e aperfeiçoa a arquitetura introduzida na 0.4.0 Beta:

- Motor Central de Consultas com fluxo único para todas as fontes;
- configurações de fonte carregadas e validadas pelo `SourceConfigService`;
- estratégias reutilizáveis para GET, POST, JSON, HTML e PDF;
- comportamentos de plataforma para NúcleoGov, São José dos Campos, WordPress e
  SIGPub/AROM;
- adapters antigos preservados para compatibilidade e protocolos excepcionais;
- normalização única de edições e resultados;
- cache compartilhado entre Prefeitura e Previdência quando usam o mesmo Diário;
- suporte a conteúdo oficial em HTML ou PDF, com hash e evidência nos dois casos;
- diagnóstico de configuração e conexão por fonte;
- pesquisas processadas em segundo plano, com progresso visível na interface;
- proteção contra processamento duplicado e múltiplos envios do formulário;
- dez novos convênios, totalizando dezoito escopos pesquisáveis.

Princípio da arquitetura: **código para comportamentos; configuração para
diferenças entre fontes**.

## Convênios disponíveis

Os dezoito convênios são escopos lógicos. Eles utilizam nove fontes físicas e,
quando possível, compartilham a mesma consulta e a mesma edição oficial.

| Município ou estado | Folha ativa | Previdência | Fonte física | Comportamento |
| --- | --- | --- | --- | --- |
| Palmas | `PALMAS_PREF` | `PALMAS_PREV` | `PALMAS_DIARIO` | Genérico configurável |
| Estado do Tocantins | `TOCANTINS_SECAD` | `TOCANTINS_IGEPREV` | `TOCANTINS_DOE` | Genérico configurável |
| Araguaína | `ARAGUAINA_PREF` | `ARAGUAINA_PREV` | `ARAGUAINA_DIARIO` | API excepcional |
| Gurupi | `GURUPI_PREF` | `GURUPI_PREV` | `GURUPI_DIARIO` | Portal excepcional |
| Cariri do Tocantins | `CARIRI_PREF` | `CARIRI_PREV` | `CARIRI_DIARIO` | NúcleoGov |
| São José dos Campos | `SAO_JOSE_DOS_CAMPOS_PREF` | `SAO_JOSE_DOS_CAMPOS_PREV` | `SAO_JOSE_DOS_CAMPOS_DIARIO` | Portal SJC |
| Formoso do Araguaia | `FORMOSO_DO_ARAGUAIA_PREF` | `FORMOSO_DO_ARAGUAIA_PREV` | `FORMOSO_DO_ARAGUAIA_DIARIO` | NúcleoGov |
| Ariquemes | `ARIQUEMES_PREF` | `ARIQUEMES_PREV` | `ARIQUEMES_DIARIO` | SIGPub/AROM |
| Guaraí | `GUARAI_PREF` | `GUARAI_PREV` | `GUARAI_DIARIO` | WordPress oficial |

Na interface, esses escopos aparecem como:

- Palmas — Prefeitura e PREVIPALMAS;
- Estado do Tocantins — SECAD e IGEPREV;
- Araguaína — Prefeitura e Previdência;
- Gurupi — Prefeitura e Gurupi Prev;
- Cariri — Prefeitura e Previdência;
- São José dos Campos — Prefeitura e Previdência;
- Formoso do Araguaia — Prefeitura e Previdência;
- Ariquemes — Prefeitura e Previdência;
- Guaraí — Prefeitura e Previdência.

## Arquitetura do Motor Central

```text
Convênio selecionado
  -> registro do escopo lógico
    -> configuração da fonte física
      -> DynamicSearchEngine
        -> estratégia reutilizável ou adapter excepcional
          -> consulta ao portal oficial
            -> normalização do candidato
              -> texto HTML oficial ou PDF
                -> confirmação do nome e classificação
                  -> edição, resultado, evidência e hash
```

### `DynamicSearchEngine`

É o ponto único de execução das fontes. Ele oferece o mesmo contrato esperado
pelos serviços antigos e delega somente a parte específica de cada plataforma.
O motor monta a consulta, executa a estratégia adequada, normaliza metadados,
resolve o conteúdo oficial e fornece diagnóstico.

### `SourceConfigService`

Carrega a configuração versionada de cada fonte física e aceita substituições
persistidas no banco. A validação ocorre antes da consulta. A configuração contém
somente diferenças declarativas, como:

- URL base e endpoints;
- método HTTP, parâmetros e headers públicos;
- formatos de data;
- paginação, timeout e limite de páginas;
- parser HTML ou JSON;
- mapeamento de campos e URL de download;
- comportamento da plataforma e regras simples de normalização.

Credenciais e segredos não são armazenados no JSON de configuração.

### Estratégias e comportamentos reutilizáveis

| Comportamento | Uso |
| --- | --- |
| `generic` | GET/POST, HTML/JSON e download de PDF dirigidos por configuração |
| `nucleogov_api` | Cariri e Formoso do Araguaia |
| `sjc_portal` | Busca JSON, calendário e PDF de São José dos Campos |
| `wordpress_diary` | Posts oficiais e fallback para PDF em Guaraí |
| `sigpub_portal` | Sessão e token público do SIGPub/AROM em Ariquemes |
| `araguaina_api` | Encadeamento excepcional das APIs de Araguaína |
| `gurupi_portal` | Paginação, Livewire e redirects controlados de Gurupi |

Uma estratégia é compartilhada por todas as fontes da mesma plataforma. Um
adapter completo só permanece quando o portal exige um protocolo que não pode
ser representado com configuração simples.

### `SearchService`

O serviço de pesquisa conserva as regras de negócio que não devem virar
configuração:

- cache de descoberta por fonte física, nome e período;
- cache do conteúdo e parsing por edição;
- consulta única quando Prefeitura e Previdência compartilham o Diário;
- confirmação do nome no texto oficial;
- classificação do ato e filtro pelo tipo de convênio;
- diferenciação entre zero resultados e falha técnica;
- criação de evidência e hash SHA-256;
- consolidação idempotente de resultados.

Atos funcionais, como exoneração e desligamento, ficam no escopo da Prefeitura.
Aposentadoria e pensão ficam no escopo previdenciário. Assim, compartilhar uma
fonte física não mistura os resultados dos convênios.

### Persistência e compatibilidade

O fluxo existente de banco e repositórios foi reaproveitado. Continuam sendo
persistidos:

- pesquisas, pessoas e fontes selecionadas;
- fonte física e configuração;
- edição e publicação oficial;
- resultado classificado;
- evidência, trecho, página, URL e hash do arquivo ou HTML oficial.

O schema continua administrado pelo Alembic. Os adapters anteriores não foram
removidos e permanecem disponíveis para compatibilidade e comparação.

## Formatos oficiais processados

- APIs JSON com resultados e metadados estruturados;
- páginas HTML de pesquisa e atos individuais;
- conteúdo oficial incorporado em posts;
- PDFs textuais disponibilizados pelo portal;
- fallback de HTML para PDF quando o texto necessário não está no post.

Todos os candidatos são normalizados para o mesmo contrato: identificador da
edição, número, data de publicação, URL original e URL do conteúdo oficial.

## Progresso, diagnóstico e confiabilidade

A interface acompanha o processamento real e mostra:

- pesquisa pendente, em execução, concluída, parcial ou com falha;
- percentual de progresso;
- fontes concluídas e em execução;
- edições analisadas e resultados encontrados;
- falha individual de cada fonte sem transformar o erro em resultado vazio.

`ZERO_RESULTS` não é falha. Uma consulta executada normalmente pode terminar
como `COMPLETED` com zero ocorrências. Timeout, indisponibilidade, mudança na
estrutura do portal ou PDF sem texto são registrados separadamente e podem
produzir `PARTIAL` ou `FAILED`.

`INCOMPLETE_RANGE` indica que o período solicitado ultrapassa a cobertura que o
portal consegue oferecer com segurança em uma pesquisa síncrona. O sistema não
converte esse caso em zero resultados. Em Guaraí, atos com texto oficial ainda
são processados e a fonte termina como `PARTIAL`; em Araguaína e Gurupi, o
intervalo excessivo termina como `FAILED` antes de iniciar uma varredura inviável.

Diagnóstico disponível pela API:

```text
GET /api/sources/{source_id}/diagnostic
GET /api/sources/{source_id}/diagnostic?live=true
GET /api/sources/{source_id}/health
```

O primeiro endpoint valida a configuração. Com `live=true`, também executa uma
verificação segura de conexão com a fonte oficial.

## Interface e API

A interface permite informar nomes, período e convênios, acompanhar a pesquisa,
revisar ocorrências, abrir a publicação oficial e exportar relatório CSV.

Principais endpoints:

- `POST /api/searches`;
- `GET /api/searches`;
- `GET /api/searches/{search_id}`;
- `GET /api/searches/{search_id}/results`;
- `GET /api/searches/{search_id}/report.csv`;
- `GET /api/results/{result_id}`;
- `POST /api/results/{result_id}/review`;
- `GET /api/sources`;
- `GET /api/sources/coverage`.

Status de revisão aceitos:

- `PENDING_REVIEW`;
- `CONFIRMED`;
- `FALSE_POSITIVE`;
- `IGNORED`.

## Executar no Windows

1. Baixe e extraia todo o ZIP da release.
2. Certifique-se de que o computador possui Python 3.
3. Dê dois cliques em `iniciar_webcash.bat`.
4. Aguarde a preparação automática na primeira execução.
5. Use o aplicativo em `http://127.0.0.1:8000/`.

O inicializador localiza o Python, cria `.venv`, instala as dependências, copia
`.env.example` somente quando `.env` não existe, executa as migrations e inicia o
servidor sem modo de recarga. Para encerrar, pressione `Ctrl+C` na janela do
inicializador ou feche essa janela.

## Ambiente de desenvolvimento

### Instalação

```powershell
git fetch origin
git checkout agent/palmas-mvp-fixes
git pull
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Crie `.env` apenas se ainda não existir:

```powershell
Copy-Item .env.example .env
```

Prepare o banco e inicie a aplicação:

```powershell
python scripts/init_db.py
python scripts/manual_smoke_test.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Testes

Suíte automatizada:

```powershell
pytest -q
```

Validação ao vivo dos dez novos escopos, sem alterar o banco local:

```powershell
python scripts/validate_new_sources.py
```

Validação realizada para a release 0.4.1 Beta:

- 153 testes automatizados aprovados;
- 1 teste de integração opcional ignorado na suíte padrão;
- os dezoito escopos lógicos exercitados em nove fontes físicas, usando períodos
  focados e históricos;
- Palmas e Tocantins históricos concluídos com uma única consulta textual por fonte;
- Cariri histórico concluído em cerca de 1,5 s, com 1 requisição e nenhum PDF;
- Formoso histórico concluído em cerca de 2,1 s, com 1 requisição e nenhum PDF;
- São José histórico reduzido de 7 para 3 requisições;
- Ariquemes histórico reduzido de cerca de 103 s para 59 s, cobrindo 968 dias;
- Guaraí histórico concluído em cerca de 18 s com aviso de cobertura parcial;
- Araguaína e Gurupi históricos recusados imediatamente como `INCOMPLETE_RANGE`,
  em vez de timeout ou falso zero;
- pesquisa real pela interface acompanhada de 0% a 100%;
- inicializador Windows validado diretamente a partir do ZIP da release.

Essa validação é local e não significa aprovação do GitHub Actions. O histórico
do CI possui ocorrência de `startup_failure` externa à suíte executada.

## Segurança

- validação TLS permanece habilitada;
- não é utilizado `verify=False`;
- URLs de resposta e download passam por allowlist;
- redirects de fontes excepcionais são controlados;
- credenciais não são expostas pelo diagnóstico;
- `.env` local não é substituído pelo inicializador;
- o servidor escuta apenas em `127.0.0.1` por padrão.

## Estrutura do projeto

```text
app/
  adapters/          adapters existentes e registro dos escopos
  api/               rotas FastAPI
  core/              ambiente, segurança, TLS e exceções
  database/          modelos, sessão e repositórios
  parsers/           extração de HTML, PDF e texto
  search_engine/     motor, configurações e estratégias de portal
  services/          pesquisa, classificação, cobertura e evidências
alembic/              migrations do banco
docs/                 arquitetura, auditoria e notas da release
frontend/             interface local
scripts/              inicialização, diagnóstico e validação ao vivo
tests/                testes unitários e de integração
```

Arquivos centrais da nova arquitetura:

- `app/search_engine/engine.py` — Motor Central;
- `app/search_engine/source_config_service.py` — catálogo e configurações;
- `app/search_engine/strategies.py` — estratégias genéricas;
- `app/search_engine/portals.py` — comportamentos reutilizáveis de plataforma;
- `app/adapters/registry.py` — fontes físicas e escopos lógicos;
- `app/services/candidate_discovery.py` — descoberta centralizada;
- `app/services/search_service.py` — cache, classificação e persistência.

## Como adicionar uma nova fonte

1. Identifique se o portal usa uma plataforma já suportada.
2. Cadastre a fonte física no `SourceConfigService`.
3. Registre os escopos lógicos no `registry.py`.
4. Adicione os domínios oficiais à allowlist.
5. Reutilize uma estratégia existente sempre que possível.
6. Crie comportamento excepcional somente quando o protocolo exigir.
7. Adicione testes de configuração, parsing, descoberta e escopo.
8. Valide um caso positivo e um caso sem ocorrência no portal real.

Mais detalhes:

- `docs/ARCHITECTURE.md`;
- `docs/DYNAMIC_SEARCH_ENGINE_PLAN.md`;
- `docs/SOURCE_AUDIT.md`;
- `docs/releases/v0.4.1-beta.md`;
- `docs/releases/v0.4.0-beta.md`;
- `GUIA_RAPIDO.md`.
