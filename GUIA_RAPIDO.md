# WebCash 0.4.5 Beta

Aplicativo local para pesquisar nomes em Diários Oficiais e apresentar ocorrências
relevantes com data, página, trecho e link da publicação original.

## Como iniciar no Windows

1. Extraia todo o conteúdo do arquivo ZIP para uma pasta.
2. Dê dois cliques em `iniciar_webcash.bat`.
3. Se o Python 3 não estiver instalado, aguarde o WebCash baixar, validar e
   instalar automaticamente a versão oficial para o usuário atual.
4. Na primeira execução, aguarde o download automático das dependências.
5. O inicializador diagnosticará versões anteriores, configuração, banco e
   conflitos antes de fazer qualquer migration.
6. O aplicativo abrirá no navegador em `http://127.0.0.1:8000/`.

Não é necessário login ou senha. O aplicativo e o banco de dados permanecem na
máquina do usuário.

A instalação automática não exige administrador. Ela usa primeiro o gerenciador
de pacotes do Windows e, quando ele não está disponível, baixa de `python.org`.
Nesse segundo caminho, o arquivo só é executado se o SHA-256 e a assinatura
digital oficial forem válidos.

## Encontrar aposentados de um mês

1. Em **O que deseja pesquisar?**, marque **Encontrar aposentados**.
2. Escolha o mês completo.
3. Selecione um único convênio específico.
4. Clique em **Pesquisar aposentados no mês**.
5. Aguarde o progresso chegar a 100% e revise os atos encontrados.

Esse modo retorna somente aposentadorias confirmadas no texto oficial. Ele não
mistura outros convênios nem exige que você informe previamente os nomes.

Para encerrar, pressione `Ctrl+C` na janela do inicializador ou feche essa janela.

Se a inicialização for bloqueada, nenhum banco será apagado. Na pasta extraída,
execute para obter o motivo completo:

```powershell
.\.venv\Scripts\python.exe -m app doctor
```

O WebCash preserva o `.env` existente e cria um recovery point antes de migrar
um banco SQLite com dados. Quando a mesma versão já está aberta, o inicializador
apenas reutiliza a instância existente.

## Convênios incluídos nesta Beta

- Palmas — Prefeitura e PREVIPALMAS
- Estado do Tocantins — SECAD e IGEPREV
- Araguaína — Prefeitura e Previdência
- Gurupi — Prefeitura e GURUPIPREV
- Cariri — Prefeitura e Previdência
- São José dos Campos — Prefeitura e Previdência
- Formoso do Araguaia — Prefeitura e Previdência
- Ariquemes — Prefeitura e Previdência
- Guaraí — Prefeitura e Previdência

## Observações da Beta

- É necessário acesso à internet para consultar as fontes oficiais.
- A primeira execução usa a internet para instalar o Python, quando necessário,
  e as dependências do aplicativo.
- Um resultado vazio não deve ser considerado conclusivo quando uma fonte indicar falha.
- `INCOMPLETE_RANGE` significa que o portal não cobriu todo o período; reduza o
  intervalo ou aguarde uma futura indexação em lote.
- Os resultados devem ser revisados antes da utilização do relatório.
