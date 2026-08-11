class BaseApplicationError(Exception):
    """Erro base para o projeto."""


class SourceStructureChangedError(BaseApplicationError):
    """Indica que a estrutura da fonte mudou e a coleta precisa ser revisada."""


class SearchExecutionError(BaseApplicationError):
    """Indica falha na execução da pesquisa."""
