import json
import os
from typing import List, Optional
from core.models import TempAccount


class AccountStorage:
    def __init__(self, file_path: str = "mails.json"):
        self.file_path = file_path
        self.last_active_email: Optional[str] = None

    def load_accounts(self) -> List[TempAccount]:
        if not os.path.exists(self.file_path):
            self.last_active_email = None
            return []
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.last_active_email = data.get("last_active")
            accounts: List[TempAccount] = []
            for item in data.get("accounts", []):
                if isinstance(item, dict) and item.get("email") and item.get("password"):
                    accounts.append(
                        TempAccount(
                            email=item["email"],
                            password=item["password"],
                            token=item.get("token"),
                            provider=item.get("provider", "mail_tm"),
                            label=item.get("label", ""),
                            favorite=bool(item.get("favorite", False)),
                        )
                    )
            return accounts
        except Exception:
            self.last_active_email = None
            return []

    def save_accounts(self, accounts: List[TempAccount], last_active_email: Optional[str]) -> None:
        self.last_active_email = last_active_email
        payload = {
            "last_active": last_active_email,
            "accounts": [
                {
                    "email": acc.email,
                    "password": acc.password,
                    "token": acc.token,
                    "provider": acc.provider,
                    "label": acc.label,
                    "favorite": acc.favorite,
                }
                for acc in accounts
            ],
        }
        tmp_path = f"{self.file_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
        os.replace(tmp_path, self.file_path)
