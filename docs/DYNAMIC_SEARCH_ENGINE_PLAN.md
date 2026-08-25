# Plano incremental do Motor Central de Consultas

## Estado atual

O fluxo funcional existente e preservado é:

`SearchService -> registry -> adapter -> candidate_discovery -> PDFParser -> classificação -> SearchRepository`

O `SearchService` já possui decisões importantes que não devem virar configuração:

- cache de descoberta por fonte física, nome e período;
- cache de download e parsing por edição;
- confirmação do nome no texto oficial do PDF;
- separação entre fonte física e escopos lógicos PREF/PREV;
- classificação e filtro de categorias por convênio;
- persistência idempotente de fontes, edições, publicações, resultados e evidências;
- hashes e consolidação de resultados no repositório.

Os quatro adapters repetem, em graus diferentes, montagem de requisições HTTP,
timeout, headers, validação de resposta, conversão de datas, normalização e
diagnóstico. Palmas e Tocantins são consultas GET/HTML muito próximas. Araguaína
combina APIs JSON distintas para pesquisa e calendário. Gurupi possui paginação
HTML, Livewire e resolução controlada de redirects.

## Limite de responsabilidade

Princípio adotado: **código para comportamentos; configuração para diferenças
entre fontes**.

Configuração:

- URL base e endpoints;
- GET/POST e parâmetros de consulta/listagem;
- headers públicos, timeout e limite de páginas;
- parser HTML ou JSON e mapeamento de campos;
- formatos de data e padrões inequívocos de zero resultados;
- template da URL de download;
- regras simples de normalização.

Código reutilizável:

- execução HTTP segura com TLS verificado e allowlist já existente;
- estratégias GET/POST, HTML, JSON e PDF;
- validação antecipada da configuração;
- normalização para o contrato atual de edição;
- diagnóstico estruturado e teste de fonte;
- orquestração comum no `DynamicSearchEngine`.

Adapter excepcional:

- autenticação, sessão, captcha ou tokens dinâmicos;
- Livewire e outros protocolos com estado;
- múltiplas APIs cujo encadeamento possui regra de negócio;
- redirects ou descoberta de arquivo com validação específica;
- parsing que não pode ser expresso com seletores/mapeamentos simples.

## Entrega incremental concluída

1. Criar modelo e migração de configuração sem remover colunas ou adapters.
2. Adicionar `SourceConfigService`, validação e catálogo embutido como fallback
   seguro para instalações ainda não migradas.
3. Adicionar estratégias reutilizáveis e `DynamicSearchEngine`.
4. Migrar Palmas e Tocantins para o comportamento genérico configurável,
   mantendo os adapters anteriores disponíveis para testes de paridade.
5. Registrar Araguaína e Gurupi no mesmo motor, isolando somente os respectivos
   comportamentos excepcionais de API/calendário e Livewire/redirects.
6. Comparar automaticamente os resultados normalizados com os adapters legados.
7. Expor validação/diagnóstico por API sem aceitar credenciais na resposta.
8. Adicionar plataformas reutilizáveis NúcleoGov, SJC, WordPress e SIGPub.
9. Cadastrar cinco fontes físicas e dez novos escopos lógicos.
10. Validar descoberta, conteúdo oficial, classificação, cache e interface.

## Estado após a refatoração

Todas as fontes físicas são resolvidas por `SourceConfigService` e executadas por
`DynamicSearchEngine`. Palmas e Tocantins não precisam de comportamento de fonte
específico para consulta, parsing, normalização ou download. Araguaína e Gurupi
reutilizam o mesmo ciclo de vida, metadados e diagnóstico do motor, delegando
somente os protocolos que não podem ser descritos com configuração simples.

Cariri e Formoso compartilham o comportamento NúcleoGov. São José dos Campos,
Guaraí e Ariquemes usam estratégias de plataforma isoladas, sem duplicar o fluxo
de pesquisa, normalização, classificação ou persistência. O motor aceita tanto
texto oficial em HTML quanto PDF e gera evidência com hash nos dois caminhos.

Não fazem parte desta etapa: remoção dos adapters antigos, editor administrativo
de configurações, armazenamento de segredos em JSON ou alteração do pipeline de
classificação/persistência.
