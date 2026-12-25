from __future__ import annotations

import os
from collections import defaultdict
from typing import Iterable, Mapping

import utils.constants as constants


RETAINED_ORIGINS = frozenset({"whitelist", "hls"})


def _clean_keyword(value: str) -> str:
    return value.partition("$")[0].strip()


class BlacklistRules:
    """Global URL keywords plus URL keywords restricted to a channel name."""

    def __init__(
        self,
        keywords: Iterable[str] = (),
        channel_keywords: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        self.keywords = tuple(dict.fromkeys(item for item in keywords if item))
        scoped = {}
        for channel, entries in (channel_keywords or {}).items():
            values = tuple(dict.fromkeys(item for item in entries if item))
            if values:
                scoped[str(channel).strip()] = values
        self.channel_keywords = scoped

    def __len__(self) -> int:
        return len(self.keywords) + sum(len(items) for items in self.channel_keywords.values())

    def __bool__(self) -> bool:
        return bool(self.keywords or self.channel_keywords)

    def is_channel_blocked(self, url: str | None, channel_name: str | None) -> bool:
        if not url or not channel_name:
            return False
        return any(keyword in url for keyword in self.channel_keywords.get(str(channel_name).strip(), ()))

    def is_blocked(self, url: str | None, channel_name: str | None = None) -> bool:
        if not url:
            return False
        return any(keyword in url for keyword in self.keywords) or self.is_channel_blocked(url, channel_name)


def load_blacklist_rules(path: str = constants.blacklist_path) -> BlacklistRules:
    """Load global keywords and ``channel,url-keyword`` rules from blacklist.txt."""
    from utils.tools import get_real_path, resource_path

    real_path = get_real_path(resource_path(path))
    if not os.path.exists(real_path):
        return BlacklistRules()

    keywords = []
    channel_keywords = defaultdict(list)
    with open(real_path, "r", encoding="utf-8-sig") as file:
        for raw in file:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            normalized = line.replace("，", ",", 1)
            if "," in normalized:
                channel, value = normalized.split(",", 1)
                channel = channel.strip()
                value = _clean_keyword(value)
                if channel and not channel.lower().startswith(("http://", "https://", "rtmp://", "rtsp://")):
                    if value:
                        channel_keywords[channel].append(value)
                    continue
                if not channel:
                    if value:
                        keywords.append(value)
                    continue
            keyword = _clean_keyword(line)
            if keyword:
                keywords.append(keyword)
    return BlacklistRules(keywords, channel_keywords)


def is_url_blacklisted(url: str | None, rules, channel_name: str | None = None) -> bool:
    if not url or not rules:
        return False
    checker = getattr(rules, "is_blocked", None)
    if callable(checker):
        return checker(url, channel_name)
    return any(keyword in url for keyword in rules)


def is_channel_url_blacklisted(url: str | None, rules, channel_name: str | None) -> bool:
    if not url or not rules:
        return False
    checker = getattr(rules, "is_channel_blocked", None)
    return bool(checker and checker(url, channel_name))


def filter_blacklisted_channel_data(data, rules):
    """Return a copy without blocked URLs, retaining whitelist/hls against global-only rules."""
    if not data or not rules:
        return data
    filtered = {}
    for category, channels in data.items():
        filtered_channels = {}
        for name, items in channels.items():
            kept = []
            for item in items or []:
                if not isinstance(item, dict):
                    kept.append(item)
                    continue
                url = item.get("url")
                if item.get("origin") in RETAINED_ORIGINS:
                    blocked = is_channel_url_blacklisted(url, rules, name)
                else:
                    blocked = is_url_blacklisted(url, rules, name)
                if not blocked:
                    kept.append(item)
            filtered_channels[name] = kept
        filtered[category] = filtered_channels
    return filtered
