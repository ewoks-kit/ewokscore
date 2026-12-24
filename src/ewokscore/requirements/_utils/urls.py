import re
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

_HTTP_CREDENTIALS = re.compile(r"(https?://)[^/\s?#]+@")
_SSH_PASSWORD = re.compile(r"(ssh://[^/\s:@]+):[^/\s]*@")


def remove_credentials(text: str) -> str:
    """Remove the credentials from all URLs in the text. The user of an SSH URL is
    kept."""
    text = _HTTP_CREDENTIALS.sub(r"\1", text)
    return _SSH_PASSWORD.sub(r"\1@", text)


def local_path(url: str) -> Optional[Path]:
    """Local path of a URL, or None when it is not local."""
    if url.startswith("file://"):
        return Path(url2pathname(urlparse(url).path))
    if url.startswith(".") or Path(url).is_absolute():
        return Path(url)
    return None
