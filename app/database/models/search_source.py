from sqlalchemy import Boolean, Column, ForeignKey, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchSource(Base):
    __tablename__ = "search_sources"

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    source_id = Column(String, ForeignKey("sources.id"), nullable=False)
    selected = Column(Boolean, default=True, nullable=False)

    search = relationship("Search", back_populates="search_sources")
    source = relationship("Source", back_populates="search_sources")
