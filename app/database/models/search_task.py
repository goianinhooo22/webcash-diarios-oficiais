from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchTask(Base):
    __tablename__ = "search_tasks"
    __table_args__ = (
        UniqueConstraint(
            "search_id",
            "person_id",
            "source_id",
            name="uq_search_task_person_source",
        ),
        Index("ix_search_tasks_search_status", "search_id", "status"),
    )

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    person_id = Column(String, ForeignKey("search_people.id"), nullable=False)
    source_id = Column(String, ForeignKey("sources.id"), nullable=False)
    status = Column(String, default="PENDING", nullable=False)
    error_type = Column(String, nullable=True)
    error_message = Column(String, nullable=True)
    total_candidates = Column(Integer, default=0, nullable=False)
    processed_candidates = Column(Integer, default=0, nullable=False)
    processed_at = Column(DateTime, nullable=True)

    search = relationship("Search", back_populates="tasks")
    person = relationship("SearchPerson")
    source = relationship("Source")
