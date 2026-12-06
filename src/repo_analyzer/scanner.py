from .models import FileRecord, DirectoryRecord
from pathlib import Path
from datetime import datetime
from collections.abc import Iterator
from .report_paths import is_generated_report_file
import logging
import stat


logger = logging.getLogger(__name__)

EXCLUSION_LIST = {
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__"
}

def is_dependency(directory: Path) -> bool:
    return directory.name.casefold() in EXCLUSION_LIST

def record_inaccessible(root: Path, path: Path, inaccessible_paths: list[str], error: OSError) -> None:
    relative_path = path.relative_to(root).as_posix()

    if relative_path not in inaccessible_paths:
        inaccessible_paths.append(relative_path)

    logger.warning("Could not access %s: %s", relative_path, error)

def scan_directory(root:Path, directory:Path, inaccessible_paths: list[str]) -> DirectoryRecord:
    dependency = is_dependency(directory)

    dirRec = DirectoryRecord(
        name=directory.name,
        relative_path=directory.relative_to(root).as_posix(),
        is_dependency=dependency
    )

    if dependency:
        logger.debug("Skipping dependency directory: %s", dirRec.relative_path)
        return dirRec

    logger.debug("Scanning directory: %s", dirRec.relative_path or ".")

    try:
        for path in directory.iterdir():
            try:
                metadata = path.stat()

            except OSError as error:
                record_inaccessible(root, path, inaccessible_paths, error)
                continue

            if stat.S_ISDIR(metadata.st_mode):
                sub_dir = scan_directory(root, path, inaccessible_paths)

                dirRec.subdirectories.append(sub_dir)

            elif stat.S_ISREG(metadata.st_mode):
                if is_generated_report_file(root, path):
                    continue

                file_rec = FileRecord(
                    name=path.name,
                    relative_path=path.relative_to(root).as_posix(),
                    extension=path.suffix,
                    size_bytes=metadata.st_size,
                    modified_at=datetime.fromtimestamp(metadata.st_mtime)
                )

                dirRec.files.append(file_rec)
                logger.debug(
                    "Discovered file: %s | Size: %s bytes",
                    file_rec.relative_path,
                    file_rec.size_bytes,
                )

    except OSError as error:
        record_inaccessible(root, directory, inaccessible_paths, error)

    else:
        dirRec.contents_scanned = True

    return dirRec

def iter_files(root: Path, directory: Path, inaccessible_paths: list[str]) -> Iterator[Path]:
    if is_dependency(directory):
        logger.debug(
            "Skipping dependency directory during file iteration: %s",
            directory.relative_to(root).as_posix(),
        )
        return

    try:
        for path in directory.iterdir():

            try:
                metadata = path.stat()

            except OSError as error:
                record_inaccessible(root, path, inaccessible_paths, error)
                continue

            if stat.S_ISREG(metadata.st_mode):
                if is_generated_report_file(root, path):
                    continue
                
                logger.debug(
                    "Yielding file for content extraction: %s",
                    path.relative_to(root).as_posix(),
                )
                yield path

            elif stat.S_ISDIR(metadata.st_mode):
                yield from iter_files(root, path, inaccessible_paths)

    except OSError as error:
        record_inaccessible(root, directory, inaccessible_paths, error)

if __name__ == "__main__":
    root = Path(r"D:\Projects\Project Switch\AI_ML\AI Pre-requisites\repo_analyzer\sample_repository")

    inaccessible_paths = []

    root_directory = scan_directory(root, root, inaccessible_paths)

    print("\nRepository Heirarty")
    print("-"*50)

    print(root_directory)

    print("\nInaccessible Paths")
    print("-" * 50)

    print(inaccessible_paths)