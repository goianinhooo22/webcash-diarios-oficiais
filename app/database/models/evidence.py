from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(String, primary_key=True)
    result_id = Column(String, ForeignKey("search_results.id"), nullable=False)
    edition = Column(String, nullable=True)
    source = Column(String, nullable=True)
    page = Column(String, nullable=True)
    excerpt = Column(String, nullable=True)
    original_url = Column(String, nullable=True)
    file_hash = Column(String, nullable=True)
    captured_at = Column(DateTime, nullable=True)

    search_result = relationship("SearchResult", back_populates="evidence")
