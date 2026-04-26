"""ニュース記事の canonical URL 変換と content_hash 計算。

infra の Repository と usecase の両方から参照するため domain 層に置く。
"""

import hashlib
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "utm_name",
        "utm_reader",
        "fbclid",
        "gclid",
        "msclkid",
        "ref",
        "_hsenc",
        "_hsmi",
    }
)


def canonical_url(raw_url: str) -> str:
    """トラッキングパラメータとフラグメントを除去した canonical URL を返す。"""
    parsed = urlparse(raw_url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    cleaned = {k: v for k, v in qs.items() if k.lower() not in _TRACKING_PARAMS}
    new_query = urlencode(cleaned, doseq=True)
    return urlunparse(parsed._replace(query=new_query, fragment=""))


def content_hash(title: str, canonical: str) -> str:
    """SHA-256(title|canonical_url) を hex 文字列で返す（64 文字）。"""
    raw = f"{title}|{canonical}"
    return hashlib.sha256(raw.encode()).hexdigest()
