from sqlalchemy import Boolean, Column, DateTime, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class Source(Base):
    __tablename__ = "sources"

    id = Column(String, primary_key=True)
    code = Column(String, nullable=False, unique=True)
    name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    state = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    official_url = Column(String, nullable=False)
    adapter_name = Column(String, nullable=False)
    active = Column(Boolean, default=True)
    status = Column(String, default="ACTIVE")
    last_checked_at = Column(DateTime, nullable=True)

    editions = relationship("Edition", back_populates="source")
