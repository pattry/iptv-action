import xml.etree.ElementTree as ET


def parse_xml(content: str | bytes):
    """Parse XML while rejecting DTD/entity declarations used by expansion attacks."""
    raw = content.encode("utf-8", errors="ignore") if isinstance(content, str) else content
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("XML DTD/entity declarations are not allowed")
    return ET.fromstring(content)
