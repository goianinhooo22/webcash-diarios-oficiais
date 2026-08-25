class BaseApplicationError(Exception):
    """Erro base para o projeto."""


class SourceStructureChangedError(BaseApplicationError):
    """Indica que a estrutura da fonte mudou e a coleta precisa ser revisada."""


class SourceRangeTooLargeError(BaseApplicationError):
    """Indica que a fonte não permite cobrir o período sincronamente com segurança."""


class SearchExecutionError(BaseApplicationError):
    """Indica falha na execução da pesquisa."""
