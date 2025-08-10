from enum import Enum


class ConversationRole(str, Enum):  # Simple string enum for roles
    USER = "user"
    AGENT = "agent"
