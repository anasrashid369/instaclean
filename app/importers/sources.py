"""Read-only views over an export: a ZIP archive, an extracted folder or individual files.

ZIP archives are never extracted to disk. Members are read in memory, subject to size,
count and compression-ratio limits, so path-traversal and zip-bomb archives are harmless.
"""

from __future__ import annotations

import zipfile
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from app.core.errors import ExportImportError

RELEVANT_SUFFIXES = (".json", ".html", ".htm")
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_TOTAL_READ_BYTES = 512 * 1024 * 1024
MAX_ZIP_ENTRIES = 200_000
MAX_COMPRESSION_RATIO = 200
MAX_DIR_FILES = 200_000


class ExportSource(ABC):
    kind: str
    name: str

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self._bytes_read = 0

    @abstractmethod
    def list_files(self) -> list[str]:
        """Relative POSIX paths of candidate (JSON/HTML) files."""

    @abstractmethod
    def _read(self, name: str) -> bytes: ...

    def read(self, name: str) -> bytes:
        data = self._read(name)
        self._bytes_read += len(data)
        if self._bytes_read > MAX_TOTAL_READ_BYTES:
            raise ExportImportError("export exceeds the maximum readable size")
        return data

    def close(self) -> None:  # noqa: B027 - optional hook
        pass


def _is_safe_member(name: str) -> bool:
    if not name or name.startswith(("/", "\\")) or "\\" in name:
        return False
    p = PurePosixPath(name)
    if p.is_absolute() or any(part == ".." for part in p.parts):
        return False
    return not (len(p.parts) > 0 and ":" in p.parts[0])  # drive letters


class ZipExportSource(ExportSource):
    kind = "zip"

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.name = path.name
        try:
            self._zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as exc:
            raise ExportImportError(f"'{path.name}' is not a readable ZIP archive") from exc
        infos = self._zip.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            self._zip.close()
            raise ExportImportError("ZIP archive contains too many entries")
        self._infos: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            if info.is_dir() or not info.filename.lower().endswith(RELEVANT_SUFFIXES):
                continue
            if not _is_safe_member(info.filename):
                self.warnings.append(f"skipped unsafe archive path: {info.filename!r}")
                continue
            if info.flag_bits & 0x1:
                self.warnings.append(f"skipped encrypted member: {info.filename}")
                continue
            if info.file_size > MAX_MEMBER_BYTES:
                self.warnings.append(f"skipped oversized member: {info.filename}")
                continue
            if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                self.warnings.append(f"skipped suspicious compression ratio: {info.filename}")
                continue
            self._infos[info.filename] = info

    def list_files(self) -> list[str]:
        return sorted(self._infos)

    def _read(self, name: str) -> bytes:
        info = self._infos[name]
        with self._zip.open(info) as fh:
            data = fh.read(MAX_MEMBER_BYTES + 1)
        if len(data) > MAX_MEMBER_BYTES:  # header lied about size
            raise ExportImportError(f"archive member too large: {name}")
        return data

    def close(self) -> None:
        self._zip.close()


class DirectoryExportSource(ExportSource):
    kind = "directory"

    def __init__(self, root: Path) -> None:
        super().__init__()
        self.name = root.name
        self._root = root.resolve()
        self._files: dict[str, Path] = {}
        count = 0
        for p in self._root.rglob("*"):
            count += 1
            if count > MAX_DIR_FILES:
                raise ExportImportError("folder contains too many files")
            if p.is_symlink() or not p.is_file() or p.suffix.lower() not in RELEVANT_SUFFIXES:
                continue
            resolved = p.resolve()
            if not resolved.is_relative_to(self._root):
                continue
            if resolved.stat().st_size > MAX_MEMBER_BYTES:
                self.warnings.append(f"skipped oversized file: {p.name}")
                continue
            self._files[resolved.relative_to(self._root).as_posix()] = resolved

    def list_files(self) -> list[str]:
        return sorted(self._files)

    def _read(self, name: str) -> bytes:
        return self._files[name].read_bytes()


class FilesExportSource(ExportSource):
    kind = "files"

    def __init__(self, paths: Sequence[Path]) -> None:
        super().__init__()
        self.name = ", ".join(p.name for p in paths)[:255]
        self._files: dict[str, Path] = {}
        for p in paths:
            if not p.is_file():
                raise ExportImportError(f"file not found: {p.name}")
            if p.suffix.lower() not in RELEVANT_SUFFIXES:
                raise ExportImportError(f"unsupported file type: {p.name}")
            if p.stat().st_size > MAX_MEMBER_BYTES:
                raise ExportImportError(f"file too large: {p.name}")
            key = p.name
            i = 1
            while key in self._files:
                i += 1
                key = f"{i}/{p.name}"
            self._files[key] = p

    def list_files(self) -> list[str]:
        return list(self._files)

    def _read(self, name: str) -> bytes:
        return self._files[name].read_bytes()


def open_source(paths: Path | Sequence[Path]) -> ExportSource:
    if isinstance(paths, Path):
        paths = [paths]
    paths = list(paths)
    if not paths:
        raise ExportImportError("no file selected")
    if len(paths) == 1:
        p = paths[0]
        if p.is_dir():
            return DirectoryExportSource(p)
        if p.suffix.lower() == ".zip":
            return ZipExportSource(p)
        if not p.exists():
            raise ExportImportError(f"path not found: {p.name}")
    return FilesExportSource(paths)
