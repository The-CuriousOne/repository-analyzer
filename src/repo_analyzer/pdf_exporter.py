from __future__ import annotations

import logging
import os
from html import escape
from pathlib import Path
from typing import Iterable, Iterator

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    KeepTogether,
    LongTable,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)

from .models import (
    DirectoryRecord,
    FileContentRecord,
    FileRecord,
    RepositoryReport,
)
from .report_paths import get_report_output_paths


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Document design constants
# ---------------------------------------------------------------------------

PAGE_WIDTH, PAGE_HEIGHT = A4

LEFT_MARGIN = 18 * mm
RIGHT_MARGIN = 18 * mm
TOP_MARGIN = 23 * mm
BOTTOM_MARGIN = 18 * mm

INK = colors.HexColor("#182538")
ACCENT = colors.HexColor("#245B83")
MUTED = colors.HexColor("#667085")
LINE = colors.HexColor("#D7DEE7")
PALE = colors.HexColor("#F2F5F8")
WHITE = colors.white

# Main document typography. These names are replaced with registered fonts.
BODY_FONT = "Helvetica"
BODY_BOLD_FONT = "Helvetica-Bold"
BODY_ITALIC_FONT = "Helvetica-Oblique"
BODY_BOLD_ITALIC_FONT = "Helvetica-BoldOblique"

# Code and directory-tree connectors use a monospaced font.
CODE_FONT = "Courier"
CODE_FONT_SIZE = 6.4
CODE_LEADING = 8
CODE_LINES_PER_BLOCK = 45

_FONTS_REGISTERED = False


# ---------------------------------------------------------------------------
# 2. Font registration
# ---------------------------------------------------------------------------

def _register_fonts() -> tuple[str, str, str, str]:
    """Register Arial for report text and Consolas for code/tree connectors.

    On Windows, Arial is normally located in %WINDIR%\\Fonts. The function
    raises a clear error if Arial is unavailable rather than silently
    substituting Helvetica.
    """
    global BODY_FONT
    global BODY_BOLD_FONT
    global BODY_ITALIC_FONT
    global BODY_BOLD_ITALIC_FONT
    global CODE_FONT
    global _FONTS_REGISTERED

    if _FONTS_REGISTERED:
        return BODY_FONT, BODY_BOLD_FONT, BODY_ITALIC_FONT, CODE_FONT

    windows_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    font_dir = windows_dir / "Fonts"

    arial_regular = font_dir / "arial.ttf"
    arial_bold = font_dir / "arialbd.ttf"
    arial_italic = font_dir / "ariali.ttf"
    arial_bold_italic = font_dir / "arialbi.ttf"

    required_fonts = [arial_regular, arial_bold]
    missing_fonts = [str(font) for font in required_fonts if not font.is_file()]
    if missing_fonts:
        raise FileNotFoundError(
            "Arial was not found. Expected Arial font files at:\n"
            + "\n".join(missing_fonts)
        )

    pdfmetrics.registerFont(TTFont("Arial", str(arial_regular)))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(arial_bold)))

    # Arial italic variants are normally installed with Arial. If one is
    # missing, use the corresponding regular/bold face as a safe fallback.
    pdfmetrics.registerFont(
        TTFont(
            "Arial-Italic",
            str(arial_italic if arial_italic.is_file() else arial_regular),
        )
    )
    pdfmetrics.registerFont(
        TTFont(
            "Arial-BoldItalic",
            str(
                arial_bold_italic
                if arial_bold_italic.is_file()
                else arial_bold
            ),
        )
    )

    pdfmetrics.registerFontFamily(
        "Arial",
        normal="Arial",
        bold="Arial-Bold",
        italic="Arial-Italic",
        boldItalic="Arial-BoldItalic",
    )

    BODY_FONT = "Arial"
    BODY_BOLD_FONT = "Arial-Bold"
    BODY_ITALIC_FONT = "Arial-Italic"
    BODY_BOLD_ITALIC_FONT = "Arial-BoldItalic"

    # Consolas is preferred for code and Unicode tree branches. Courier is
    # retained as a fallback for systems where Consolas is not installed.
    consolas = font_dir / "consola.ttf"
    if consolas.is_file():
        pdfmetrics.registerFont(TTFont("Consolas", str(consolas)))
        CODE_FONT = "Consolas"
    else:
        CODE_FONT = "Courier"

    _FONTS_REGISTERED = True
    return BODY_FONT, BODY_BOLD_FONT, BODY_ITALIC_FONT, CODE_FONT


# ---------------------------------------------------------------------------
# 3. Paragraph styles
# ---------------------------------------------------------------------------

def create_pdf_styles() -> dict[str, ParagraphStyle]:
    """Create the reusable paragraph styles used throughout the report."""
    _register_fonts()
    sample_styles = getSampleStyleSheet()

    return {
        "cover_kicker": ParagraphStyle(
            "CoverKicker",
            parent=sample_styles["Normal"],
            fontName=BODY_BOLD_FONT,
            fontSize=9,
            leading=12,
            textColor=ACCENT,
            spaceAfter=12,
        ),
        "cover_title": ParagraphStyle(
            "CoverTitle",
            parent=sample_styles["Title"],
            fontName=BODY_BOLD_FONT,
            fontSize=30,
            leading=36,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=12,
        ),
        "cover_subtitle": ParagraphStyle(
            "CoverSubtitle",
            parent=sample_styles["Normal"],
            fontName=BODY_FONT,
            fontSize=11,
            leading=17,
            textColor=MUTED,
            spaceAfter=20,
        ),
        "section": ParagraphStyle(
            "SectionHeading",
            parent=sample_styles["Heading1"],
            fontName=BODY_BOLD_FONT,
            fontSize=17,
            leading=21,
            textColor=INK,
            spaceBefore=5,
            spaceAfter=12,
            keepWithNext=True,
        ),
        "subsection": ParagraphStyle(
            "SubsectionHeading",
            parent=sample_styles["Heading2"],
            fontName=BODY_BOLD_FONT,
            fontSize=11,
            leading=14,
            textColor=ACCENT,
            spaceBefore=12,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "BodyTextCustom",
            parent=sample_styles["BodyText"],
            fontName=BODY_FONT,
            fontSize=8.5,
            leading=12,
            textColor=INK,
            spaceAfter=6,
            splitLongWords=1,
        ),
        "small": ParagraphStyle(
            "SmallTextCustom",
            parent=sample_styles["Normal"],
            fontName=BODY_FONT,
            fontSize=7,
            leading=9,
            textColor=MUTED,
            splitLongWords=1,
        ),
        "table_header": ParagraphStyle(
            "TableHeader",
            parent=sample_styles["Normal"],
            fontName=BODY_BOLD_FONT,
            fontSize=7.2,
            leading=9,
            textColor=WHITE,
            splitLongWords=1,
        ),
        "table_cell": ParagraphStyle(
            "TableCell",
            parent=sample_styles["Normal"],
            fontName=BODY_FONT,
            fontSize=7,
            leading=9,
            textColor=INK,
            splitLongWords=1,
        ),
        "table_cell_small": ParagraphStyle(
            "TableCellSmall",
            parent=sample_styles["Normal"],
            fontName=BODY_FONT,
            fontSize=6.5,
            leading=8,
            textColor=INK,
            splitLongWords=1,
        ),
        "card_label": ParagraphStyle(
            "CardLabel",
            parent=sample_styles["Normal"],
            fontName=BODY_BOLD_FONT,
            fontSize=6.5,
            leading=8,
            textColor=MUTED,
            alignment=TA_CENTER,
        ),
        "card_value": ParagraphStyle(
            "CardValue",
            parent=sample_styles["Normal"],
            fontName=BODY_BOLD_FONT,
            fontSize=17,
            leading=20,
            textColor=INK,
            alignment=TA_CENTER,
        ),
        "tree_entry": ParagraphStyle(
            "TreeEntry",
            parent=sample_styles["Normal"],
            fontName=BODY_FONT,
            fontSize=7.8,
            leading=11,
            textColor=INK,
            spaceAfter=1.5,
            splitLongWords=1,
        ),
        "code": ParagraphStyle(
            "CodeBlock",
            parent=sample_styles["Code"],
            fontName=CODE_FONT,
            fontSize=CODE_FONT_SIZE,
            leading=CODE_LEADING,
            textColor=INK,
            backColor=PALE,
            borderColor=LINE,
            borderWidth=0.4,
            borderPadding=5,
            leftIndent=4,
            rightIndent=4,
            spaceBefore=3,
            spaceAfter=7,
        ),
    }


# ---------------------------------------------------------------------------
# 4. Text and formatting helpers
# ---------------------------------------------------------------------------

def _is_valid_xml_character(character: str) -> bool:
    """Return whether a character is valid in XML 1.0 text."""
    codepoint = ord(character)
    return (
        codepoint in (0x09, 0x0A, 0x0D)
        or 0x20 <= codepoint <= 0xD7FF
        or 0xE000 <= codepoint <= 0xFFFD
        or 0x10000 <= codepoint <= 0x10FFFF
    )


def _clean_text(value: object) -> str:
    """Convert a value to text and remove invalid XML control characters."""
    return "".join(
        character
        for character in str(value)
        if _is_valid_xml_character(character)
    )


def make_paragraph(value: object, style: ParagraphStyle) -> Paragraph:
    """Create a Paragraph from plain, safely escaped text."""
    safe_text = escape(_clean_text(value)).replace("\n", "<br/>")
    return Paragraph(safe_text, style)


def format_bytes(size_bytes: int) -> str:
    """Format a byte count using readable binary units."""
    if size_bytes < 0:
        return f"{size_bytes} B"
    if size_bytes < 1024:
        return f"{size_bytes} B"

    size = float(size_bytes)
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        size /= 1024
        if size < 1024 or unit == "PB":
            return f"{size:.2f} {unit}"
    return f"{size_bytes} B"


def format_datetime(value: object) -> str:
    """Format a datetime-like value, with a safe string fallback."""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _file_type(extension: str) -> str:
    return extension if extension else "(no extension)"


# ---------------------------------------------------------------------------
# 5. Tables
# ---------------------------------------------------------------------------

def create_report_table(
    data: list[list[Paragraph]],
    column_widths: list[float],
    repeat_rows: int = 1,
) -> LongTable:
    """Create a paginating table with a repeating header row."""
    table = LongTable(
        data,
        colWidths=column_widths,
        repeatRows=repeat_rows,
        hAlign="LEFT",
        splitByRow=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
            ]
        )
    )
    return table


def _table_row(values: Iterable[object], style: ParagraphStyle) -> list[Paragraph]:
    return [make_paragraph(value, style) for value in values]


def build_file_inventory(
    files: list[FileRecord],
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> LongTable | Paragraph:
    """Build the complete file inventory table."""
    if not files:
        return make_paragraph("No files were recorded.", styles["body"])

    rows = [
        _table_row(
            ["File path", "Extension", "Size", "Last modified"],
            styles["table_header"],
        )
    ]

    for record in sorted(files, key=lambda item: item.relative_path.casefold()):
        rows.append(
            _table_row(
                [
                    record.relative_path,
                    _file_type(record.extension),
                    format_bytes(record.size_bytes),
                    format_datetime(record.modified_at),
                ],
                styles["table_cell_small"],
            )
        )

    widths = [
        doc_width * 0.47,
        doc_width * 0.13,
        doc_width * 0.13,
        doc_width * 0.27,
    ]
    return create_report_table(rows, widths)


# ---------------------------------------------------------------------------
# 6. Directory and file traversal
# ---------------------------------------------------------------------------

def iter_file_records(directory: DirectoryRecord) -> Iterator[FileRecord]:
    """Yield scanned files recursively, excluding dependency contents."""
    if directory.is_dependency:
        return

    for file_record in directory.files:
        yield file_record

    for child_directory in sorted(
        directory.subdirectories,
        key=lambda item: item.name.casefold(),
    ):
        if not child_directory.is_dependency:
            yield from iter_file_records(child_directory)


def _get_directory_entries(
    directory: DirectoryRecord,
) -> list[tuple[str, DirectoryRecord | FileRecord]]:
    """Combine immediate child directories and files into one sorted list."""
    entries: list[tuple[str, DirectoryRecord | FileRecord]] = []
    entries.extend(("directory", item) for item in directory.subdirectories)
    entries.extend(("file", item) for item in directory.files)

    # Sort folders and files together alphabetically. If a file and folder
    # have the same name, place the folder first.
    entries.sort(
        key=lambda entry: (
            entry[1].name.casefold(),
            0 if entry[0] == "directory" else 1,
        )
    )
    return entries


def _make_tree_paragraph(
    prefix: str,
    branch: str,
    label_markup: str,
    styles: dict[str, ParagraphStyle],
) -> Paragraph:
    """Build one connected tree row with monospaced branch characters."""
    connector_text = escape(prefix + branch).replace(" ", "&#160;")
    connector_markup = (
        f'<font name="{CODE_FONT}" color="#98A2B3">'
        f"{connector_text}</font>"
    )
    markup = f"{connector_markup} {label_markup}" if connector_text else label_markup
    return Paragraph(markup, styles["tree_entry"])


def _append_directory_tree(
    directory: DirectoryRecord,
    story: list,
    styles: dict[str, ParagraphStyle],
) -> None:
    """Append a connected, alphabetically sorted directory tree to the story."""
    root_name = escape(_clean_text(directory.name))
    root_label = (
        f'<font color="#245B83"><b>[DIR]</b></font> '
        f'<font name="{BODY_BOLD_FONT}">{root_name}/</font>'
    )
    story.append(_make_tree_paragraph("", "", root_label, styles))

    def append_children(parent: DirectoryRecord, prefix: str) -> None:
        entries = _get_directory_entries(parent)

        for index, (entry_type, record) in enumerate(entries):
            is_last = index == len(entries) - 1
            branch = "└──" if is_last else "├──"

            if entry_type == "directory":
                child_directory = record
                assert isinstance(child_directory, DirectoryRecord)
                directory_name = escape(_clean_text(child_directory.name))

                label = (
                    f'<font color="#245B83"><b>[DIR]</b></font> '
                    f'<font name="{BODY_BOLD_FONT}">'
                    f"{directory_name}/</font>"
                )

                if child_directory.is_dependency:
                    label += (
                        ' <font color="#667085">'
                        "(dependency — contents not scanned)</font>"
                    )
                elif not child_directory.contents_scanned:
                    label += (
                        ' <font color="#A15C00">'
                        "(contents not fully scanned)</font>"
                    )
                elif not child_directory.files and not child_directory.subdirectories:
                    label += ' <font color="#667085">(empty)</font>'

                story.append(_make_tree_paragraph(prefix, branch, label, styles))

                # Dependency directories are deliberately displayed as leaf
                # nodes. We never recurse into their contents.
                if not child_directory.is_dependency:
                    next_prefix = prefix + ("    " if is_last else "│   ")
                    append_children(child_directory, next_prefix)

            else:
                file_record = record
                assert isinstance(file_record, FileRecord)
                filename = escape(_clean_text(file_record.name))

                file_label = (
                    f'<font color="#667085"><b>[FILE]</b></font> '
                    f"{filename} "
                    f'<font color="#667085">'
                    f"— {format_bytes(file_record.size_bytes)}"
                    f"</font>"
                )
                story.append(
                    _make_tree_paragraph(prefix, branch, file_label, styles)
                )

    append_children(directory, "")


# ---------------------------------------------------------------------------
# 7. Cover page
# ---------------------------------------------------------------------------

def build_cover_page(
    report: RepositoryReport,
    root_path: Path,
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> list:
    """Build the report cover and its four summary cards."""
    summary = report.summary
    root_name = root_path.name or str(root_path)

    story = [
        Spacer(1, 34 * mm),
        make_paragraph("REPOSITORY ANALYZER", styles["cover_kicker"]),
        Paragraph(
            'Repository<br/><font color="#245B83">Analysis Report</font>',
            styles["cover_title"],
        ),
        make_paragraph(
            "A complete technical inventory, directory map and "
            "file-content documentation.",
            styles["cover_subtitle"],
        ),
        Spacer(1, 10 * mm),
        make_paragraph(root_name, styles["subsection"]),
        make_paragraph(root_path.as_posix(), styles["small"]),
        Spacer(1, 12 * mm),
    ]

    labels = ["TOTAL FILES", "DIRECTORIES", "TOTAL SIZE", "FILE TYPES"]
    values = [
        str(summary.total_files),
        str(summary.total_directories),
        format_bytes(summary.total_size_bytes),
        str(len(summary.file_type_counts)),
    ]
    card_data = [
        [make_paragraph(label, styles["card_label"]) for label in labels],
        [make_paragraph(value, styles["card_value"]) for value in values],
    ]

    card_table = Table(
        card_data,
        colWidths=[doc_width / 4] * 4,
        rowHeights=[25, 45],
    )
    card_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PALE),
                ("BOX", (0, 0), (-1, -1), 0.6, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    story.extend(
        [
            card_table,
            Spacer(1, 15 * mm),
            make_paragraph(
                f"Generated: {format_datetime(report.generated_at)}",
                styles["body"],
            ),
            make_paragraph(
                "This report documents the repository snapshot recorded "
                "by the Repository Analyzer.",
                styles["small"],
            ),
        ]
    )
    return story


# ---------------------------------------------------------------------------
# 8. Repository overview and statistics
# ---------------------------------------------------------------------------

def build_repository_summary(
    report: RepositoryReport,
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> list:
    """Build repository totals, file type distribution and top-file tables."""
    summary = report.summary
    story = [
        make_paragraph("Repository Overview", styles["section"]),
        make_paragraph(
            f"Total files: {summary.total_files} | "
            f"Total directories: {summary.total_directories} | "
            f"Total size: {format_bytes(summary.total_size_bytes)}",
            styles["body"],
        ),
    ]

    story.append(make_paragraph("File Type Distribution", styles["subsection"]))
    type_rows = [
        _table_row(["Extension", "Files", "Share"], styles["table_header"])
    ]

    for extension, count in sorted(
        summary.file_type_counts.items(),
        key=lambda item: (-item[1], item[0].casefold()),
    ):
        share = (
            f"{(count / summary.total_files) * 100:.1f}%"
            if summary.total_files
            else "0.0%"
        )
        type_rows.append(
            _table_row([_file_type(extension), count, share], styles["table_cell"])
        )

    if len(type_rows) == 1:
        type_rows.append(
            _table_row(
                ["No file types recorded", "0", "0.0%"],
                styles["table_cell"],
            )
        )
    story.append(
        create_report_table(
            type_rows,
            [doc_width * 0.45, doc_width * 0.25, doc_width * 0.30],
        )
    )

    # Largest files: numbered rows map directly to the pie-chart labels.
    story.append(make_paragraph("Largest Files", styles["subsection"]))

    largest_files = summary.largest_files
    largest_file_total = sum(record.size_bytes for record in largest_files)
    other_files_size = max(0, summary.total_size_bytes - largest_file_total)

    largest_rows = [
        _table_row(
            ["Rank", "File path", "Size", "Repository share"],
            styles["table_header"],
        )
    ]

    for rank, record in enumerate(largest_files, start=1):
        share = (
            f"{(record.size_bytes / summary.total_size_bytes) * 100:.1f}%"
            if summary.total_size_bytes > 0
            else "0.0%"
        )
        largest_rows.append(
            _table_row(
                [
                    str(rank),
                    record.relative_path,
                    format_bytes(record.size_bytes),
                    share,
                ],
                styles["table_cell_small"],
            )
        )

    if other_files_size > 0:
        other_share = (
            f"{(other_files_size / summary.total_size_bytes) * 100:.1f}%"
            if summary.total_size_bytes > 0
            else "0.0%"
        )
        largest_rows.append(
            _table_row(
                ["Other", "Remaining repository files",
                 format_bytes(other_files_size), other_share],
                styles["table_cell_small"],
            )
        )

    if len(largest_rows) == 1:
        largest_rows.append(
            _table_row(
                ["—", "No largest files recorded", "—", "—"],
                styles["table_cell"],
            )
        )

    story.append(
        create_report_table(
            largest_rows,
            [
                doc_width * 0.09,
                doc_width * 0.51,
                doc_width * 0.17,
                doc_width * 0.23,
            ],
        )
    )

    # Pie chart: show the top five files individually and aggregate the
    # rest of the repository into "Other". Labels are provided in a legend
    # with the repository percentage, keeping the pie itself uncluttered.
    story.append(
        make_paragraph(
            "Largest Files — Size Distribution",
            styles["subsection"],
        )
    )

    chart_file_limit = 5
    chart_files = largest_files[:chart_file_limit]
    chart_files_size = sum(record.size_bytes for record in chart_files)
    chart_other_size = max(0, summary.total_size_bytes - chart_files_size)

    story.append(
        make_paragraph(
            "The chart shows the five largest files individually. "
            "All remaining files are grouped into Other. The legend "
            "identifies each segment and shows its share of total "
            "repository size.",
            styles["small"],
        )
    )

    # Keep the chart's values and legend rows together so their colours,
    # names and percentages always describe the same segments.
    chart_palette = [
        colors.HexColor("#245B83"),
        colors.HexColor("#2F8F9D"),
        colors.HexColor("#68A691"),
        colors.HexColor("#E0A458"),
        colors.HexColor("#C96C5D"),
        colors.HexColor("#8C9AA8"),
    ]

    chart_entries: list[tuple[str, int, colors.Color]] = []
    for rank, record in enumerate(chart_files, start=1):
        if record.size_bytes > 0:
            chart_entries.append(
                (
                    record.relative_path,
                    record.size_bytes,
                    chart_palette[(rank - 1) % len(chart_palette)],
                )
            )

    if chart_other_size > 0:
        chart_entries.append(
            (
                "Other (remaining repository files)",
                chart_other_size,
                chart_palette[5],
            )
        )

    if summary.total_size_bytes <= 0:
        story.append(
            make_paragraph(
                "A pie chart cannot show a meaningful size distribution "
                "because all repository files are empty (0 bytes).",
                styles["small"],
            )
        )
    elif not chart_entries:
        story.append(
            make_paragraph(
                "No largest-file entries are available to plot. "
                "Check the top_n setting used to build the repository summary.",
                styles["small"],
            )
        )
    else:
        chart_data = [size for _, size, _ in chart_entries]
        pie_drawing = Drawing(178, 158)

        pie = Pie()
        pie.x = 8
        pie.y = 5
        pie.width = 148
        pie.height = 148
        pie.data = chart_data
        pie.labels = [""] * len(chart_entries)
        pie.simpleLabels = 0
        pie.sideLabels = 0
        pie.checkLabelOverlap = 0
        pie.startAngle = 90
        pie.direction = "clockwise"
        pie.slices.strokeColor = WHITE
        pie.slices.strokeWidth = 1

        for index, (_, _, segment_color) in enumerate(chart_entries):
            slice_style = pie.slices[index]
            slice_style.fillColor = segment_color
            slice_style.strokeColor = WHITE
            slice_style.strokeWidth = 1
            slice_style.label_visible = False

        pie_drawing.add(pie)
        pie_drawing.hAlign = "CENTER"

        legend_header_style = ParagraphStyle(
            "PieLegendHeader",
            parent=styles["table_header"],
            fontSize=6.8,
            leading=8,
        )
        legend_cell_style = ParagraphStyle(
            "PieLegendCell",
            parent=styles["table_cell_small"],
            fontSize=6.7,
            leading=8.5,
        )

        legend_rows = [[
            make_paragraph("", legend_header_style),
            make_paragraph("File", legend_header_style),
            make_paragraph("Share", legend_header_style),
        ]]

        for file_label, size_bytes, segment_color in chart_entries:
            percentage = (size_bytes / summary.total_size_bytes) * 100
            legend_rows.append([
                "",
                make_paragraph(file_label, legend_cell_style),
                make_paragraph(f"{percentage:.1f}%", legend_cell_style),
            ])

        legend_width = doc_width - 178
        swatch_width = 11
        share_width = 43
        file_width = legend_width - swatch_width - share_width

        legend_table = Table(
            legend_rows,
            colWidths=[swatch_width, file_width, share_width],
            repeatRows=1,
            hAlign="LEFT",
        )

        legend_style_commands = [
            ("BACKGROUND", (0, 0), (-1, 0), INK),
            ("GRID", (0, 0), (-1, -1), 0.35, LINE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ]

        for row_index, (_, _, segment_color) in enumerate(chart_entries, start=1):
            legend_style_commands.append(
                ("BACKGROUND", (0, row_index), (0, row_index), segment_color)
            )
            if row_index % 2 == 0:
                legend_style_commands.append(
                    ("BACKGROUND", (1, row_index), (-1, row_index), PALE)
                )

        legend_table.setStyle(TableStyle(legend_style_commands))

        chart_and_legend = Table(
            [[pie_drawing, legend_table]],
            colWidths=[178, doc_width - 178],
            hAlign="LEFT",
        )
        chart_and_legend.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])
        )
        story.append(chart_and_legend)
        story.append(Spacer(1, 5))

    story.append(
        make_paragraph("Recently Modified Files", styles["subsection"])
    )
    recent_rows = [
        _table_row(["File path", "Last modified"], styles["table_header"])
    ]
    for record in summary.recently_modified:
        recent_rows.append(
            _table_row(
                [record.relative_path, format_datetime(record.modified_at)],
                styles["table_cell"],
            )
        )
    if len(recent_rows) == 1:
        recent_rows.append(
            _table_row(["No files recorded", "—"], styles["table_cell"])
        )
    story.append(
        create_report_table(
            recent_rows,
            [doc_width * 0.65, doc_width * 0.35],
        )
    )

    return story


# ---------------------------------------------------------------------------
# 9. Full file-content documentation
# ---------------------------------------------------------------------------

def _wrap_code_lines(content: str, maximum_characters: int) -> list[str]:
    """Split very long source lines into display lines without dropping text."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.expandtabs(4)

    wrapped_lines: list[str] = []
    for line in normalized.split("\n"):
        if not line:
            wrapped_lines.append("")
            continue
        for start in range(0, len(line), maximum_characters):
            wrapped_lines.append(line[start : start + maximum_characters])
    return wrapped_lines


def build_code_blocks(
    content: str,
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> list:
    """Convert extracted text into paginatable, monospaced code blocks."""
    character_width = pdfmetrics.stringWidth("M", CODE_FONT, CODE_FONT_SIZE)
    usable_width = doc_width - 20
    maximum_characters = max(40, int(usable_width / character_width))
    maximum_characters = min(maximum_characters, 140)

    lines = _wrap_code_lines(content, maximum_characters)
    flowables = []

    for start in range(0, len(lines), CODE_LINES_PER_BLOCK):
        block_text = "\n".join(lines[start : start + CODE_LINES_PER_BLOCK])
        safe_code = escape(_clean_text(block_text))
        flowables.append(Preformatted(safe_code, styles["code"]))

    return flowables


def build_file_documentation(
    report: RepositoryReport,
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> list:
    """Document every scanned file and include its complete extracted text."""
    story = [
        make_paragraph("File Documentation", styles["section"]),
        make_paragraph(
            "The following section records the extracted content of each "
            "file. Long files continue across multiple pages.",
            styles["body"],
        ),
    ]

    content_by_path: dict[str, FileContentRecord] = {
        record.relative_path: record for record in report.file_contents
    }
    file_records = sorted(
        iter_file_records(report.root_directory),
        key=lambda record: record.relative_path.casefold(),
    )

    if not file_records:
        story.append(make_paragraph("No files were recorded.", styles["body"]))
        return story

    for index, file_record in enumerate(file_records, start=1):
        content_record = content_by_path.get(file_record.relative_path)
        story.append(CondPageBreak(45 * mm))

        heading = make_paragraph(
            f"{index}. {file_record.relative_path}",
            styles["subsection"],
        )
        metadata_rows = [
            _table_row(["Property", "Value"], styles["table_header"]),
            _table_row(
                ["File size", format_bytes(file_record.size_bytes)],
                styles["table_cell"],
            ),
            _table_row(
                ["Extension", _file_type(file_record.extension)],
                styles["table_cell"],
            ),
            _table_row(
                ["Last modified", format_datetime(file_record.modified_at)],
                styles["table_cell"],
            ),
        ]

        if content_record is not None:
            metadata_rows.append(
                _table_row(
                    ["Extraction status", content_record.extraction_status],
                    styles["table_cell"],
                )
            )
            if content_record.encoding:
                metadata_rows.append(
                    _table_row(
                        ["Encoding", content_record.encoding],
                        styles["table_cell"],
                    )
                )

        metadata_table = create_report_table(
            metadata_rows,
            [doc_width * 0.25, doc_width * 0.75],
        )
        story.append(KeepTogether([heading, metadata_table, Spacer(1, 5)]))

        if content_record is None:
            story.append(
                make_paragraph(
                    "No content extraction record was found for this file.",
                    styles["small"],
                )
            )
            story.append(Spacer(1, 8))
            continue

        if content_record.content is None:
            details = content_record.error_message or (
                "Content was not available for this file."
            )
            story.append(make_paragraph(details, styles["small"]))
            story.append(Spacer(1, 8))
            continue

        if content_record.content == "":
            story.append(
                make_paragraph(
                    "[The file is empty. No text content was extracted.]",
                    styles["small"],
                )
            )
            story.append(Spacer(1, 8))
            continue

        story.extend(
            build_code_blocks(content_record.content, doc_width, styles)
        )

    return story


# ---------------------------------------------------------------------------
# 10. Directory hierarchy and extraction/access issues
# ---------------------------------------------------------------------------

def build_directory_hierarchy(
    report: RepositoryReport,
    styles: dict[str, ParagraphStyle],
) -> list:
    """Build the connected directory tree section."""
    story = [
        make_paragraph("Directory Hierarchy", styles["section"]),
        make_paragraph(
            "Complete repository structure. Dependency directories are "
            "shown but their contents are excluded from scanning.",
            styles["body"],
        ),
        make_paragraph(
            "Legend: [DIR] Directory    [FILE] File    "
            "Dependency: contents not scanned",
            styles["small"],
        ),
        Spacer(1, 5),
    ]

    _append_directory_tree(report.root_directory, story, styles)
    return story


def build_extraction_issues(
    report: RepositoryReport,
    doc_width: float,
    styles: dict[str, ParagraphStyle],
) -> list:
    """List failed/unsupported extraction records and inaccessible paths."""
    story = [
        make_paragraph("Extraction and Access Issues", styles["section"])
    ]

    failed_records = [
        record
        for record in report.file_contents
        if record.extraction_status.casefold() != "extracted"
    ]

    if failed_records:
        story.append(
            make_paragraph("File Extraction Results", styles["subsection"])
        )
        rows = [
            _table_row(
                ["File path", "Status", "Details"],
                styles["table_header"],
            )
        ]
        for record in failed_records:
            rows.append(
                _table_row(
                    [
                        record.relative_path,
                        record.extraction_status,
                        record.error_message or "No additional details.",
                    ],
                    styles["table_cell_small"],
                )
            )
        story.append(
            create_report_table(
                rows,
                [doc_width * 0.35, doc_width * 0.20, doc_width * 0.45],
            )
        )

    inaccessible_paths = report.summary.inaccessible_paths
    if inaccessible_paths:
        story.append(
            make_paragraph("Inaccessible Paths", styles["subsection"])
        )
        for path in inaccessible_paths:
            story.append(make_paragraph(f"• {path}", styles["body"]))

    if not failed_records and not inaccessible_paths:
        story.append(
            make_paragraph(
                "No extraction or access issues were recorded.",
                styles["body"],
            )
        )

    return story


# ---------------------------------------------------------------------------
# 11. Page headers and footers
# ---------------------------------------------------------------------------

def draw_cover_footer(canvas, doc) -> None:
    """Draw the cover-page footer."""
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(
        LEFT_MARGIN,
        14 * mm,
        PAGE_WIDTH - RIGHT_MARGIN,
        14 * mm,
    )

    canvas.setFont(BODY_FONT, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        LEFT_MARGIN,
        9 * mm,
        "Generated by Repository Analyzer",
    )
    canvas.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        9 * mm,
        f"Page {doc.page}",
    )
    canvas.restoreState()


def draw_body_header_footer(canvas, doc, repository_name: str) -> None:
    """Draw a consistent header and footer on all body pages."""
    canvas.saveState()

    # Header
    canvas.setFont(BODY_BOLD_FONT, 8)
    canvas.setFillColor(INK)
    canvas.drawString(
        LEFT_MARGIN,
        PAGE_HEIGHT - 14 * mm,
        "REPOSITORY ANALYZER",
    )
    canvas.setFont(BODY_FONT, 7)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        PAGE_HEIGHT - 14 * mm,
        repository_name,
    )
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(
        LEFT_MARGIN,
        PAGE_HEIGHT - 18 * mm,
        PAGE_WIDTH - RIGHT_MARGIN,
        PAGE_HEIGHT - 18 * mm,
    )

    # Footer
    canvas.line(
        LEFT_MARGIN,
        14 * mm,
        PAGE_WIDTH - RIGHT_MARGIN,
        14 * mm,
    )
    canvas.setFont(BODY_FONT, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        LEFT_MARGIN,
        9 * mm,
        "Repository Analysis Report",
    )
    canvas.drawRightString(
        PAGE_WIDTH - RIGHT_MARGIN,
        9 * mm,
        f"Page {doc.page}",
    )

    canvas.restoreState()


# ---------------------------------------------------------------------------
# 12. Main PDF export function
# ---------------------------------------------------------------------------

def convert_repository_report_to_pdf(
    repository_report: RepositoryReport,
    root_path: str | Path | None = None,
) -> Path:
    """Generate a root-name-specific PDF from an existing RepositoryReport.

    The exporter does not rescan the filesystem or re-extract file contents.
    The PDF is saved in the repository root directory.
    """
    root = Path(
        root_path
        if root_path is not None
        else repository_report.root_path
    ).expanduser().resolve()

    logger.info("Preparing PDF report for repository: %s", root)

    if not root.exists():
        logger.error("Cannot generate PDF; repository does not exist: %s", root)
        raise FileNotFoundError(f"Repository path does not exist: {root}")
    if not root.is_dir():
        logger.error("Cannot generate PDF; path is not a directory: %s", root)
        raise NotADirectoryError(f"Repository path is not a directory: {root}")

    _, output_path = get_report_output_paths(root)
    logger.info("Building PDF report: %s", output_path)
    logger.debug(
        "PDF source data: %s files, %s directories, %s bytes",
        repository_report.summary.total_files,
        repository_report.summary.total_directories,
        repository_report.summary.total_size_bytes,
    )

    styles = create_pdf_styles()

    document = BaseDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=LEFT_MARGIN,
        rightMargin=RIGHT_MARGIN,
        topMargin=TOP_MARGIN,
        bottomMargin=BOTTOM_MARGIN,
        title=f"Repository Analysis - {root.name}",
        author="Repository Analyzer",
        subject="Repository structure, statistics and file documentation",
    )

    frame = Frame(
        document.leftMargin,
        document.bottomMargin,
        document.width,
        document.height,
        id="main_frame",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )

    repository_name = root.name or str(root)
    cover_template = PageTemplate(
        id="cover",
        frames=[frame],
        onPage=draw_cover_footer,
    )
    body_template = PageTemplate(
        id="body",
        frames=[frame],
        onPage=lambda canvas, doc: draw_body_header_footer(
            canvas,
            doc,
            repository_name,
        ),
    )
    document.addPageTemplates([cover_template, body_template])

    story: list = []

    # Cover
    story.extend(
        build_cover_page(
            repository_report,
            root,
            document.width,
            styles,
        )
    )
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())

    # Repository summary
    story.extend(
        build_repository_summary(
            repository_report,
            document.width,
            styles,
        )
    )
    story.append(PageBreak())

    # Connected hierarchy
    story.extend(build_directory_hierarchy(repository_report, styles))
    story.append(PageBreak())

    # File inventory
    story.append(make_paragraph("File Inventory", styles["section"]))
    file_records = list(iter_file_records(repository_report.root_directory))
    story.append(
        build_file_inventory(file_records, document.width, styles)
    )
    story.append(PageBreak())

    # Complete file contents
    story.extend(
        build_file_documentation(
            repository_report,
            document.width,
            styles,
        )
    )
    story.append(PageBreak())

    # Extraction and access issues
    story.extend(
        build_extraction_issues(
            repository_report,
            document.width,
            styles,
        )
    )

    logger.debug("PDF story prepared with %s flowables.", len(story))

    try:
        document.build(story)
    except OSError:
        logger.exception("PDF generation failed: %s", output_path)
        raise
    except Exception:
        logger.exception("Unexpected error while building PDF: %s", output_path)
        raise

    output_size = output_path.stat().st_size
    logger.info(
        "PDF report generated successfully: %s (%s bytes)",
        output_path,
        output_size,
    )
    return output_path
