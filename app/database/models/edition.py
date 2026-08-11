from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class Edition(Base):
    __tablename__ = "editions"
    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_editions_source_external"),)

    id = Column(String, primary_key=True)
    source_id = Column(String, ForeignKey("sources.id"), nullable=False)
    external_id = Column(String, nullable=False)
    edition_number = Column(String, nullable=False)
    publication_date = Column(DateTime, nullable=True)
    original_url = Column(String, nullable=True)
    file_url = Column(String, nullable=True)
    file_hash = Column(String, nullable=True)
    content_hash = Column(String, nullable=True)
    downloaded_at = Column(DateTime, nullable=True)
    indexed_at = Column(DateTime, nullable=True)
    processing_status = Column(String, default="PENDING")

    source = relationship("Source", back_populates="editions")
    publications = relationship("Publication", back_populates="edition")
