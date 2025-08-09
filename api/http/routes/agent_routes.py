from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

from infrastructure.dependencies.use_cases.auth_use_cases import (
    get_current_user_from_request_use_case,
)
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.db.repositories.agent_repository import BeanieAgentRepository
from application.use_cases.agent.send_agent_message_use_case import SendAgentMessageUseCase
from application.use_cases.agent.list_sessions_use_case import ListAgentSessionsUseCase
from application.use_cases.agent.list_messages_use_case import ListAgentMessagesUseCase
from application.use_cases.agent.delete_session_use_case import DeleteAgentSessionUseCase
from application.use_cases.agent.clear_session_use_case import ClearAgentSessionUseCase


class SendMessageRequest(BaseModel):
    content: str = Field(..., description="User message content")
    session_id: Optional[str] = Field(None, description="Existing session id or omitted for new")
    file_ids: List[str] = Field(default_factory=list)


router = APIRouter(prefix="/agent", tags=["agent"])


# Simple singleton-ish repository instance (could use dependency injection module)
_repo = BeanieAgentRepository()


@router.post("/message")
async def send_message(
    payload: SendMessageRequest,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = SendAgentMessageUseCase(_repo)
    try:
        result = await use_case.execute(
            user_id=user_id,
            content=payload.content,
            session_id=payload.session_id,
            file_ids=payload.file_ids,
        )
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions")
async def list_sessions(
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ListAgentSessionsUseCase(_repo)
    return await use_case.execute(user_id=user_id)


@router.get("/sessions/{session_id}/messages")
async def list_messages(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ListAgentMessagesUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = DeleteAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)


@router.post("/sessions/{session_id}/clear")
async def clear_session(
    session_id: str,
    current_user: UserBaseResponseDTO = Depends(
        get_current_user_from_request_use_case
    ),
):
    user_id = current_user.user_id
    use_case = ClearAgentSessionUseCase(_repo)
    return await use_case.execute(user_id=user_id, session_id=session_id)
