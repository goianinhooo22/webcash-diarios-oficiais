# WebCash — Pesquisa Inteligente em Diários Oficiais

Aplicativo local em Python e FastAPI para pesquisar nomes em Diários Oficiais,
identificar atos administrativos relevantes e preservar a evidência oficial de
cada resultado.

Versão atual: **0.4.5 Beta**. Não exige login, senha ou serviço de IA para
funcionar. A interface, o processamento e o banco SQLite permanecem na máquina
do usuário.

## O que mudou na versão 0.4.5 Beta

- corrigido o pacote da 0.4.4 Beta que encerrava a inicialização quando o
  computador ainda não possuía Python 3;
- o inicializador agora procura instalações válidas pelo launcher do Python,
  `PATH`, registro do Windows e pastas de instalação por usuário ou por máquina;
- quando o Python não existe, o WebCash tenta instalá-lo automaticamente para o
  usuário atual, sem exigir permissões de administrador;
- a primeira opção usa o gerenciador oficial do Windows com instalação silenciosa
  e validação de pacote habilitada;
- se o gerenciador não estiver disponível, o instalador oficial de `python.org`
  é baixado por HTTPS e só é executado após conferir o SHA-256 fixado e a
  assinatura digital da Python Software Foundation;
- depois da instalação, o Python é localizado novamente antes de criar o
  ambiente isolado, baixar as dependências e executar o diagnóstico do WebCash;
- nenhum instalador desabilita a validação de segurança, altera o `.env`, apaga
  banco ou adiciona credenciais ao pacote;
- o fluxo sem Python possui autoteste próprio e também é validado dentro do ZIP
  final da versão.

## O que mudou na versão 0.4.4 Beta

- nova opção **Encontrar aposentados** na tela principal;
- a pesquisa exige a seleção de exatamente um convênio e um mês de calendário;
- o Motor Central consulta as formas usuais de aposentadoria no portal ou, nas
  fontes sem índice textual confiável, analisa as edições do mês;
- a confirmação é feita no conteúdo oficial em HTML ou PDF antes de salvar;
- somente atos de aposentadoria efetiva são retornados: menções genéricas,
  pedidos negados, revogações e cancelamentos são descartados;
- os nomes são extraídos dos próprios atos, normalizados e ligados às evidências,
  páginas, links e hashes já utilizados pelo sistema;
- todos os dezoito convênios podem ser escolhidos individualmente, inclusive os
  escopos de Prefeitura, sem misturar outro convênio na mesma execução;
- a pesquisa por nomes e todos os adapters antigos continuam compatíveis;
- nova migration preserva pesquisas anteriores e identifica o tipo de cada busca;
- histórico, progresso, resultados e CSV reconhecem o novo tipo de pesquisa.

### Correções preservadas da 0.4.3 Beta

- corrigido o vazamento de conexões SQLite durante as atualizações de progresso;
- todas as rotas de pesquisa, resultados, publicações e linha do tempo agora
  liberam sua sessão de banco ao terminar, inclusive em respostas de erro;
- o processamento em segundo plano também encerra seus recursos ao concluir ou
  falhar;
- o preflight executado pela API usa exatamente o mesmo banco configurado para
  o restante do aplicativo;
- teste de regressão simula 30 leituras consecutivas com um pool de apenas uma
  conexão e confirma que ela é devolvida após cada resposta;
- inicializador PowerShell força entrada e saída UTF-8 para evitar textos
  embaralhados no terminal do Windows.

### Diagnóstico e migração preservados da 0.4.2 Beta

- preflight permanente executado antes da API e do Motor Central;
- comando independente `python -m app doctor`, com relatório humano ou JSON;
- identificação de sistema, arquitetura, Python, ambiente virtual, dependências,
  portas, processos, serviços, tarefas e containers;
- descoberta e classificação de instalações anteriores;
- preservação e adoção segura de `.env` e banco de uma instalação conhecida;
- inspeção de integridade, schema e revisions antes de qualquer migration;
- recovery point SQLite validado antes de migrar banco com dados;
- manifesto persistente com versão, schema, configuração e último estado seguro;
- bloqueio de downgrade, migration desconhecida, banco divergente e porta ocupada;
- trava contra duas instâncias gravando simultaneamente;
- validação das nove configurações de fonte antes de liberar as consultas;
- 12 cenários obrigatórios de atualização e idempotência cobertos por testes.

Nenhum fluxo automático apaga banco, substitui `.env`, encerra processos ou
remove ambientes antigos. A correção automática é limitada a operações
reversíveis e validadas.

### Política de versões

Mudanças grandes recebem uma nova versão Beta e uma seção de alterações neste
README, além de notas próprias em `docs/releases/`. A linha atual evolui de
`0.4.0` até `0.4.9`; somente depois de `0.4.9` o projeto avança para `0.5.0`.

### Melhorias do Motor Central preservadas da 0.4.1 Beta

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

A inicialização agora também possui um preflight permanente: ele reconhece o
ambiente e instalações anteriores, preserva `.env` e dados, verifica conflitos,
cria recovery point antes de migrations e só então libera o Motor Central.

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

No modo mensal de aposentados, o fluxo central recebe somente `mês + convênio`,
descobre as publicações candidatas, extrai os nomes dos atos confirmados e grava
apenas resultados da categoria `RETIREMENT`. A escolha lógica do convênio é
mantida no resultado, mesmo quando Prefeitura e Previdência compartilham a mesma
fonte física.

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

## Atualização segura e diagnóstico do ambiente

Antes de iniciar a API, o aplicativo executa esta sequência:

```text
Sistema e Python -> dependências -> instalação anterior -> conflitos
  -> configuração -> banco e migrations -> revalidação -> API
```

Os itens são classificados como `COMPATIBLE`, `REUSABLE`,
`MIGRATION_REQUIRED`, `OUTDATED`, `CONFLICT` ou `UNKNOWN`. O diagnóstico não
encerra processos, não remove ambientes antigos e nunca apaga ou recria um banco
existente. Para SQLite, qualquer migration sobre dados existentes exige um
recovery point validado.

O `.env` atual é preservado. Em uma pasta nova, uma configuração e um banco de
instalação anterior conhecida podem ser copiados sem alterar a origem. O
manifesto persistente registra o último estado validado, mas o sistema sempre
confere novamente os arquivos e o banco reais.

Diagnóstico independente e somente leitura:

```powershell
python -m app doctor
python -m app doctor --json
```

O relatório identifica porta/processo, versão, Python, dependências,
configuração, instalações anteriores, banco, schema, migrations, serviços,
tarefas e containers disponíveis na plataforma. Consulte
`docs/ENVIRONMENT_PREFLIGHT.md` para o fluxo completo e os locais de logs e
backups.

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

A interface permite escolher entre pesquisar nomes conhecidos ou encontrar todos
os aposentados de um mês em um convênio específico. Nos dois modos é possível
acompanhar o progresso, revisar ocorrências, abrir a publicação oficial e exportar
relatório CSV.

Principais endpoints:

- `POST /api/searches`;
- `POST /api/searches/retirements`;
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

O inicializador localiza o Python, cria ou atualiza `.venv`, instala as
dependências e executa o preflight. Ele preserva a configuração existente,
reutiliza dados compatíveis, cria backup quando necessário, aplica migrations
conhecidas, valida o resultado e inicia o servidor sem modo de recarga. Para
encerrar, pressione `Ctrl+C` na janela do inicializador ou feche essa janela.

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
python -m app doctor
python -m app preflight --apply-safe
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

Validação realizada para a release 0.4.5 Beta:

- 185 testes automatizados aprovados, incluindo os cenários permanentes de atualização;
- 1 teste de integração opcional ignorado na suíte padrão;
- pesquisa mensal real em `PALMAS_PREV`, janeiro de 2026, concluída em 100%;
- 2 edições oficiais analisadas e 4 aposentados extraídos, todos com categoria
  `RETIREMENT`, página, trecho, link e evidência;
- fluxo visual validado desde a seleção de um único convênio até a exibição dos
  quatro resultados, com progresso intermediário e sem repetição da pesquisa;
- regressão de 30 leituras consecutivas com pool limitado a uma conexão, sem
  vazamento e com devolução da conexão após cada resposta;
- instância real da API iniciada sobre banco temporário migrado do zero;
- 41 leituras reais do progresso retornaram HTTP 200, sem erro de pool;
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
- pesquisa ao vivo da v0.4.3 Beta em Palmas concluída com 1 edição analisada,
  progresso em 100%, fonte `COMPLETED` e zero ocorrências para nome artificial;
- inicializador Windows validado diretamente a partir do ZIP da release;
- cenário sem Python simulado confirmou a chamada da instalação automática, a
  redescoberta do executável e a continuidade segura do fluxo;
- download real do instalador oficial validado sem instalação: HTTPS, SHA-256 e
  assinatura digital aprovados, com remoção do arquivo temporário ao terminar.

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
  bootstrap/         preflight, conflitos, compatibilidade e migrations seguras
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
- `app/services/retirement_act_extractor.py` — extração conservadora de aposentados;
- `app/services/search_service.py` — cache, classificação e persistência.

Arquivos centrais da inicialização segura:

- `app/bootstrap/preflight.py` — diagnóstico e revalidação central;
- `app/bootstrap/system.py` — inspeção multiplataforma;
- `app/bootstrap/conflicts.py` — scanner de conflitos;
- `app/bootstrap/migration.py` — transições entre versões;
- `app/bootstrap/database.py` — integridade, backup e Alembic;
- `app/bootstrap/manifest.py` — estado persistente da instalação;
- `app/__main__.py` — comandos `doctor` e `preflight`.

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
- `docs/ENVIRONMENT_PREFLIGHT.md`;
- `docs/releases/v0.4.5-beta.md`;
- `docs/releases/v0.4.4-beta.md`;
- `docs/releases/v0.4.3-beta.md`;
- `docs/releases/v0.4.2-beta.md`;
- `docs/DYNAMIC_SEARCH_ENGINE_PLAN.md`;
- `docs/SOURCE_AUDIT.md`;
- `docs/releases/v0.4.1-beta.md`;
- `docs/releases/v0.4.0-beta.md`;
- `GUIA_RAPIDO.md`.
