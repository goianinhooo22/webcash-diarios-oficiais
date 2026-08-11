from sqlalchemy import Column, ForeignKey, String
from sqlalchemy.orm import relationship

from app.database.models.base import Base


class SearchPerson(Base):
    __tablename__ = "search_people"

    id = Column(String, primary_key=True)
    search_id = Column(String, ForeignKey("searches.id"), nullable=False)
    name = Column(String, nullable=False)
    normalized_name = Column(String, nullable=False)
    optional_registration = Column(String, nullable=True)

    search = relationship("Search", back_populates="persons")
