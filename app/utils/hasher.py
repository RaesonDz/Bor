"""
Hashing utilities for content deduplication
"""
import hashlib


def hash_content(content: str) -> str:
    """Generate SHA256 hash of content"""
    return hashlib.sha256(content.encode('utf-8')).hexdigest()
