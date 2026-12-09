from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class TempAccount:
    email: str
    password: str
    token: Optional[str] = None
    provider: str = "mail_tm"
    label: str = ""
    favorite: bool = False


@dataclass
class EmailMessage:
    msg_id: str
    sender: str
    subject: str
    text: str
    html: str = ""
    code: str = "Kod tapılmadı"
    links: List[str] = field(default_factory=list)
    received_at: str = ""
    is_read: bool = False
