import random
import string
from typing import List, Optional, Tuple
import requests
from core.models import EmailMessage, TempAccount
from core.otp_extractor import OtpExtractor
from providers.base_provider import MailProvider


class MailTmProvider(MailProvider):
    name = "mail_tm"

    def __init__(self, base_url: str = "https://api.mail.tm", timeout: int = 8):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.extractor = OtpExtractor()

    def _generate_credentials(self, domain: str) -> Tuple[str, str]:
        rand_user = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
        rand_pass = "".join(random.choices(string.ascii_letters + string.digits, k=10))
        return f"user_{rand_user}@{domain}", f"Pass_{rand_pass}"

    def create_account(self) -> Optional[TempAccount]:
        try:
            domains_res = requests.get(f"{self.base_url}/domains", timeout=self.timeout)
            if domains_res.status_code != 200:
                return None

            members = domains_res.json().get("hydra:member", [])
            if not members:
                return None

            domain = members[0].get("domain")
            if not domain:
                return None

            email, password = self._generate_credentials(domain)
            acc_res = requests.post(
                f"{self.base_url}/accounts",
                json={"address": email, "password": password},
                timeout=self.timeout,
            )
            if acc_res.status_code != 201:
                return None

            token = self.authenticate(email, password)
            if not token:
                return None

            return TempAccount(email=email, password=password, token=token, provider=self.name)
        except Exception:
            return None

    def authenticate(self, email: str, password: str) -> Optional[str]:
        try:
            res = requests.post(
                f"{self.base_url}/token",
                json={"address": email, "password": password},
                timeout=self.timeout,
            )
            if res.status_code == 200:
                return res.json().get("token")
        except Exception:
            return None
        return None

    def list_messages(self, token: str) -> Tuple[int, List[dict]]:
        try:
            headers = {"Authorization": f"Bearer {token}"}
            res = requests.get(f"{self.base_url}/messages", headers=headers, timeout=self.timeout)
            if res.status_code == 200:
                return 200, res.json().get("hydra:member", [])
            return res.status_code, []
        except Exception:
            return 0, []

    def get_message(self, token: str, msg_id: str) -> Optional[EmailMessage]:
        try:
            headers = {"Authorization": f"Bearer {token}"}
            res = requests.get(f"{self.base_url}/messages/{msg_id}", headers=headers, timeout=self.timeout)
            if res.status_code != 200:
                return None

            data = res.json()
            sender = data.get("from", {}).get("address", "Məchul")
            subject = data.get("subject", "")
            raw_text = data.get("text") or ""
            html_list = data.get("html") or []
            html_content = "".join(html_list) if isinstance(html_list, list) else str(html_list)

            if not raw_text.strip() and html_content:
                raw_text = self.extractor.clean_html(html_content)

            code = self.extractor.analyze_message(subject, raw_text, html_content)
            links = self.extractor.extract_links(raw_text, html_content)

            return EmailMessage(
                msg_id=str(data.get("id", msg_id)),
                sender=sender,
                subject=subject,
                text=raw_text,
                html=html_content,
                code=code,
                links=links,
                received_at=str(data.get("createdAt", "")),
            )
        except Exception:
            return None
