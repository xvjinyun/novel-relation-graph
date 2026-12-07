from __future__ import annotations

import hashlib
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import jieba
import jieba.posseg as pseg

DEFAULT_USER_DICT = Path(__file__).resolve().parent / "resources" / "user_dict.txt"

_load_lock = threading.Lock()
_default_dict_loaded = False


@dataclass(frozen=True)
class Token:
    word: str
    flag: str


class TokenizerBackend(Protocol):
    def cut(self, text: str) -> list[str]: ...

    def pos_tag(self, text: str) -> list[Token]: ...


def _load_default_user_dict() -> None:
    global _default_dict_loaded
    with _load_lock:
        if _default_dict_loaded:
            return
        if DEFAULT_USER_DICT.exists():
            jieba.load_userdict(str(DEFAULT_USER_DICT))
        _default_dict_loaded = True


class JiebaBackend:
    def __init__(self, user_dict: str | Path | None = None) -> None:
        self._user_dict = Path(user_dict) if user_dict else None
        self._loaded = False
        self._lock = threading.Lock()

    def _ensure_ready(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            _load_default_user_dict()
            if self._user_dict is not None and self._user_dict.exists():
                jieba.load_userdict(str(self._user_dict))
            self._loaded = True

    def cut(self, text: str) -> list[str]:
        self._ensure_ready()
        return [word for word in jieba.cut(text) if word.strip()]

    def pos_tag(self, text: str) -> list[Token]:
        self._ensure_ready()
        return [Token(pair.word, pair.flag) for pair in pseg.cut(text) if pair.word.strip()]


class Tokenizer:
    def __init__(self, backend: TokenizerBackend | None = None, cache_size: int = 2048) -> None:
        self._backend = backend or JiebaBackend()
        self._cache: OrderedDict[str, tuple[Token, ...]] = OrderedDict()
        self._cache_size = max(1, cache_size)
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    @staticmethod
    def _cache_key(text: str) -> str:
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def pos_tag(self, text: str) -> list[Token]:
        if not text or not text.strip():
            return []
        key = self._cache_key(text)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                self._hits += 1
                return list(cached)
        tokens = tuple(self._backend.pos_tag(text))
        with self._lock:
            self._cache[key] = tokens
            self._cache.move_to_end(key)
            if len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)
            self._misses += 1
        return list(tokens)

    def cut(self, text: str) -> list[str]:
        return [token.word for token in self.pos_tag(text)]

    def pos_tag_batch(self, paragraphs: list[str]) -> list[list[Token]]:
        return [self.pos_tag(paragraph) for paragraph in paragraphs]

    def cut_batch(self, paragraphs: list[str]) -> list[list[str]]:
        return [self.cut(paragraph) for paragraph in paragraphs]

    def process_chapter(self, text: str) -> list[list[Token]]:
        return self.pos_tag_batch(split_paragraphs(text))

    def cache_info(self) -> dict[str, int]:
        with self._lock:
            return {"hits": self._hits, "misses": self._misses, "size": len(self._cache)}

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0


def split_paragraphs(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    return [chunk.strip() for chunk in re.split(r"\n\s*\n|\n", text) if chunk.strip()]
