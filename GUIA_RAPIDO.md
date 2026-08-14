# WebCash 0.3.2 Beta Test

Aplicativo local para pesquisar nomes em Diários Oficiais e apresentar ocorrências
relevantes com data, página, trecho e link da publicação original.

## Pesquisas simultâneas

Você pode iniciar uma nova pesquisa enquanto outra continua. A versão 0.3.2 executa
até três pesquisas ao mesmo tempo e mantém as demais em uma fila segura. Cada
pesquisa pode ser acompanhada ou interrompida separadamente pelo histórico.

Em listas grandes, a porcentagem representa o andamento geral. A linha ao lado
da barra mostra o nome e a edição que estão sendo processados naquele momento.
Por isso, o percentual pode permanecer igual enquanto várias edições do mesmo
nome são analisadas; o movimento da barra indica que o trabalho continua ativo.

## Servidor local de pesquisa

A versão 0.3.2 utiliza o mecanismo otimizado do servidor local. O WebCash cria
um índice textual das edições oficiais já processadas e reutiliza essa base nas
consultas seguintes. Os sites e documentos oficiais continuam sendo a origem das
informações, e o sistema mantém a pesquisa tradicional como alternativa segura.

A primeira consulta a edições ainda não armazenadas pode demorar mais. Depois de
indexadas, essas edições podem ser consultadas novamente com muito mais rapidez.
A quantidade exibida no topo é apenas o tamanho atual dessa base e não limita o
período nem o total de edições que podem ser pesquisadas.

## Histórico de pesquisas

O histórico permite selecionar e excluir várias pesquisas ou apagar todas de uma
vez. Pesquisas em andamento devem ser interrompidas antes da exclusão.

Quando uma nova versão do WebCash é instalada sobre a pasta existente, o histórico
anterior é limpo automaticamente. A base de edições indexadas é preservada para que
o aplicativo não perca o ganho de velocidade.

## Como iniciar no Windows

1. Extraia todo o conteúdo do arquivo ZIP para uma pasta.
2. Dê dois cliques em `INICIAR WEBCASH.bat`.
3. Na primeira execução, aguarde o download automático de tudo que estiver faltando.
4. O sistema criará um atalho **WebCash** na Área de Trabalho e no menu Iniciar.
5. O aplicativo abrirá no navegador em `http://127.0.0.1:8000/`.

O computador não precisa ter Python instalado previamente. Depois da preparação,
clique com o botão direito no atalho **WebCash** para fixá-lo na barra de tarefas.

Não é necessário login ou senha. O aplicativo e o banco de dados permanecem na
máquina do usuário.

Para encerrar, pressione `Ctrl+C` na janela do inicializador ou feche essa janela.

## Pesquisas interrompidas

Se uma pesquisa for interrompida, abra-a pelo histórico e clique em **Retomar
pesquisa**. O WebCash preserva os resultados já salvos e executa novamente somente
as combinações de nome e convênio que não foram concluídas.

O botão também aparece quando uma fonte termina parcialmente ou com falha. Não é
necessário criar outra pesquisa igual.

## Convênios incluídos nesta Beta

- Palmas — Prefeitura e PREVIPALMAS
- Estado do Tocantins — SECAD e IGEPREV
- Araguaína — Prefeitura e Previdência
- Gurupi — Prefeitura e GURUPIPREV

## Observações da Beta

- É necessário acesso à internet para consultar as fontes oficiais.
- A primeira execução também usa a internet para instalar as dependências.
- Se o Python estiver ausente, o WebCash baixará e verificará o instalador oficial.
- Um resultado vazio não deve ser considerado conclusivo quando uma fonte indicar falha.
- Os resultados devem ser revisados antes da utilização do relatório.
