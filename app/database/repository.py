from typing import Generic, TypeVar, Type, Optional, List, Any, Dict
from sqlalchemy.orm import Session
from sqlalchemy import select, update, delete
from app.database.session import Base

T = TypeVar("T", bound=Base)


class BaseRepository(Generic[T]):
    """Generic repository providing standard CRUD operations."""
    
    def __init__(self, model: Type[T], db: Session):
        self.model = model
        self.db = db

    def get_by_id(self, id_val: str) -> Optional[T]:
        return self.db.get(self.model, id_val)

    def get_all(self, limit: int = 100, offset: int = 0) -> List[T]:
        stmt = select(self.model).offset(offset).limit(limit)
        return list(self.db.scalars(stmt).all())

    def create(self, entity: T) -> T:
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def update(self, id_val: str, values: Dict[str, Any]) -> Optional[T]:
        stmt = update(self.model).where(self.model.id == id_val).values(**values)
        self.db.execute(stmt)
        self.db.commit()
        return self.get_by_id(id_val)

    def delete(self, id_val: str) -> bool:
        entity = self.get_by_id(id_val)
        if entity:
            self.db.delete(entity)
            self.db.commit()
            return True
        return False
