from sqlalchemy import Column, ForeignKey, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchSource(Base):
    __tablename__ = "search_sources"

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    source_id = Column(String, nullable=False)
    selected = Column(String, default="true")

    search = relationship("Search", back_populates="search_sources")
