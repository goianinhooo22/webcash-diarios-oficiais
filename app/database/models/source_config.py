from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text

from app.database.models.base import Base


class SourceConfig(Base):
    __tablename__ = "source_configs"

    source_id = Column(String, ForeignKey("sources.id"), primary_key=True)
    enabled = Column(Boolean, default=True, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    transport = Column(String, nullable=False)
    parser = Column(String, nullable=False)
    behavior = Column(String, nullable=False, default="generic")
    base_url = Column(String, nullable=False)
    search_path = Column(String, nullable=False)
    list_path = Column(String, nullable=True)
    download_path_template = Column(String, nullable=False)
    download_base_url = Column(String, nullable=True)
    request_config = Column(JSON, nullable=False, default=dict)
    parser_config = Column(JSON, nullable=False, default=dict)
    normalization_config = Column(JSON, nullable=False, default=dict)
    last_validation_status = Column(String, nullable=True)
    last_validation_error = Column(Text, nullable=True)
    last_validated_at = Column(DateTime, nullable=True)
