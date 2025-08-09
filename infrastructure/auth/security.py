from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from domain.exceptions.auth import AuthenticationError


class CustomHTTPBearer(HTTPBearer):
    async def __call__(self, request: Request) -> HTTPAuthorizationCredentials:
        try:
            credentials = await super().__call__(request)
        except HTTPException as exc:
            raise AuthenticationError("Not authenticated") from exc

        if credentials is None:
            raise AuthenticationError("Not authenticated")
        return credentials
