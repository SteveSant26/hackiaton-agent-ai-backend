import asyncio
from typing import List, Optional
import datetime
from application.use_cases.agent.send_agent_message_use_case import SendAgentMessageUseCase
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository

class FakeRepo(IAgentRepository):
    def __init__(self):
        self.sessions = {}
        self.messages = []
    async def get_or_create_session(self, user_id: str, session_id: str) -> AgentSessionEntity:  # type: ignore[override]
        if session_id not in self.sessions:
            self.sessions[session_id] = AgentSessionEntity(session_id=session_id, user_id=user_id, persona='', summary='')
        return self.sessions[session_id]
    async def add_message(self, entity: AgentMessageEntity) -> AgentMessageEntity:
        entity.message_id = f"m{len(self.messages)+1}"
        self.messages.append(entity)
        return entity
    async def list_messages(self, user_id: str, session_id: str, limit: int) -> List[AgentMessageEntity]:  # type: ignore[override]
        msgs = [m for m in self.messages if m.session_id == session_id and m.user_id == user_id]
        return msgs[-limit:]

async def run_flow():
    repo = FakeRepo()
    uc = SendAgentMessageUseCase(repo, openai_model='gpt-4o-mini')
    # Desactivar LLM real para test: parchear ChatOpenAI attribute to None
    from application.use_cases.agent import send_agent_message_use_case as mod
    mod.ChatOpenAI = None
    result = await uc.execute(user_id='u1', content='Hola prueba', session_id=None, file_ids=None)
    assert 'session_id' in result

def test_basic_flow():
    asyncio.run(run_flow())
