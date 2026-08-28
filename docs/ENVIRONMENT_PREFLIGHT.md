# Diagnóstico, compatibilidade e atualização segura

O WebCash executa um diagnóstico permanente antes de liberar a API. A regra é
simples: primeiro descobrir e classificar o ambiente; somente depois aplicar
ações comprovadamente seguras.

## Fluxo de inicialização

```text
BOOT
  -> identificação do sistema e do Python
  -> inspeção do ambiente virtual e das dependências
  -> descoberta de instalações anteriores
  -> scanner de porta, processos, serviços, tarefas e containers
  -> comparação da configuração
  -> inspeção de integridade e schema do banco
  -> plano de migração da aplicação
  -> recovery point e migrations, quando necessários
  -> revalidação
  -> trava de instância única
  -> Motor Central de Consultas e API
```

O diagnóstico do sistema fica em `app/bootstrap/` e não é incorporado ao motor
de consultas. Assim, atualização da instalação e lógica de pesquisa continuam
com responsabilidades separadas.

## Componentes

- `PreflightService`: coordena descoberta, classificação, ação segura e
  revalidação;
- `SystemInspector`: contrato multiplataforma, com implementações para Windows,
  Linux e macOS;
- `ConflictScanner`: agrega verificações de porta e componentes ativos sem
  encerrar processos;
- `ConfigurationInspector`: compara configuração padrão e atual sem expor
  valores;
- `LegacyInstallationDiscovery`: procura instalações conhecidas pelo manifesto,
  por locais explicitamente informados e por pastas WebCash próximas;
- `MigrationManager`: planeja transições de versão; as mudanças de schema ficam
  centralizadas no Alembic;
- `DatabaseManager`: verifica integridade, revisions e estrutura, cria recovery
  point SQLite e valida novamente após a migration;
- `ManifestStore`: persiste o estado conhecido sem tratá-lo como única fonte de
  verdade;
- `RuntimeLock`: impede duas instâncias desta instalação de escreverem ao mesmo
  tempo.

## Classificações

Cada item recebe uma das classificações abaixo, separada do indicador de
bloqueio:

| Classificação | Significado |
| --- | --- |
| `COMPATIBLE` | atende exatamente ao estado esperado |
| `REUSABLE` | pode ser preservado sem transformação |
| `MIGRATION_REQUIRED` | requer preparação controlada |
| `OUTDATED` | antigo demais para reutilização direta comprovada |
| `CONFLICT` | diverge do estado seguro ou disputa um recurso |
| `UNKNOWN` | foi preservado, mas não pôde ser identificado com certeza |

Um aviso `UNKNOWN` não é automaticamente fatal. Corrupção de banco, migration
desconhecida, configuração inválida, downgrade e porta ocupada por outra versão
são bloqueios.

## Configuração e instalações anteriores

O arquivo `.env` atual nunca é sobrescrito. Quando ele não existe, o preflight:

1. reutiliza uma configuração de instalação anterior conhecida pelo manifesto
   ou escolhida explicitamente;
2. caso não exista configuração anterior, copia `.env.example`;
3. valida novamente a estrutura e o `DATABASE_URL`;
4. interrompe o fluxo se a configuração copiada for inválida.

Os valores das variáveis não aparecem nos relatórios. Somente nomes de chaves,
caminhos e erros estruturais são registrados.

O manifesto fica no diretório persistente do WebCash:

- Windows: `%LOCALAPPDATA%\WebCash\installation.json`;
- Linux: `$XDG_STATE_HOME/webcash/installation.json` ou
  `~/.local/state/webcash/installation.json`;
- macOS: `~/Library/Application Support/WebCash/installation.json`.

`WEBCASH_STATE_DIR` pode apontar outro local. O manifesto guarda versão da
aplicação, identificador da instalação, schema, versão de configuração, Python,
última inicialização, última migration, último backup e raízes anteriores.

## Banco e rollback

Para SQLite, o processo seguro é:

```text
descoberta -> PRAGMA quick_check -> schema/revision -> backup verificado
           -> Alembic -> nova inspeção -> manifesto atualizado
```

O backup é criado em `backups/` dentro do diretório persistente e usa o hash do
banco no nome. Isso torna a operação idempotente: o mesmo estado não gera
recovery points duplicados.

Um banco legado completo, mas sem a tabela do Alembic, pode receber a baseline
correspondente depois do backup. Schema parcial, revision desconhecida ou falha
de integridade bloqueiam a migration. O sistema não apaga, recria ou substitui
automaticamente um banco existente.

Bancos não-SQLite existentes exigem confirmação de backup externo antes de uma
migration automática.

## Comandos de suporte

Diagnóstico somente leitura:

```powershell
python -m app doctor
```

Relatório estruturado:

```powershell
python -m app doctor --json
```

Preparação segura usada pelo inicializador:

```powershell
python -m app preflight --apply-safe
```

Para adotar uma instalação específica quando mais de uma for encontrada:

```powershell
python -m app preflight --apply-safe --adopt-legacy "C:\caminho\WebCash-antigo"
```

O código de saída é `0` quando o ambiente está pronto, `10` quando a mesma
versão já está ativa e `2` quando há um bloqueio. O relatório sempre informa o
componente, a classificação, a razão e a ação manual esperada.

## Logs e limites de correção automática

Relatórios aplicados são anexados a `logs/preflight.log` dentro do diretório
persistente. Senhas do banco são ocultadas e valores de `.env` não são
registrados.

O preflight não encerra processos, não remove serviços, não exclui ambientes
virtuais, não apaga arquivos desconhecidos e não limpa dados persistentes. Ele
somente copia arquivos quando o destino não existe, cria recovery points,
executa migrations conhecidas e atualiza o manifesto após validação.

## Cobertura automatizada

Os testes em `tests/test_environment_preflight.py` cobrem máquina limpa, versão
anterior, versão muito antiga, banco legado com dados, configuração parcial,
porta ocupada, instância antiga, ambiente virtual incompatível, migration
desconhecida, atualização interrompida, execução repetida, arquivo desconhecido
e adoção de configuração/banco conhecidos.
