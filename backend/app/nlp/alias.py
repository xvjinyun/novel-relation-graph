from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from app.nlp.constants import SURNAMES


@dataclass(frozen=True)
class AliasEntry:
    main_name: str
    alias: str
    source: str = "manual"
    confirmed: bool = True


@dataclass(frozen=True)
class AliasCandidate:
    main_name: str
    alias: str
    confidence: float = 0.7
    source: str = "auto"


@dataclass(frozen=True)
class AliasConflict:
    alias: str
    kept_main: str
    rejected_main: str
    reason: str


class AliasNormalizer:
    def __init__(
        self,
        entries: Iterable[AliasEntry] | None = None,
        surnames: Iterable[str] | None = None,
    ) -> None:
        self._surnames = frozenset(surnames) if surnames is not None else SURNAMES
        self._alias_to_main: dict[str, str] = {}
        self._sources: dict[str, str] = {}
        self._confirmed: dict[str, bool] = {}
        self._main_to_aliases: dict[str, set[str]] = {}
        self._conflicts: list[AliasConflict] = []
        for entry in entries or []:
            self.add_alias(entry.main_name, entry.alias, entry.source, entry.confirmed)

    def add_alias(
        self,
        main_name: str,
        alias: str,
        source: str = "manual",
        confirmed: bool | None = None,
    ) -> None:
        main_name = main_name.strip()
        alias = alias.strip()
        if not main_name or not alias:
            raise ValueError("main_name 与 alias 不能为空")
        if confirmed is None:
            confirmed = source == "manual"
        self._main_to_aliases.setdefault(main_name, set())
        if alias == main_name:
            return

        existing = self._alias_to_main.get(alias)
        if existing is None:
            self._bind(alias, main_name, source, confirmed)
            return
        if existing == main_name:
            if source == "manual" and self._sources.get(alias) != "manual":
                self._sources[alias] = "manual"
            if source == "manual":
                self._confirmed[alias] = True
            return

        if source == "manual" and self._sources.get(alias) != "manual":
            self._unbind(alias, existing)
            self._bind(alias, main_name, source, confirmed)
            return

        self._conflicts.append(
            AliasConflict(
                alias=alias,
                kept_main=existing,
                rejected_main=main_name,
                reason="同一别名被多个主名占用",
            )
        )

    def _bind(self, alias: str, main_name: str, source: str, confirmed: bool) -> None:
        self._alias_to_main[alias] = main_name
        self._sources[alias] = source
        self._confirmed[alias] = confirmed
        self._main_to_aliases.setdefault(main_name, set()).add(alias)

    def _unbind(self, alias: str, main_name: str) -> None:
        aliases = self._main_to_aliases.get(main_name)
        if aliases is not None:
            aliases.discard(alias)

    def normalize(self, name: str) -> str:
        current = name
        visited: set[str] = set()
        while current not in visited:
            visited.add(current)
            target = self._alias_to_main.get(current)
            if target is None or target == current:
                break
            current = target
        return current

    def normalize_counts(self, counts: Mapping[str, int]) -> dict[str, int]:
        merged: Counter[str] = Counter()
        for name, count in counts.items():
            merged[self.normalize(name)] += count
        return dict(merged)

    def mine_candidates(self, names: Iterable[str]) -> list[AliasCandidate]:
        name_set = {name.strip() for name in names if name and len(name.strip()) >= 2}
        candidates: list[AliasCandidate] = []
        seen: set[tuple[str, str]] = set()
        for long_name in sorted(name_set):
            if len(long_name) < 3 or long_name[0] not in self._surnames:
                continue
            short = long_name[1:]
            if len(short) < 2 or short not in name_set:
                continue
            existing = self._alias_to_main.get(short)
            if existing is not None and existing != long_name:
                continue
            key = (long_name, short)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(AliasCandidate(long_name, short))
        return candidates

    def apply_candidates(
        self, candidates: Iterable[AliasCandidate], confirmed: bool = False
    ) -> None:
        for candidate in candidates:
            self.add_alias(candidate.main_name, candidate.alias, candidate.source, confirmed)

    def merge(self, main_name: str, aliases: Iterable[str]) -> None:
        for alias in aliases:
            self.add_alias(main_name, alias, source="manual", confirmed=True)

    def split(self, alias: str) -> str | None:
        main_name = self._alias_to_main.pop(alias, None)
        if main_name is None:
            return None
        self._unbind(alias, main_name)
        self._sources.pop(alias, None)
        self._confirmed.pop(alias, None)
        return main_name

    @property
    def conflicts(self) -> list[AliasConflict]:
        return list(self._conflicts)

    def entries(self) -> list[AliasEntry]:
        return [
            AliasEntry(
                main_name=main_name,
                alias=alias,
                source=self._sources.get(alias, "auto"),
                confirmed=self._confirmed.get(alias, False),
            )
            for alias, main_name in sorted(self._alias_to_main.items())
        ]

    def main_names(self) -> list[str]:
        return sorted(self._main_to_aliases)

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "entries": [asdict(entry) for entry in self.entries()],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def export_json(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_dict(cls, payload: Mapping) -> AliasNormalizer:
        entries = [
            AliasEntry(
                main_name=item["main_name"],
                alias=item["alias"],
                source=item.get("source", "auto"),
                confirmed=item.get("confirmed", False),
            )
            for item in payload.get("entries", [])
        ]
        return cls(entries)

    @classmethod
    def from_json(cls, payload: str) -> AliasNormalizer:
        return cls.from_dict(json.loads(payload))

    @classmethod
    def load_json_file(cls, path: str | Path) -> AliasNormalizer:
        return cls.from_json(Path(path).read_text(encoding="utf-8"))
