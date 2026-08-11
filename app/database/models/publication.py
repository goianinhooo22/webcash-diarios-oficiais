from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class Publication(Base):
    __tablename__ = "publications"

    id = Column(String, primary_key=True)
    edition_id = Column(String, ForeignKey("editions.id"), nullable=False)
    agency = Column(String, nullable=True)
    title = Column(String, nullable=True)
    publication_type = Column(String, nullable=True)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    raw_text = Column(String, nullable=True)
    normalized_text = Column(String, nullable=True)
    original_url = Column(String, nullable=True)

    edition = relationship("Edition", back_populates="publications")
