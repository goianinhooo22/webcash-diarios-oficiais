# Sistema de Pesquisa Inteligente em Diários Oficiais

Sistema Python/FastAPI para pesquisar servidores em Diários Oficiais, preservar evidências e classificar atos administrativos relevantes.

Versão atual: **0.4.0 Beta**. O aplicativo é executado localmente e não exige login ou senha.

Esta versão introduz o Motor Central de Consultas configurável e mantém compatibilidade com os adapters existentes.

## Estrutura

- `app/`: FastAPI, serviços, adapters, banco, parsers e utilidades
- `alembic/`: migrations do banco
- `docs/`: arquitetura e auditoria das fontes
- `tests/`: testes unitários, integração e fixtures
- `scripts/`: diagnóstico, inicialização e testes locais

## Fontes disponíveis

Atualmente estão disponíveis dezoito escopos lógicos sobre nove Diários Oficiais:

- `PALMAS_PREF` e `PALMAS_PREV`;
- `TOCANTINS_SECAD` e `TOCANTINS_IGEPREV`;
- `ARAGUAINA_PREF` e `ARAGUAINA_PREV`;
- `GURUPI_PREF` e `GURUPI_PREV`;
- `CARIRI_PREF` e `CARIRI_PREV`;
- `SAO_JOSE_DOS_CAMPOS_PREF` e `SAO_JOSE_DOS_CAMPOS_PREV`;
- `FORMOSO_DO_ARAGUAIA_PREF` e `FORMOSO_DO_ARAGUAIA_PREV`;
- `ARIQUEMES_PREF` e `ARIQUEMES_PREV`;
- `GUARAI_PREF` e `GUARAI_PREV`.

O Motor Central consulta cada fonte, normaliza edições e atos e reaproveita o fluxo
existente de cache, confirmação do nome, classificação, hashes e evidências. Quando
Prefeitura e Previdência compartilham o mesmo Diário, a descoberta e o processamento
da edição acontecem uma única vez e o resultado é filtrado para o escopo correto.

## Executar localmente no Windows

### Inicialização automática para o usuário

No Windows, dê dois cliques em:

```text
iniciar_webcash.bat
```

Na primeira execução, o inicializador localiza o Python, cria o ambiente isolado,
baixa as dependências, prepara o banco e abre o aplicativo no navegador. Nas execuções
seguintes, as dependências só são atualizadas quando o arquivo `requirements.txt` mudar.

Para encerrar o aplicativo, pressione `Ctrl+C` na janela do inicializador ou feche essa janela.

### Inicialização manual para desenvolvimento

### 1. Entrar na branch de desenvolvimento

```powershell
git fetch origin
git checkout agent/palmas-mvp-fixes
git pull
```

### 2. Criar e ativar o ambiente virtual

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear a ativação por política de execução, abra um terminal com política adequada para a sessão ou utilize o Python do ambiente virtual diretamente.

### 3. Instalar as dependências

```powershell
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

### 4. Preparar o arquivo de ambiente

Se ainda não existir `.env`:

```powershell
Copy-Item .env.example .env
```

O padrão local utiliza SQLite em `diarios.db`.

### 5. Inicializar o banco

```powershell
python scripts/init_db.py
```

O schema é administrado pelo Alembic. O FastAPI não cria tabelas silenciosamente no startup.

#### Se aparecer aviso de banco antigo

Versões iniciais do projeto podiam criar `diarios.db` usando `create_all()` sem registrar migrations.

Se `scripts/init_db.py` informar que encontrou um banco legado e você não precisa preservar os dados de desenvolvimento:

```powershell
Remove-Item .\diarios.db
python scripts/init_db.py
```

Se houver algo importante nesse banco, faça backup antes de removê-lo.

### 6. Rodar o smoke test local

```powershell
python scripts/manual_smoke_test.py
```

O resultado esperado é terminar com:

```text
LOCAL_SMOKE_TEST: PASS
```

### 7. Rodar os testes unitários

```powershell
pytest -m "not integration" -q
```

### 8. Validar as novas fontes em portais reais (opcional)

Esse teste acessa os cinco portais oficiais e não altera o banco local:

```powershell
python scripts/validate_new_sources.py
```

### 9. Subir a API

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Health check:

```text
http://127.0.0.1:8000/api/health
```

Interface do aplicativo:

```text
http://127.0.0.1:8000/
```

A interface permite informar nomes, período e convênios, acompanhar a pesquisa,
consultar as evidências encontradas, revisar resultados e exportar o relatório em CSV.

Swagger para testes manuais:

```text
http://127.0.0.1:8000/docs
```

## Primeiro teste manual pela Swagger

Abra `POST /api/searches` e envie algo neste formato:

```json
{
  "names": ["NOME COMPLETO DO SERVIDOR"],
  "start_date": "2026-01-01",
  "end_date": "2026-08-11",
  "sources": ["PALMAS_PREF"]
}
```

A resposta da pesquisa informa:

- `status` geral;
- progresso;
- total de edições candidatas;
- total de resultados confirmados;
- estado de cada fonte;
- `error_type` e `error_message` quando houver falha técnica.

Depois consulte:

- `GET /api/searches/{search_id}`
- `GET /api/searches/{search_id}/results`
- `GET /api/results/{result_id}`
- `POST /api/results/{result_id}/review`

Status de revisão aceitos:

- `PENDING_REVIEW`
- `CONFIRMED`
- `FALSE_POSITIVE`
- `IGNORED`

## Regra de confiabilidade

`ZERO_RESULTS` não é a mesma coisa que falha da fonte.

Uma pesquisa sem ocorrências, mas processada normalmente, pode terminar como `COMPLETED` com `total_results = 0`.

Problemas como timeout, mudança da estrutura do portal, PDF sem texto extraível ou erro de conexão são registrados separadamente na fonte e podem levar a `PARTIAL` ou `FAILED`.

## IA

A integração com IA continua opcional e está desativada nesta fase. O MVP deve funcionar sem IA.

## Próximas etapas

Antes de adicionar outro município ou órgão:

1. cadastrar as diferenças simples em `SourceConfigService`;
2. reutilizar um comportamento de portal já suportado quando couber;
3. criar código excepcional somente quando o protocolo exigir estado ou token;
4. executar os testes locais e a validação ao vivo;
5. validar um caso com resultado real e um caso sem resultado.

Mais detalhes em `docs/SOURCE_AUDIT.md` e `docs/ARCHITECTURE.md`.
