from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class Search(Base):
    __tablename__ = "searches"

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=True)
    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=True)
    search_type = Column(String, default="NAMED_PERSON", nullable=False)
    status = Column(String, default="PENDING")
    total_sources = Column(Integer, default=0)
    total_editions = Column(Integer, default=0)
    total_results = Column(Integer, default=0)
    progress_percentage = Column(Integer, default=0)

    persons = relationship("SearchPerson", back_populates="search")
    search_sources = relationship("SearchSource", back_populates="search")
    results = relationship("SearchResult", back_populates="search")
