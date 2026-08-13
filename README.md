# WebCash — Pesquisa em Diários Oficiais

O WebCash é um aplicativo local para pesquisar nomes de servidores em Diários
Oficiais, localizar atos administrativos relevantes e guardar a evidência encontrada
para conferência.

Versão atual: **0.2 Beta Test**.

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

## Convênios disponíveis na Beta 0.2

- Prefeitura de Palmas;
- PreviPalmas;
- Estado do Tocantins — SECAD;
- Igeprev Tocantins;
- Prefeitura de Araguaína;
- IMPAR Araguaína;
- Prefeitura de Gurupi;
- GurupiPrev.

Os demais convênios serão adicionados gradualmente em versões futuras.

## Melhorias da versão 0.2

- progresso atualizado continuamente durante a pesquisa;
- botão para parar uma pesquisa em andamento;
- botão para excluir pesquisas e seus resultados;
- correção da falha ao realizar duas pesquisas iguais;
- processamento em segundo plano, sem travar a tela;
- arquitetura protegida para pesquisas simultâneas, sem uma falha bloquear as demais;
- interrupção isolada por pesquisa e encerramento garantido do trabalho em fila;
- banco local preparado para consultas e gravações concorrentes durante os downloads;
- avisos de atualização sem repetição contínua no canto da tela;
- preparação paralela e limitada de nomes e PDFs para listas grandes;
- reaproveitamento local do texto de edições já processadas;
- progresso detalhado por nome e edição, com barra animada durante o trabalho;
- correção da identificação do nome do servidor nos cartões de resultado;
- proteção contra cabeçalhos como `NOME` ao colar ou importar listas;
- tratamento de pesquisas que estavam em andamento quando o aplicativo foi fechado;
- retomada segura por nome e convênio, preservando resultados e revisões já salvos;
- recortes de tabelas centrados no servidor pesquisado, incluindo cargo, ato e período;
- ampliação e refinamento das palavras-chave e das regras de contexto;
- maior precisão na identificação de atos do GurupiPrev;
- distinção mais segura entre atos funcionais e atos previdenciários.

As notas completas estão em [`docs/releases/v0.2.0-beta.md`](docs/releases/v0.2.0-beta.md).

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

A versão 0.2 continua sendo uma versão Beta para testes. O foco atual é tornar a
pesquisa mais confiável e o aplicativo mais fácil de usar, mantendo as versões já
publicadas no GitHub para histórico e retorno seguro.
