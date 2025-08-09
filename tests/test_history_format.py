from application.use_cases.agent.send_agent_message_use_case import SendAgentMessageUseCase
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository
import datetime, uuid
from typing import List

class DummyRepo(IAgentRepository):
    def __init__(self):
        self.sessions = {}
    async def get_or_create_session(self, user_id: str, session_id: str) -> AgentSessionEntity:  # type: ignore[override]
        if session_id not in self.sessions:
            self.sessions[session_id] = AgentSessionEntity(session_id=session_id, user_id=user_id, persona='', summary='')
        return self.sessions[session_id]
    async def add_message(self, entity: AgentMessageEntity) -> AgentMessageEntity:
        entity.message_id = uuid.uuid4().hex
        return entity
    async def list_messages(self, user_id: str, session_id: str, limit: int) -> List[AgentMessageEntity]:  # type: ignore[override]
        return []

def test_history_line():
    uc = SendAgentMessageUseCase(DummyRepo())
    msg = AgentMessageEntity(message_id=None, session_id='s', user_id='u', role='user', content='hola\nlinea2', created_at=datetime.datetime.now(datetime.timezone.utc), file_ids=[])
    line = uc._format_history_line(msg)
    assert 'user:' in line and 'linea2' in line
