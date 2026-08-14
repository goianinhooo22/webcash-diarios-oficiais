# WebCash — Pesquisa em Diários Oficiais

O WebCash é um aplicativo local para pesquisar nomes de servidores em Diários
Oficiais, localizar atos administrativos relevantes e guardar a evidência encontrada
para conferência.

Versão atual: **0.3.1 Beta Test**.

O aplicativo funciona no próprio computador, sem login e sem senha. Os dados das
pesquisas permanecem armazenados localmente.

## O que esta versão faz

- pesquisa um ou vários nomes no mesmo atendimento;
- permite escolher o período e os convênios que serão consultados;
- acompanha automaticamente o andamento de cada fonte;
- permite interromper e excluir pesquisas;
- permite retomar pesquisas interrompidas sem repetir etapas já concluídas;
- aceita repetir a mesma pesquisa sem conflito;
- permite executar até três pesquisas ao mesmo tempo, mantendo cada uma isolada;
- mostra o nome pesquisado e, quando necessário, o nome identificado no Diário;
- exibe órgão, tipo de ato, data, página, trecho e link da publicação oficial;
- permite revisar resultados e exportar relatório em CSV;
- mantém um histórico local das pesquisas realizadas;
- separa eventos funcionais de eventos previdenciários para reduzir falsos positivos.

## Convênios disponíveis na Beta 0.3.1

- Prefeitura de Palmas;
- PreviPalmas;
- Estado do Tocantins — SECAD;
- Igeprev Tocantins;
- Prefeitura de Araguaína;
- IMPAR Araguaína;
- Prefeitura de Gurupi;
- GurupiPrev.

Os demais convênios serão adicionados gradualmente em versões futuras.

## Melhorias da versão 0.3.1

- arquitetura do servidor local de pesquisa reformulada, sem alterar os sites oficiais;
- novo índice textual local e incremental para reaproveitar edições já processadas;
- SECAD e IGEPREV consultados na mesma base física do Diário Oficial, mantendo os resultados separados por convênio;
- análise limitada às páginas em que o nome realmente foi localizado;
- conexões com as fontes oficiais reaproveitadas para reduzir esperas de rede;
- downloads e leitura de PDFs distribuídos de forma segura entre tarefas diferentes;
- atualização automática da base local somente para edições ainda não indexadas;
- retorno automático à pesquisa oficial tradicional se o índice local ficar indisponível;
- porcentagem total contínua, inclusive quando a pesquisa passa de uma fonte para outra;
- aviso na interface mostrando quando a base local está disponível e quantas edições foram indexadas;
- seleção e exclusão de várias pesquisas ou de todo o histórico de uma vez;
- limpeza automática do histórico quando a versão do aplicativo muda, preservando a base indexada;
- conferência de óbitos no Diário Oficial preservada e vinculada ao servidor pesquisado;
- 178 testes automatizados aprovados, incluindo concorrência, interrupção e equivalência dos resultados.

No teste de referência com 161 nomes e 112 edições do IGEPREV, a pesquisa caiu de
aproximadamente 22 minutos e 53 segundos para cerca de 20 segundos depois que as
edições estavam indexadas. SECAD e IGEPREV juntos concluíram o mesmo período em
cerca de 43 segundos. O tempo pode variar conforme o computador, a internet e a
quantidade de edições novas.

A quantidade de edições indexadas mostrada no topo não é um limite de pesquisa.
Ela informa apenas quantas edições já foram preparadas neste computador para
consultas mais rápidas e aumenta automaticamente conforme novos períodos são usados.

As notas completas estão em [`docs/releases/v0.3.1-beta.md`](docs/releases/v0.3.1-beta.md).
As melhorias anteriores permanecem documentadas em
[`docs/releases/v0.3.0-beta.md`](docs/releases/v0.3.0-beta.md) e
[`docs/releases/v0.2.0-beta.md`](docs/releases/v0.2.0-beta.md).

## Como instalar no Windows

1. Baixe o arquivo ZIP na [página de versões do GitHub](https://github.com/goianinhooo22/webcash-diarios-oficiais/releases).
2. Extraia todo o conteúdo do ZIP para uma pasta.
3. Dê dois cliques em `iniciar_webcash.bat`.
4. Aguarde a preparação e a abertura automática do navegador.

Na primeira execução, o inicializador:

- localiza o Python 3 instalado;
- cria um ambiente isolado para o WebCash;
- baixa todas as dependências necessárias;
- prepara o banco de dados local;
- inicia o sistema em `http://127.0.0.1:8000/`.

Nas próximas execuções, as dependências só serão atualizadas quando necessário.
O computador precisa ter Python 3 e acesso à internet na primeira preparação.

Para encerrar o aplicativo, pressione `Ctrl+C` na janela do WebCash ou feche essa
janela.

## Como usar

1. Informe ou cole os nomes que deseja pesquisar.
2. Escolha a data inicial e a data final.
3. Marque os convênios desejados.
4. Inicie a pesquisa e acompanhe o progresso na própria tela.
5. Confira as evidências encontradas antes de confirmar ou rejeitar um resultado.
6. Exporte o relatório em CSV quando precisar compartilhar a análise.

O WebCash é uma ferramenta de apoio à pesquisa. Todo resultado deve ser conferido
na publicação oficial indicada no cartão de evidência.

## Para desenvolvimento

Requisitos: Python 3 e Git.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python scripts/init_db.py
pytest -m "not integration" -q
uvicorn app.main:app --reload
```

Documentação técnica:

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/DATABASE.md`](docs/DATABASE.md)
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- [`docs/SOURCE_AUDIT.md`](docs/SOURCE_AUDIT.md)

## Situação do projeto

A versão 0.3.1 continua sendo uma versão Beta para testes. O foco atual é tornar a
pesquisa mais confiável e o aplicativo mais fácil de usar, mantendo as versões já
publicadas no GitHub para histórico e retorno seguro.
