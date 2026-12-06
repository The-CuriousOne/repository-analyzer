from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class FileRecord:
    name: str
    relative_path: str
    extension: str
    size_bytes: int
    modified_at: datetime

@dataclass
class DirectoryRecord:
    name: str
    relative_path: str
    is_dependency: bool = False
    contents_scanned: bool = False
    files: list[FileRecord] = field(default_factory=list)
    subdirectories: list[DirectoryRecord] = field(default_factory=list)

@dataclass
class RepositorySummary:
    total_files: int
    total_directories: int
    total_size_bytes: int
    file_type_counts: dict[str, int] = field(default_factory=dict)
    largest_files: list[FileRecord] = field(default_factory=list)
    recently_modified: list[FileRecord] = field(default_factory=list)
    inaccessible_paths: list[str] = field(default_factory=list)

@dataclass
class RepositoryReport:
    root_path: str
    generated_at: datetime
    root_directory: DirectoryRecord
    summary: RepositorySummary
    file_contents: list[FileContentRecord] = field(default_factory=list)

@dataclass
class FileContentRecord:
    relative_path: str
    content: str | None
    extraction_status: str
    encoding: str | None = None
    error_message: str | None = None