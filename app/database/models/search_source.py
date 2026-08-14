from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchSource(Base):
    __tablename__ = "search_sources"

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    source_id = Column(String, ForeignKey("sources.id"), nullable=False)
    selected = Column(Boolean, default=True, nullable=False)
    status = Column(String, default="PENDING", nullable=False)
    error_type = Column(String, nullable=True)
    error_message = Column(String, nullable=True)
    verification_status = Column(String, nullable=True)
    verification_processed = Column(Integer, default=0, nullable=False)
    verification_total = Column(Integer, default=0, nullable=False)
    verification_message = Column(String, nullable=True)
    processed_at = Column(DateTime, nullable=True)

    search = relationship("Search", back_populates="search_sources")
    source = relationship("Source", back_populates="search_sources")
