from abc import ABC, abstractmethod
from typing import List, Optional, Tuple
from core.models import EmailMessage, TempAccount


class MailProvider(ABC):
    name: str = "base"

    @abstractmethod
    def create_account(self) -> Optional[TempAccount]:
        raise NotImplementedError

    @abstractmethod
    def authenticate(self, email: str, password: str) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    def list_messages(self, token: str) -> Tuple[int, List[dict]]:
        raise NotImplementedError

    @abstractmethod
    def get_message(self, token: str, msg_id: str) -> Optional[EmailMessage]:
        raise NotImplementedError
