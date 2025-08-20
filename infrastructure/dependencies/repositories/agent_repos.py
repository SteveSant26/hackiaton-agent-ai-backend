
from domain.repositories.agent_repository import IAgentRepository
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository

_repo_instance: IAgentRepository | None = None


def get_agent_repository() -> IAgentRepository:
    global _repo_instance
    if _repo_instance is None:
        _repo_instance = BeanieAgentRepository()
    return _repo_instance


__all__ = ["get_agent_repository"]
