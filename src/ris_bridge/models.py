"""Core data structures for ris-bridge."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal


class SourceDatabase(str, Enum):
    PUBMED = "pubmed"
    SCOPUS = "scopus"
    SCIELO = "scielo"
    LILACS = "lilacs"
    GENERIC = "generic"


@dataclass
class RisRecord:
    """Single bibliographic record represented as RIS tags."""

    record_type: str = "JOUR"
    tags: dict[str, list[str]] = field(default_factory=dict)
    source_db: SourceDatabase = SourceDatabase.GENERIC
    source_file: str = ""
    raw_index: int = 0

    def get_first(self, *tag_names: str, default: str = "") -> str:
        for tag in tag_names:
            for val in self.tags.get(tag, ()):
                cleaned = val.strip()
                if cleaned:
                    return cleaned
        return default

    def get_all(self, *tag_names: str) -> list[str]:
        result: list[str] = []
        for tag in tag_names:
            for val in self.tags.get(tag, ()):
                cleaned = val.strip()
                if cleaned:
                    result.append(cleaned)
        return result

    def set_single(self, tag: str, value: str) -> None:
        cleaned = value.strip()
        if cleaned:
            self.tags[tag] = [cleaned]
        else:
            self.tags.pop(tag, None)

    def add_unique(self, tag: str, value: str) -> None:
        cleaned = value.strip()
        if not cleaned:
            return
        existing = self.tags.setdefault(tag, [])
        if cleaned.lower() not in {v.lower() for v in existing}:
            existing.append(cleaned)

    def clone(self) -> RisRecord:
        return RisRecord(
            record_type=self.record_type,
            tags={k: list(v) for k, v in self.tags.items()},
            source_db=self.source_db,
            source_file=self.source_file,
            raw_index=self.raw_index,
        )


@dataclass
class DuplicateMatch:
    kept_source_db: str
    kept_source_file: str
    kept_title: str
    dropped_source_db: str
    dropped_source_file: str
    dropped_title: str
    match_reason: Literal["doi", "pmid", "title_year"]
    match_key: str


@dataclass
class SourceStats:
    source_db: str
    files: list[str] = field(default_factory=list)
    records_identified: int = 0
    duplicates_removed: int = 0
    records_retained: int = 0


@dataclass
class PrismaReport:
    total_identified: int
    total_duplicates_removed: int
    total_after_dedup: int
    by_source: dict[str, SourceStats] = field(default_factory=dict)
    duplicate_matches: list[DuplicateMatch] = field(default_factory=list)
    dedup_breakdown_by_reason: dict[str, int] = field(default_factory=dict)


@dataclass
class ZoteroConversionStats:
    total_records: int = 0
    relevant_count: int = 0
    irrelevant_count: int = 0
    unlabeled_count: int = 0
    prior_count: int = 0
    other_records: int = 0
    preserved_user_notes: int = 0
