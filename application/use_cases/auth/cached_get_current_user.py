import json
from typing import Any, Optional
from application.mixins import EntityToDTOMapper
from application.use_cases.base_use_case import BaseUseCase
from domain.exceptions import InvalidTokenError, UserNotFoundError
from domain.interfaces import ITokenProvider
from domain.repositories import IUserRepository
from dtos.response.user import UserBaseResponseDTO
from infrastructure.logging import log_execution, log_performance


class CachedGetCurrentUserUseCase(BaseUseCase[str, UserBaseResponseDTO]):
    """Versión optimizada con caché del caso de uso para obtener usuario actual"""

    def __init__(
        self,
        user_repo: IUserRepository,
        token_provider: ITokenProvider,
        user_mapper: EntityToDTOMapper,
        cache_service: Optional[Any] = None,  # Redis o servicio de caché
        cache_ttl: int = 300,  # 5 minutos
    ):
        super().__init__()
        self.user_repo = user_repo
        self.token_provider = token_provider
        self.mapper = user_mapper
        self.cache_service = cache_service
        self.cache_ttl = cache_ttl

    @log_execution(include_args=False, include_result=False, log_level="DEBUG")
    @log_performance(threshold_seconds=0.5)  # Reducido a 0.5s con caché
    async def execute(self, token: str) -> UserBaseResponseDTO:
        """
        Extrae y valida el usuario actual desde el token JWT con caché optimizado

        Args:
            token: Token JWT desde el header Authorization

        Returns:
            UserBaseResponseDTO: Usuario autenticado

        Raises:
            InvalidTokenError: Si el token es inválido
            UserNotFoundError: Si el usuario no existe
        """
        self.logger.debug("Authenticating user from token (cached version)")

        # Generar clave de caché basada en el token hash
        cache_key = f"user_auth:{hash(token) % 1000000}"

        # Intentar obtener del caché primero
        if self.cache_service:
            cached_user = await self._get_from_cache(cache_key)
            if cached_user:
                self.logger.debug("User found in cache")
                return cached_user

        # Decodificar token
        self.logger.debug("Decoding JWT token")
        payload = self.token_provider.decode_token(token)
        self.logger.debug("Token decoded successfully")

        user_id = payload.sub
        if user_id is None:
            self.logger.warning("Token validation failed - missing user_id in payload")
            raise InvalidTokenError("Missing user_id in token payload")

        self.logger.debug(f"Token validation successful for user_id: {user_id}")

        # Buscar usuario
        user = await self.user_repo.get_by_id(user_id)

        if user is None:
            self.logger.warning(
                f"Authentication failed - user not found for user_id: {user_id}"
            )
            raise UserNotFoundError(f"User with ID {user_id} not found")

        self.logger.info(f"User authenticated successfully: {user_id}")
        user_dto = self.mapper.entity_to_dto(user)

        # Guardar en caché
        if self.cache_service:
            await self._save_to_cache(cache_key, user_dto)

        return user_dto

    async def _get_from_cache(self, key: str) -> Optional[UserBaseResponseDTO]:
        """Obtener usuario del caché"""
        if not self.cache_service:
            return None
        try:
            cached_data = await self.cache_service.get(key)
            if cached_data:
                user_data = json.loads(cached_data)
                return UserBaseResponseDTO(**user_data)
        except Exception as e:
            self.logger.warning(f"Cache read error: {e}")
        return None

    async def _save_to_cache(self, key: str, user_dto: UserBaseResponseDTO) -> None:
        """Guardar usuario en caché"""
        if not self.cache_service:
            return None
        try:
            user_data = user_dto.model_dump()
            await self.cache_service.setex(
                key, self.cache_ttl, json.dumps(user_data)
            )
            self.logger.debug(f"User cached successfully: {key}")
        except Exception as e:
            self.logger.warning(f"Cache write error: {e}")
