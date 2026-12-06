from __future__ import annotations

import codecs
import logging
import os

import pymupdf
from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

from .models import DirectoryRecord, FileContentRecord, FileRecord


logger = logging.getLogger(__name__)

DEFAULT_MAX_FILE_SIZE = 50 * 1024 * 1024

TEXT_EXTENSIONS = {
    ".py", ".pyi", ".java", ".js", ".jsx", ".ts", ".tsx",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs",
    ".rb", ".php", ".swift", ".kt", ".kts", ".scala",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".json", ".jsonl", ".xml", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".conf", ".properties",
    ".md", ".rst", ".txt", ".csv", ".tsv", ".sql",
    ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd",
    ".env", ".log", ".lock", ".ipynb"
}

DOCUMENT_EXTENSIONS = {
    ".pdf",
    ".docx"
}

SPECIAL_TEXT_FILENAMES = {
    "dockerfile",
    "makefile",
    "gnumakefile",
    ".gitignore",
    ".dockerignore",
    ".gitattributes",
    ".editorconfig",
    ".npmrc",
    ".nvmrc",
    ".python-version",
    ".gitmodules"
}

class FileTooLargeError(Exception):
    pass

class BinaryFileError(Exception):
    pass

def classify_file(path : Path) -> str:
    filename = path.name.casefold()
    extension = path.suffix.casefold()

    if filename in SPECIAL_TEXT_FILENAMES:
        return "text"

    if filename.startswith(".env."):
        return "text"

    if extension in TEXT_EXTENSIONS:
        return "text"

    if extension in DOCUMENT_EXTENSIONS:
        return "document"

    return "unsupported"

def make_content_record(
    file_record: FileRecord, 
    status: str, content: 
    str | None = None, 
    encoding: str | None = None, 
    error_message: 
    str | None = None
) -> FileContentRecord:
    return FileContentRecord(
        relative_path=file_record.relative_path,
        content=content,
        extraction_status=status,
        encoding=encoding,
        error_message=error_message
    )

def read_file_bytes(path: Path, max_file_size: int) -> bytes:
    logger.debug("Reading file bytes: %s", path)

    with path.open("rb") as file:
        actual_size = os.fstat(file.fileno()).st_size
        logger.debug(
            "File size detected: %s | %s bytes | limit: %s bytes",
            path,
            actual_size,
            max_file_size,
        )

        if actual_size > max_file_size:
            raise FileTooLargeError(
                f"File size is {actual_size} bytes; "
                f"maximum allowed is {max_file_size} bytes."
            )

        data = file.read(max_file_size + 1)

    if len(data) > max_file_size:
        raise FileTooLargeError(
            f"File exceeded the maximum limit of "
            f"{max_file_size} bytes while being read."
        )

    return data

def looks_binary(data: bytes) -> bool:
    sample = data[:8192]

    if not sample:
        return False

    if b"\x00" in sample:
        return True

    allowed_control_bytes = {
        7, 8, 9, 10, 12, 13, 27
    }

    unusual_bytes = sum(
        1 for byte in sample if ((byte < 32 and byte not in allowed_control_bytes)) or byte == 127
    )

    return unusual_bytes / len(sample) > 0.3

def decode_test(data: bytes) -> tuple[str, str]:
    bom_encodings = (
        (codecs.BOM_UTF32_LE, "utf-32"),
        (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF16_LE, "utf-16"),
        (codecs.BOM_UTF16_BE, "utf-16")
    )

    for bom, encoding in bom_encodings:
        if data.startswith(bom):
            return data.decode(encoding), encoding

    if looks_binary(data):
        raise BinaryFileError("The file appears to contain binary data")

    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252"), "cp1252"

def extract_text(data: bytes, file_record: FileRecord) -> FileContentRecord:
    try:
        content, encoding = decode_test(data)

    except BinaryFileError as error:
        logger.warning("Binary content detected: %s", file_record.relative_path)
        return make_content_record(file_record, status="binary", error_message=str(error))

    except UnicodeDecodeError as error:
        logger.warning(
            "Text decoding failed for %s: %s",
            file_record.relative_path,
            error,
        )
        return make_content_record(file_record, status="decode_error", error_message=str(error))

    return make_content_record(file_record, status="extracted", content=content, encoding=encoding)

def extract_pdf(data: bytes, file_record: FileRecord) -> FileContentRecord:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                logger.warning(
                    "PDF is password-protected: %s",
                    file_record.relative_path,
                )
                return make_content_record(file_record, status="password_protected", error_message="PDF requires Password")

            page_content = []
            has_text = False

            for page_number, page in enumerate(document, start=1):
                page_text = page.get_text("text", sort=True).strip()

                if page_text:
                    has_text = True

                page_content.append(f"--- Page {page_number} --- \n {page_text}")

            content = "\n\n".join(page_content)

    except Exception as error:
        logger.exception(
            "PDF text extraction failed for %s",
            file_record.relative_path,
        )
        return make_content_record(file_record, status="extraction_error", error_message=str(error))

    if not has_text:
        logger.warning(
            "No selectable text found in PDF: %s",
            file_record.relative_path,
        )
        return make_content_record(file_record, status="no_text", content="", error_message=(
            "No selectable text was found. "
            "The PDF may contain scanned pages. "
            "OCR is not enabled."
        ))

    return make_content_record(file_record, status="extracted", content=content, encoding="unicode")

def extract_docx(data: bytes, file_record: FileRecord) -> FileContentRecord:
    try:
        document = WordDocument(BytesIO(data))
        extracted_blocks = []

        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                text = block.text.strip()

                if not text:
                    continue

                style_name = (
                    block.style.name
                    if block.style is not None
                    else ""
                )

                if style_name.casefold().startswith("heading"):
                    text = f"[{style_name}] {text}"

                extracted_blocks.append(text)

            elif isinstance(block, Table):
                table_rows = []

                for row in block.rows:
                    cells = [
                        cell.text.replace("\n", "/").strip()
                        for cell in row.cells
                    ]
                    table_rows.append(" | ".join(cells))

                extracted_blocks.append(
                    "[Table]\n" + "\n".join(table_rows)
                )

        # Assemble content after processing every paragraph and table.
        content = "\n\n".join(extracted_blocks)

    except Exception as error:
        logger.exception(
            "DOCX text extraction failed for %s",
            file_record.relative_path,
        )
        return make_content_record(
            file_record,
            status="extraction_error",
            error_message=str(error),
        )

    if not content.strip():
        logger.warning(
            "No text content found in DOCX: %s",
            file_record.relative_path,
        )
        return make_content_record(
            file_record,
            status="no_text",
            content="",
            error_message="No text content was found in the DOCX document.",
        )

    return make_content_record(
        file_record,
        status="extracted",
        content=content,
        encoding="unicode",
    )


def extract_file_content(
    path: Path,
    file_record: FileRecord,
    max_file_size: int = DEFAULT_MAX_FILE_SIZE,
) -> FileContentRecord:
    """Extract content from a supported text or document file."""
    file_type = classify_file(path)
    logger.debug(
        "Classified file: %s | type=%s",
        file_record.relative_path,
        file_type,
    )

    if file_type == "unsupported":
        logger.warning(
            "Unsupported file type: %s",
            file_record.relative_path,
        )
        return make_content_record(
            file_record,
            status="unsupported",
            error_message="No content extractor is configured for this file type.",
        )

    try:
        data = read_file_bytes(path, max_file_size)

    except FileTooLargeError as error:
        logger.warning(
            "File skipped because it exceeds the size limit: %s (%s)",
            file_record.relative_path,
            error,
        )
        return make_content_record(
            file_record,
            status="too_large",
            error_message=str(error),
        )

    except OSError as error:
        logger.warning(
            "File could not be read: %s (%s)",
            file_record.relative_path,
            error,
        )
        return make_content_record(
            file_record,
            status="unreadable",
            error_message=str(error),
        )

    if file_type == "text":
        return extract_text(data, file_record)

    extension = path.suffix.casefold()

    if extension == ".pdf":
        return extract_pdf(data, file_record)

    if extension == ".docx":
        return extract_docx(data, file_record)

    logger.warning(
        "No extractor is available for document: %s",
        file_record.relative_path,
    )
    return make_content_record(
        file_record,
        status="unsupported",
        error_message="No extractor is available for this document format.",
    )


def iter_file_records(directory: DirectoryRecord):
    if directory.is_dependency:
        return

    for file_record in directory.files:
        yield file_record

    for subdirectory in directory.subdirectories:
        yield from iter_file_records(subdirectory)

def iter_file_contents(root_path: Path, root_directory: DirectoryRecord, max_file_size: int = DEFAULT_MAX_FILE_SIZE) -> Iterator[FileContentRecord]:
    if max_file_size <= 0:
        raise ValueError("max_file_size must be greater than zero.")

    root_path = Path(root_path)

    for file_record in iter_file_records(root_directory):
        full_path = root_path / Path(file_record.relative_path)

        record = extract_file_content(full_path, file_record, max_file_size)

        if record.extraction_status == "extracted":
            logger.debug(
                "Content extracted successfully: %s",
                record.relative_path,
            )
        else:
            # Detailed warnings/errors are logged by the extraction branch.
            # This debug entry records the final status without duplicating them.
            logger.debug(
                "Content extraction finished with status '%s': %s",
                record.extraction_status,
                record.relative_path,
            )

        yield record