from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.persistence_mapper import IPersistenceMapper
from domain.entities.user.user import UserEntity
from infrastructure.db.beanie_models.user_document import UserDocument
from beanie import PydanticObjectId


class UserPersistenceMapper(LoggingMixin, IPersistenceMapper[UserEntity, UserDocument]):
    """Mapper de persistencia: documento Mongo <-> UserEntity."""

    def to_entity(self, doc: UserDocument) -> UserEntity:
        return UserEntity(
            user_id=str(doc.id),
            email=doc.email,
            hashed_password=doc.hashed_password,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )

    def to_document(self, entity: UserEntity) -> UserDocument:
        doc = UserDocument(
            email=entity.email,
            hashed_password=entity.hashed_password,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )
        if entity.user_id:
            try:
                doc.id = PydanticObjectId(entity.user_id)  # type: ignore[attr-defined]
            except Exception:
                # if it's not a valid ObjectId, leave as None to force new insert
                pass
        return doc
