from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchResult(Base):
    __tablename__ = "search_results"

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    person_id = Column(String, ForeignKey("search_people.id"), nullable=False)
    source_id = Column(String, ForeignKey("sources.id"), nullable=False)
    edition_id = Column(String, ForeignKey("editions.id"), nullable=False)
    publication_id = Column(String, ForeignKey("publications.id"), nullable=True)
    original_name = Column(String, nullable=False)
    found_name = Column(String, nullable=True)
    normalized_found_name = Column(String, nullable=True)
    match_type = Column(String, default="FUZZY", nullable=False)
    similarity = Column(Float, nullable=True)
    category = Column(String, nullable=True)
    act_effect = Column(String, nullable=True)
    ai_category = Column(String, nullable=True)
    ai_confidence = Column(Float, nullable=True)
    publication_date = Column(DateTime, nullable=True)
    page = Column(String, nullable=True)
    excerpt = Column(String, nullable=True)
    original_url = Column(String, nullable=True)
    reviewed = Column(Boolean, default=False, nullable=False)
    review_status = Column(String, default="PENDING_REVIEW", nullable=False)
    created_at = Column(DateTime, nullable=True)

    search = relationship("Search", back_populates="results")
    person = relationship("SearchPerson")
    source = relationship("Source")
    edition = relationship("Edition")
    publication = relationship("Publication")
    evidence = relationship("Evidence", back_populates="search_result", cascade="all, delete-orphan")
