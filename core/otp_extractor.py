import re
from typing import List, Optional
from urllib.parse import urlparse
import requests


class OtpExtractor:
    URL_PATTERN = re.compile(r"https?://[^\s\"'>]+")
    HREF_PATTERN = re.compile(r'href=["\'](https?://[^\s"\'>]+)["\']', re.IGNORECASE)
    STYLE_PATTERN = re.compile(r"<style[^\n]*?>.*?</style>", re.DOTALL | re.IGNORECASE)
    SCRIPT_PATTERN = re.compile(r"<script[^\n]*?>.*?</script>", re.DOTALL | re.IGNORECASE)
    TAG_PATTERN = re.compile(r"<[^>]+>")
    DIGIT_CODE_PATTERN = re.compile(r"\b\d{4,8}\b")
    ALNUM_CODE_PATTERN = re.compile(r"\b[A-Za-z0-9]{4,8}\b")
    SKIP_URL_KEYWORDS = ("unsubscribe", "cancel", "privacy", "terms", "optout")

    def clean_html(self, raw_html: str) -> str:
        if not raw_html:
            return ""
        clean = self.STYLE_PATTERN.sub("", raw_html)
        clean = self.SCRIPT_PATTERN.sub("", clean)
        clean = self.TAG_PATTERN.sub(" ", clean)
        return " ".join(clean.split())

    def extract_links(self, text_content: str, html_content: str) -> List[str]:
        href_links = self.HREF_PATTERN.findall(html_content or "")
        plain_links = self.URL_PATTERN.findall(text_content or "")
        return list(dict.fromkeys(href_links + plain_links))

    def extract_code_from_text(self, text: str) -> Optional[str]:
        if not text:
            return None
        without_urls = self.URL_PATTERN.sub("", text)
        digits = self.DIGIT_CODE_PATTERN.findall(without_urls)
        if digits:
            return digits[0]

        alphanumeric = self.ALNUM_CODE_PATTERN.findall(without_urls)
        for match in alphanumeric:
            if any(ch.isdigit() for ch in match) and any(ch.isalpha() for ch in match):
                return match
        return None

    def _is_safe_fetch_url(self, url: str) -> bool:
        try:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return False
            host = parsed.hostname or ""
            if host in ("localhost", "127.0.0.1", "::1"):
                return False
            lowered = url.lower()
            return not any(word in lowered for word in self.SKIP_URL_KEYWORDS)
        except Exception:
            return False

    def fetch_webpage_text(self, url: str) -> str:
        if not self._is_safe_fetch_url(url):
            return ""
        try:
            target = url
            if "pastebin.com/" in target and "/raw/" not in target:
                paste_id = target.rstrip("/").split("/")[-1]
                if paste_id:
                    target = f"https://pastebin.com/raw/{paste_id}"
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get(target, headers=headers, timeout=8, allow_redirects=True)
            if res.status_code == 200:
                return self.clean_html(res.text)
        except Exception:
            return ""
        return ""

    def analyze_message(self, subject: str, text_content: str, html_content: str) -> str:
        cleaned_html = self.clean_html(html_content)
        combined = f"{subject} {text_content} {cleaned_html}"
        code = self.extract_code_from_text(combined)
        if code:
            return code

        for link in self.extract_links(text_content, html_content):
            page_text = self.fetch_webpage_text(link)
            if page_text:
                page_code = self.extract_code_from_text(page_text)
                if page_code:
                    return page_code
        return "Kod tapılmadı"
