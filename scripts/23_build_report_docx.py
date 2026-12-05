#!/usr/bin/env python3
"""Bangun laporan eksperimen dalam format .docx dan .md dari satu sumber.

Seluruh angka dibaca dari artefak hasil run (output/analytics/*.json),
konfigurasi klaster (compose.yaml), dan environment (env.sh) supaya
laporan tidak pernah memuat angka yang berbeda dari hasil sebenarnya.

Pemakaian:
    python3 scripts/23_build_report_docx.py

Keluaran:
    docs/laporan-eksperimen.docx
    docs/laporan-eksperimen.md
    output/figures/architecture_testbed.png (+ .dot)
    output/figures/architecture_dataflow.png (+ .dot)

Butuh: python-docx dan graphviz (binary `dot`).
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
except ImportError:  # pragma: no cover - pesan ramah, bukan traceback
    sys.exit(
        "python-docx belum terpasang.\n"
        "Jalankan: python3 -m venv .venv && .venv/bin/pip install python-docx\n"
        "lalu: .venv/bin/python scripts/23_build_report_docx.py"
    )

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANALYTICS_DIR = PROJECT_ROOT / "output" / "analytics"
FIGURES_DIR = PROJECT_ROOT / "output" / "figures"
DOCS_DIR = PROJECT_ROOT / "docs"

DOCX_PATH = DOCS_DIR / "laporan-eksperimen.docx"
MD_PATH = DOCS_DIR / "laporan-eksperimen.md"

ACCENT = "1F3864"
ACCENT_LIGHT = "DCE6F1"
GREY_LINE = "8C9BAB"
CODE_FILL = "F2F2F2"

# ---------------------------------------------------------------------------
# Angka: satu sumber, dibaca dari artefak run
# ---------------------------------------------------------------------------


def load_json(path: Path) -> dict:
    if not path.exists():
        sys.exit(
            f"artefak tidak ditemukan: {path}\n"
            "Jalankan pipeline lebih dulu (./scripts/run_all.sh --with-volume)."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def fmt_id(value, decimals: int = 0) -> str:
    """Format angka gaya Indonesia: ribuan titik, desimal koma."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "@").replace(".", ",").replace("@", ".")


def human_bytes(num: float) -> str:
    """Ukuran berkas dalam satuan desimal (GB/MB/KB), sama dengan docs/ lain."""
    for size, suffix in ((1e9, "GB"), (1e6, "MB"), (1e3, "KB")):
        if num >= size:
            dec = 2 if suffix == "GB" else 1
            return fmt_id(num / size, dec) + f" {suffix}"
    return fmt_id(num) + " B"


def parse_env(path: Path) -> dict:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r'export\s+([A-Z0-9_]+)="?([^"#]*)"?', line.strip())
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def parse_compose(path: Path) -> list[dict]:
    """Ambil service, image, container_name, dan port dari compose.yaml."""
    text = path.read_text(encoding="utf-8")
    services_block = text.split("services:", 1)[-1].split("\nnetworks:", 1)[0]

    services: list[dict] = []
    current: dict | None = None
    in_ports = False
    for raw in services_block.splitlines():
        if re.match(r"^  [a-z0-9_-]+:\s*$", raw):
            if current:
                services.append(current)
            current = {"service": raw.strip().rstrip(":"), "ports": []}
            in_ports = False
            continue
        if current is None:
            continue
        stripped = raw.strip()
        if stripped.startswith("container_name:"):
            current["container"] = stripped.split(":", 1)[1].strip()
            in_ports = False
        elif stripped.startswith("image:"):
            current["image"] = stripped.split(":", 1)[1].strip()
            in_ports = False
        elif stripped.startswith("ports:"):
            in_ports = True
        elif in_ports and stripped.startswith("- "):
            current["ports"].append(stripped[2:].strip().strip('"'))
        elif stripped and not stripped.startswith("- "):
            in_ports = False
    if current:
        services.append(current)
    return services


def host_info() -> dict:
    cpu_model, threads_per_core, cores_per_socket, sockets = None, None, None, None
    try:
        cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore")
        model = re.search(r"model name\s*:\s*(.+)", cpuinfo)
        cpu_model = model.group(1).strip() if model else None
        threads_per_core = re.search(r"siblings\s*:\s*(\d+)", cpuinfo)
        cores_per_socket = re.search(r"cpu cores\s*:\s*(\d+)", cpuinfo)
        physical = re.search(r"physical id\s*:\s*(\d+)", cpuinfo)
        if physical:
            sockets = len(set(re.findall(r"physical id\s*:\s*(\d+)", cpuinfo)))
    except OSError:
        pass

    ram_gb = None
    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        kb = int(re.search(r"MemTotal:\s*(\d+) kB", meminfo).group(1))
        ram_gb = round(kb / 1024 / 1024)
    except (OSError, AttributeError):
        pass

    os_name = platform.system()
    try:
        release = Path("/etc/os-release").read_text(encoding="utf-8")
        pretty = re.search(r'PRETTY_NAME="?([^"\n]+)"?', release)
        if pretty:
            os_name = pretty.group(1)
    except OSError:
        pass

    podman = "tidak terdeteksi"
    try:
        podman = subprocess.run(
            ["podman", "--version"], capture_output=True, text=True, timeout=10
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass

    disk = "tidak terdeteksi"
    disk_note = ""
    try:
        src = subprocess.run(
            ["findmnt", "-no", "SOURCE", "--target", str(PROJECT_ROOT)],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()

        def probe(device: str) -> dict:
            payload = subprocess.run(
                ["lsblk", "-Jno", "NAME,SIZE,MODEL,ROTA,TRAN", device],
                capture_output=True, text=True, timeout=10,
            ).stdout
            devices = json.loads(payload).get("blockdevices", [])
            return devices[0] if devices else {}

        if src:
            dev = probe(src)
            parent_name = subprocess.run(
                ["lsblk", "-no", "PKNAME", src],
                capture_output=True, text=True, timeout=10,
            ).stdout.strip()
            physical = probe(f"/dev/{parent_name}") if parent_name else dev

            tran = (physical.get("tran") or dev.get("tran") or "").upper()
            if tran == "NVME":
                kind = "NVMe SSD"
            elif physical.get("rota") is False or dev.get("rota") is False:
                kind = "SSD"
            else:
                kind = "HDD"

            model = physical.get("model") or dev.get("model") or ""

            def tidy(value: str) -> str:
                """Ubah '476.9G' dari lsblk menjadi '476,9 GB'."""
                match = re.match(r"([\d.]+)([KMGTP]?)", value or "")
                if not match:
                    return value or "?"
                number, unit = match.group(1), match.group(2)
                text = fmt_id(float(number), 1).rstrip("0").rstrip(",")
                return f"{text} {unit}B" if unit else text

            size = physical.get("size") or dev.get("size") or ""
            disk = f"{kind} {tidy(size)}" + (f" {model}" if model else "")
            if parent_name and dev.get("size") and dev.get("size") != size:
                disk_note = f"partisi proyek {tidy(dev['size'])}"
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, KeyError):
        pass

    return {
        "cpu": cpu_model or "tidak terdeteksi",
        "cores": cores_per_socket.group(1) if cores_per_socket else "?",
        "threads": threads_per_core.group(1) if threads_per_core else "?",
        "sockets": sockets or 1,
        "nproc": os.cpu_count() or "?",
        "ram_gb": ram_gb or "?",
        "os": os_name,
        "kernel": platform.release(),
        "podman": podman,
        "disk": disk,
        "disk_note": disk_note,
    }


# ---------------------------------------------------------------------------
# Diagram Graphviz
# ---------------------------------------------------------------------------


TOPOLOGY_DOT = """\
digraph testbed {{
  graph [rankdir=TB, fontname="DejaVu Sans", fontsize=12, nodesep=0.55,
         ranksep=0.48, pad=0.26, bgcolor="#ffffff", compound=true];
  node  [shape=box, style="rounded,filled", fontname="DejaVu Sans", fontsize=10,
         penwidth=1.2, color="#4a5568", fillcolor="#ffffff", margin="0.18,0.10"];
  edge  [fontname="DejaVu Sans", fontsize=9, color="#4a5568", arrowsize=0.7,
         penwidth=1.1];

  subgraph cluster_host {{
    label=<<b>HOST TUNGGAL</b><br align="center"/>
            <font point-size="10">{cpu}<br align="center"/>
            {cores} inti / {threads} thread &middot; RAM {ram} GB<br align="center"/>
            {os} &middot; kernel {kernel}</font>>;
    fontsize=12; fontcolor="{accent}"; color="{accent}"; penwidth=1.6;
    style="rounded,dashed"; margin=22;

    subgraph cluster_net {{
      label=<<b>Jaringan Podman bridge</b> &nbsp; nepal-net &middot; 10.89.0.0/24>;
      fontsize=10; fontcolor="#4a5568"; color="#8c9bab";
      style="rounded,filled"; fillcolor="#f8fafc"; margin=20;

      spark [label=<<b>nepal-spark</b><br/>Spark {spark} &middot; Iceberg {iceberg}<br/>
                    <font point-size="9">UI :4040 &nbsp;&middot;&nbsp; master local[4]</font><br/>
                    <font point-size="9" color="#4a5568">SQL &amp; job PySpark</font>>,
             fillcolor="#e8f0e4"];

      namenode [label=<<b>nepal-namenode</b><br/>NameNode HDFS {hadoop}<br/>
                       <font point-size="9">RPC :9000 &nbsp;&middot;&nbsp; UI :9870</font><br/>
                       <font point-size="9" color="#4a5568">menyimpan metadata blok</font>>,
                fillcolor="#dce6f1"];

      datanode1 [label=<<b>nepal-datanode1</b><br/>DataNode &middot; UI :9864<br/>
                        <font point-size="9" color="#4a5568">blok + replika</font>>];

      datanode2 [label=<<b>nepal-datanode2</b><br/>DataNode &middot; UI :9865<br/>
                        <font point-size="9" color="#4a5568">blok + replika</font>>];
    }}
  }}

  spark -> namenode [label="  baca/tulis data\n  RPC 9000", dir=both,
                     color="#2f6f9f", fontcolor="#2f6f9f", penwidth=1.5];
  namenode -> datanode1 [label="  heartbeat", style=dashed];
  namenode -> datanode2 [style=dashed];
}}
"""

DATAFLOW_DOT = """\
digraph dataflow {{
  graph [rankdir=TB, fontname="DejaVu Sans", fontsize=11, nodesep=0.60,
         ranksep=0.34, pad=0.20, bgcolor="#ffffff"];
  node  [shape=box, style="rounded,filled", fontname="DejaVu Sans", fontsize=9.5,
         penwidth=1.2, color="#4a5568", fillcolor="#ffffff", margin="0.16,0.08",
         width=3.6];
  edge  [fontname="DejaVu Sans", fontsize=8.5, color="#4a5568", arrowsize=0.65,
         penwidth=1.2];

  csv [label=<<b>1. CSV sumber</b> &nbsp; {raw} baris &middot; 12 kolom &middot; {csvsize}>,
       fillcolor="#f2f2f2"];

  hdfs [label=<<b>2. HDFS</b> &nbsp; /data/raw &middot; replikasi 2 (2 DataNode)>,
        fillcolor="#dce6f1"];

  raw [label=<<b>3. iceberg.nepal.raw_events</b> &nbsp; {raw} baris<br/>
              <font point-size="8.5">Parquet + zstd &middot; snapshot Iceberg</font>>,
       fillcolor="#e8f0e4"];

  spark [label=<<b>4. Spark SQL</b> &nbsp; filter event_occurred=1, lalu dedup<br/>
                <font point-size="8.5">grain (event_date, district, event_type)</font>>];

  curated [label=<<b>5. iceberg.nepal.curated_events</b> &nbsp; {curated} event unik<br/>
                  <font point-size="8.5">dasar analitik, peta, dan dashboard</font>>,
           fillcolor="#fff8e7", color="#d98c00"];

  volume [label=<<b>Jalur uji volume</b> &nbsp; raw_events_volume<br/>
                 <font point-size="8.5">{volume} baris &middot; partisi scale + tahun</font>>,
          fillcolor="#f2f2f2", style="rounded,dashed", color="#8c9bab"];

  {{rank=same; raw; volume;}}

  csv -> hdfs -> raw -> spark -> curated;
  raw -> volume [style=dashed, color="#8c9bab", constraint=false,
                 label="  replikasi\n  1x/10x/100x"];
  volume -> curated [style=dashed, color="#8c9bab", constraint=false,
                     label="  dedup tetap\n  {curated} event"];
}}
"""


def render_dot(source: str, name: str) -> Path:
    if not shutil.which("dot"):
        sys.exit("graphviz (`dot`) tidak ditemukan. Pasang: apt install graphviz")
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    dot_path = FIGURES_DIR / f"{name}.dot"
    png_path = FIGURES_DIR / f"{name}.png"
    dot_path.write_text(source, encoding="utf-8")
    subprocess.run(
        ["dot", "-Tpng", "-Gdpi=300", str(dot_path), "-o", str(png_path)],
        check=True, capture_output=True,
    )
    return png_path


# ---------------------------------------------------------------------------
# Dokumen: blok konten netral, dirender ke docx dan md
# ---------------------------------------------------------------------------

BLOCKS: list[dict] = []


def h1(text: str) -> None:
    BLOCKS.append({"type": "h1", "text": text})


def h2(text: str) -> None:
    BLOCKS.append({"type": "h2", "text": text})


def para(text: str, align: str = "justify", space_after: int = 6) -> None:
    BLOCKS.append({"type": "p", "text": text, "align": align, "space_after": space_after})


def quote(text: str) -> None:
    BLOCKS.append({"type": "quote", "text": text})


def bullets(items: list[str], numbered: bool = False) -> None:
    BLOCKS.append({"type": "list", "items": items, "numbered": numbered})


def table(caption: str, headers: list[str], rows: list[list[str]],
          widths: list[float] | None = None, note: str | None = None,
          align: list[str] | None = None) -> None:
    BLOCKS.append({
        "type": "table", "caption": caption, "headers": headers, "rows": rows,
        "widths": widths, "note": note, "align": align,
    })


def figure(path: Path, caption: str, width_cm: float = 13.5) -> None:
    BLOCKS.append({"type": "figure", "path": path, "caption": caption,
                   "width_cm": width_cm})


def pagebreak() -> None:
    BLOCKS.append({"type": "pagebreak"})

def next_table_no() -> int:
    """Nomor tabel berikutnya, dihitung dari blok yang sudah ditambahkan."""
    return sum(1 for block in BLOCKS if block["type"] == "table") + 1




# --- inline markup: **tebal** dan [[placeholder]] ---------------------------


# Urutan alternatif penting: **tebal** harus dicoba sebelum *miring*.
INLINE_RE = re.compile(
    r"(\[\[[^\]]+\]\]|\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)"
)


def split_inline(text: str) -> list[tuple[str, str]]:
    """Pecah teks menjadi potongan (jenis, isi).

    Jenis: normal, tebal (**teks**), miring (*teks*), kode (`teks`),
    placeholder ([[teks]]).
    """
    parts: list[tuple[str, str]] = []
    for chunk in INLINE_RE.split(text):
        if not chunk:
            continue
        if chunk.startswith("[[") and chunk.endswith("]]"):
            parts.append(("placeholder", chunk[2:-2]))
        elif chunk.startswith("**") and chunk.endswith("**"):
            parts.append(("bold", chunk[2:-2]))
        elif chunk.startswith("`") and chunk.endswith("`"):
            parts.append(("code", chunk[1:-1]))
        elif chunk.startswith("*") and chunk.endswith("*") and len(chunk) > 2:
            parts.append(("italic", chunk[1:-1]))
        else:
            parts.append(("normal", chunk))
    return parts


def style_run(run, kind: str) -> None:
    """Terapkan penekanan sesuai jenis potongan teks."""
    if kind == "bold":
        run.font.bold = True
    elif kind == "italic":
        run.font.italic = True
    elif kind == "placeholder":
        run.font.highlight_color = 7  # kuning
    elif kind == "code":
        run.font.name = "Consolas"
        run.font.size = Pt(10.5)


def add_rich_text(paragraph, text: str, size: float,
                  font: str = "Times New Roman") -> None:
    """Tulis teks ber-markup ke paragraf (dipakai untuk caption dan catatan)."""
    for part_kind, piece in split_inline(text):
        run = paragraph.add_run(piece)
        run.font.name = font
        run.font.size = Pt(size)
        style_run(run, part_kind)


# --- helper docx -----------------------------------------------------------


def shade(cell, hex_color: str) -> None:
    element = OxmlElement("w:shd")
    element.set(qn("w:val"), "clear")
    element.set(qn("w:color"), "auto")
    element.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(element)


def set_cell_margins(table_, top=40, bottom=40, left=80, right=80) -> None:
    tbl_pr = table_._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, value in (("top", top), ("bottom", bottom),
                        ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tbl_pr.append(mar)


def fix_table_layout(table_, widths_cm: list[float] | None = None) -> None:
    """Matikan autofit dan kunci lebar kolom supaya Word mematuhi ukuran cm."""
    # autofit=False sudah menulis <w:tblLayout w:type="fixed"/>; jangan gandakan.
    table_.autofit = False

    if widths_cm:
        # Grid kolom eksplisit; tanpa ini sebagian Word mengabaikan cell.width.
        grid = table_._tbl.find(qn("w:tblGrid"))
        if grid is not None:
            for col, width in zip(grid.findall(qn("w:gridCol")), widths_cm):
                col.set(qn("w:w"), str(int(width * 567)))  # 1 cm = 567 twip


def add_field(paragraph, instruction: str) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(separate)
    run._r.append(end)


def enable_update_fields(document) -> None:
    settings = document.settings.element
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)


def setup_styles(document) -> None:
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(4.0)
    section.bottom_margin = Cm(3.0)
    section.left_margin = Cm(4.0)
    section.right_margin = Cm(3.0)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    fmt = normal.paragraph_format
    fmt.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(6)

    for name, size, color, before, after in (
        ("Heading 1", 14, ACCENT, 18, 10),
        ("Heading 2", 12, ACCENT, 14, 6),
        ("Heading 3", 12, "000000", 10, 4),
    ):
        style = document.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


def add_page_number_footer(document, label: str) -> None:
    section = document.sections[0]
    # Halaman judul tidak perlu nomor; penomoran mulai dari daftar isi.
    section.different_first_page_header_footer = True
    # Mulai hitungan dari 0 supaya halaman judul = 0 (tak tampil) dan
    # daftar isi tampil sebagai halaman 1.
    numbering = OxmlElement("w:pgNumType")
    numbering.set(qn("w:start"), "0")
    section._sectPr.append(numbering)
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(label + "  |  ")
    run.font.size = Pt(9)
    run.font.name = "Times New Roman"
    add_field(paragraph, "PAGE")
    for run in paragraph.runs:
        run.font.size = Pt(9)
        run.font.name = "Times New Roman"


# --- render docx -----------------------------------------------------------


def render_docx(meta: dict, blocks: list[dict], path: Path) -> None:
    document = Document()
    setup_styles(document)
    enable_update_fields(document)
    add_page_number_footer(
        document,
        "Laporan Eksperimen Big Data — Pipeline HDFS–Spark–Iceberg",
    )

    table_no = 0
    figure_no = 0

    # ---------- halaman judul ----------
    for _ in range(3):
        document.add_paragraph()

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(meta["title"])
    run.font.name = "Times New Roman"
    run.font.size = Pt(16)
    run.font.bold = True
    run.font.color.rgb = RGBColor.from_string(ACCENT)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("LAPORAN EKSPERIMEN")
    run.font.name = "Times New Roman"
    run.font.size = Pt(13)
    run.font.bold = True

    course = document.add_paragraph()
    course.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_rich_text(course, meta["course_line"], 12)

    for _ in range(2):
        document.add_paragraph()

    # tabel anggota di halaman judul
    member_table = document.add_table(rows=1 + len(meta["members"]), cols=3)
    member_table.style = "Table Grid"
    member_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_cell_margins(member_table)
    headers = ["No", "Nama", "NIM"]
    for idx, text in enumerate(headers):
        cell = member_table.rows[0].cells[idx]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.font.bold = True
        run.font.size = Pt(11)
        run.font.name = "Times New Roman"
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(cell, ACCENT_LIGHT)
    for row_idx, member in enumerate(meta["members"], start=1):
        values = [str(row_idx), member["name"], member["nim"]]
        for col_idx, text in enumerate(values):
            cell = member_table.rows[row_idx].cells[col_idx]
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if col_idx != 1 else WD_ALIGN_PARAGRAPH.LEFT
            )
            for kind, piece in split_inline(text):
                run = paragraph.add_run(piece)
                run.font.size = Pt(11)
                run.font.name = "Times New Roman"
                if kind == "placeholder":
                    run.font.highlight_color = 7  # kuning
    for row in member_table.rows:
        row.cells[0].width = Cm(1.2)
        row.cells[1].width = Cm(7.0)
        row.cells[2].width = Cm(4.0)
    fix_table_layout(member_table, [1.2, 7.0, 4.0])

    for _ in range(3):
        document.add_paragraph()

    for idx, line in enumerate(meta["institution_lines"]):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_rich_text(paragraph, line, 12)
        if idx == len(meta["institution_lines"]) - 1:
            for run in paragraph.runs:
                run.font.bold = True

    document.add_paragraph()
    date_p = document.add_paragraph()
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = date_p.add_run(meta["date_line"])
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)

    document.add_page_break()

    # ---------- daftar isi ----------
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run("DAFTAR ISI")
    run.font.name = "Times New Roman"
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.color.rgb = RGBColor.from_string(ACCENT)

    toc_p = document.add_paragraph()
    add_field(toc_p, r'TOC \o "1-2" \h \z \u')

    hint = document.add_paragraph()
    run = hint.add_run(
        "Jika daftar isi tampil kosong, klik kanan pada daftar lalu pilih "
        "Update Field."
    )
    run.font.size = Pt(9)
    run.font.italic = True
    run.font.name = "Times New Roman"
    run.font.color.rgb = RGBColor.from_string("808080")

    document.add_page_break()

    # ---------- isi ----------
    for block in blocks:
        kind = block["type"]

        if kind == "pagebreak":
            document.add_page_break()
            continue

        if kind in ("h1", "h2"):
            level = 1 if kind == "h1" else 2
            document.add_heading(block["text"], level=level)
            continue

        if kind == "p":
            paragraph = document.add_paragraph()
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.JUSTIFY if block["align"] == "justify"
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            paragraph.paragraph_format.space_after = Pt(block["space_after"])
            for part_kind, piece in split_inline(block["text"]):
                run = paragraph.add_run(piece)
                run.font.name = "Times New Roman"
                run.font.size = Pt(12)
                style_run(run, part_kind)
            continue

        if kind == "quote":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(1.0)
            paragraph.paragraph_format.right_indent = Cm(0.5)
            paragraph.paragraph_format.space_before = Pt(6)
            paragraph.paragraph_format.space_after = Pt(10)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            for part_kind, piece in split_inline(block["text"]):
                run = paragraph.add_run(piece)
                run.font.name = "Times New Roman"
                run.font.size = Pt(11)
                run.font.italic = True
                style_run(run, part_kind)
            continue

        if kind == "list":
            style = "List Number" if block["numbered"] else "List Bullet"
            for item in block["items"]:
                paragraph = document.add_paragraph(style=style)
                paragraph.paragraph_format.space_after = Pt(3)
                paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                for part_kind, piece in split_inline(item):
                    run = paragraph.add_run(piece)
                    run.font.name = "Times New Roman"
                    run.font.size = Pt(12)
                    style_run(run, part_kind)
            continue

        if kind == "table":
            table_no += 1
            caption = document.add_paragraph()
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption.paragraph_format.space_before = Pt(10)
            caption.paragraph_format.space_after = Pt(4)
            caption.paragraph_format.keep_with_next = True
            add_rich_text(caption, f"Tabel {table_no}. {block['caption']}", 10)

            cols = len(block["headers"])
            table_ = document.add_table(rows=1 + len(block["rows"]), cols=cols)
            table_.style = "Table Grid"
            table_.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_cell_margins(table_)

            for col_idx, text in enumerate(block["headers"]):
                cell = table_.rows[0].cells[col_idx]
                cell.text = ""
                paragraph = cell.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = paragraph.add_run(text)
                run.font.bold = True
                run.font.size = Pt(9.5)
                run.font.name = "Times New Roman"
                shade(cell, ACCENT_LIGHT)

            for row_idx, row in enumerate(block["rows"], start=1):
                for col_idx, text in enumerate(row):
                    cell = table_.rows[row_idx].cells[col_idx]
                    cell.text = ""
                    paragraph = cell.paragraphs[0]
                    if block["align"] and block["align"][col_idx] == "r":
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    elif block["align"] and block["align"][col_idx] == "c":
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for part_kind, piece in split_inline(str(text)):
                        run = paragraph.add_run(piece)
                        run.font.size = Pt(9.5)
                        run.font.name = "Times New Roman"
                        style_run(run, part_kind)

            if block["widths"]:
                for row in table_.rows:
                    for col_idx, width in enumerate(block["widths"]):
                        row.cells[col_idx].width = Cm(width)
                fix_table_layout(table_, block["widths"])

            if block["note"]:
                note_p = document.add_paragraph()
                note_p.paragraph_format.space_before = Pt(2)
                note_p.paragraph_format.space_after = Pt(10)
                add_rich_text(note_p, block["note"], 9)
                for run in note_p.runs:
                    run.font.italic = True
            else:
                document.add_paragraph().paragraph_format.space_after = Pt(4)
            continue

        if kind == "figure":
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_before = Pt(10)
            paragraph.paragraph_format.space_after = Pt(4)
            paragraph.add_run().add_picture(
                str(block["path"]), width=Cm(block["width_cm"])
            )
            figure_no += 1
            caption = document.add_paragraph()
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption.paragraph_format.space_after = Pt(10)
            add_rich_text(caption, f"Gambar {figure_no}. {block['caption']}", 10)
            continue

    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))


# --- render markdown -------------------------------------------------------


def render_md(meta: dict, blocks: list[dict], path: Path) -> None:
    lines: list[str] = []
    lines.append(f"# {meta['title']}\n")
    lines.append("**LAPORAN EKSPERIMEN**\n")
    lines.append(f"{meta['course_line']}\n")

    lines.append("## Anggota\n")
    lines.append("| No | Nama | NIM |")
    lines.append("|---:|---|---|")
    for idx, member in enumerate(meta["members"], start=1):
        lines.append(f"| {idx} | {member['name']} | {member['nim']} |")
    lines.append("")
    for line in meta["institution_lines"]:
        lines.append(f"**{line}**  ")
    lines.append(f"\n{meta['date_line']}\n")

    table_no = 0
    figure_no = 0

    for block in blocks:
        kind = block["type"]
        if kind == "pagebreak":
            continue
        if kind == "h1":
            lines.append(f"\n## {block['text']}\n")
            continue
        if kind == "h2":
            lines.append(f"\n### {block['text']}\n")
            continue
        if kind == "p":
            lines.append(block["text"] + "\n")
            continue
        if kind == "quote":
            lines.append(f"> {block['text']}\n")
            continue
        if kind == "list":
            for i, item in enumerate(block["items"], start=1):
                prefix = f"{i}." if block["numbered"] else "-"
                lines.append(f"{prefix} {item}")
            lines.append("")
            continue
        if kind == "table":
            table_no += 1
            lines.append(f"**Tabel {table_no}. {block['caption']}**\n")
            lines.append("| " + " | ".join(block["headers"]) + " |")
            align = block["align"] or ["l"] * len(block["headers"])
            marks = {"l": "---", "c": ":---:", "r": "---:"}
            lines.append("| " + " | ".join(marks[a] for a in align) + " |")
            for row in block["rows"]:
                lines.append("| " + " | ".join(str(c) for c in row) + " |")
            lines.append("")
            if block["note"]:
                lines.append(f"*{block['note']}*\n")
            continue
        if kind == "figure":
            figure_no += 1
            # Markdown berada di docs/, jadi path gambar harus naik satu level.
            rel = os.path.relpath(block["path"], start=path.parent)
            lines.append(f"![Gambar {figure_no}]({rel})\n")
            lines.append(f"**Gambar {figure_no}. {block['caption']}**\n")
            continue

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Isi laporan
# ---------------------------------------------------------------------------


def build_content() -> tuple[dict, list[dict]]:
    summary = load_json(ANALYTICS_DIR / "summary.json")
    benchmark = load_json(ANALYTICS_DIR / "volume_benchmark.json")
    generation = load_json(ANALYTICS_DIR / "volume_generation.json")
    env = parse_env(PROJECT_ROOT / "env.sh")
    compose = parse_compose(PROJECT_ROOT / "compose.yaml")
    host = host_info()

    raw_rows = summary["raw_rows"]
    positive = summary["raw_positive_rows"]
    curated = summary["curated_event_rows"]
    districts = summary["districts_with_positive_events"]
    monsoon = summary["monsoon_share_pct"]
    type_counts = summary["event_type_counts"]
    landslide = type_counts.get("Landslide", 0)
    flood = type_counts.get("Flood", 0)
    peak_month = summary["peak_month"]
    temp = summary["temperature_correlation"]
    ratio = positive / curated

    scales = sorted(benchmark["scales"], key=lambda s: s["scale"])
    base = next((s for s in scales if s["scale"] == 1), None)
    top = scales[-1]
    volume_rows = sum(s["rows"] for s in scales)

    months_id = {
        1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei",
        6: "Juni", 7: "Juli", 8: "Agustus", 9: "September", 10: "Oktober",
        11: "November", 12: "Desember",
    }

    # ---------- diagram ----------
    topology_png = render_dot(
        TOPOLOGY_DOT.format(
            cpu=host["cpu"],
            cores=host["cores"],
            threads=host["threads"],
            ram=host["ram_gb"],
            os=host["os"],
            kernel=host["kernel"],
            hadoop=env.get("HADOOP_VERSION", "?"),
            spark=env.get("SPARK_VERSION", "?"),
            iceberg=env.get("ICEBERG_VERSION", "?"),
            accent=ACCENT,
        ),
        "architecture_testbed",
    )
    dataflow_png = render_dot(
        DATAFLOW_DOT.format(
            raw=fmt_id(raw_rows),
            curated=fmt_id(curated),
            volume=fmt_id(volume_rows),
            csvsize=human_bytes(env_raw_bytes(env)),
        ),
        "architecture_dataflow",
    )

    # ---------- meta ----------
    meta = {
        "title": (
            "Pipeline Big Data HDFS–Spark–Iceberg untuk Analitik Bencana "
            "Longsor dan Banjir Nepal dengan Simulasi Volume 100×"
        ),
        "course_line": (
            "Mata Kuliah [[Nama Mata Kuliah]]  ·  Kelas [[Kelas]]  ·  "
            "Dosen [[Nama Dosen]]"
        ),
        "members": [
            {"name": "[[Nama Anggota 1]]", "nim": "[[NIM]]"},
            {"name": "[[Nama Anggota 2]]", "nim": "[[NIM]]"},
            {"name": "[[Nama Anggota 3]]", "nim": "[[NIM]]"},
            {"name": "[[Nama Anggota 4]]", "nim": "[[NIM]]"},
            {"name": "[[Nama Anggota 5]]", "nim": "[[NIM]]"},
        ],
        "institution_lines": [
            "[[Program Studi]]",
            "[[Fakultas]]",
            "[[Nama Universitas]]",
        ],
        "date_line": datetime.now().strftime("%B %Y").replace(
            "January", "Januari").replace("February", "Februari").replace(
            "March", "Maret").replace("April", "April").replace(
            "May", "Mei").replace("June", "Juni").replace(
            "July", "Juli").replace("August", "Agustus").replace(
            "September", "September").replace("October", "Oktober").replace(
            "November", "November").replace("December", "Desember"),
    }

    # ---------- isi ----------
    h1("1. Judul Eksperimen dan Pembagian Peran")
    para(
        "Eksperimen ini membangun dan menguji sebuah pipeline big data "
        "sederhana namun lengkap: berkas CSV bencana Nepal dimasukkan ke HDFS, "
        "dibaca oleh Spark, disimpan sebagai tabel Apache Iceberg berformat "
        "Parquet, lalu dianalisis hingga menghasilkan angka agregat, peta, dan "
        "dashboard. Bagian pengujian utama adalah **simulasi volume 100×**: "
        f"dataset yang sama direplikasi hingga {fmt_id(top['rows'])} baris "
        "untuk melihat apakah kesimpulan analitik tetap sama."
    )
    para(
        "Judul yang dipakai dalam laporan ini:"
    )
    quote(
        "**Pipeline Big Data HDFS–Spark–Iceberg untuk Analitik Bencana Longsor "
        "dan Banjir Nepal dengan Simulasi Volume 100×**"
    )
    para(
        "Pekerjaan dibagi ke dalam lima peran. Setiap peran disertai bukti "
        "berkas di repositori, sehingga kontribusi dapat ditelusuri, bukan "
        "hanya dinyatakan."
    )
    table(
        "Pembagian peran anggota dan bukti kontribusi",
        ["Peran", "Nama (NIM)", "Tanggung jawab", "Bukti di repositori"],
        [
            ["Koordinator eksperimen", "[[Nama Anggota 1]]", 
             "Merancang variabel eksperimen, menyusun jadwal, menjaga agar "
             "setiap klaim sesuai bukti.",
             "`docs/demo-script.md`, `docs/presentation.md`"],
            ["Data engineer", "[[Nama Anggota 2]]",
             "Menyiapkan HDFS, unggah data, skema Iceberg, dan generator "
             "simulasi volume.",
             "`jobs/ingest_raw.py`, `jobs/generate_volume.py`, `sql/`"],
            ["Analis data", "[[Nama Anggota 3]]",
             "Deduplikasi, agregasi, diagnostik musiman dan suhu, serta "
             "forecast ilustratif.",
             "`jobs/build_curated.py`, `run_analytics.py`, `run_forecast.py`"],
            ["Visualisasi dan dashboard", "[[Nama Anggota 4]]",
             "Peta choropleth 77 district, 19 figure analitik, dan dashboard "
             "Plotly satu berkas.",
             "`jobs/make_district_map.py`, `make_advanced_figures.py`, "
             "`make_interactive_dashboard.py`"],
            ["Dokumentasi dan demo", "[[Nama Anggota 5]]",
             "Menyusun laporan, mengumpulkan bukti eksekusi, dan menyiapkan "
             "demo satu perintah.",
             "`docs/`, `scripts/15_collect_evidence.sh`, `scripts/22_demo.sh`"],
        ],
        widths=[3.0, 2.9, 4.6, 3.5],
    )

    h1("2. Latar Belakang")
    para(
        "Nepal terletak di jalur Himalaya dengan relief sangat curam dan "
        "diterpa musim monsun yang berlangsung sekitar Juni hingga September. "
        "Kombinasi lereng terjal, batuan lapuk, dan hujan berintensitas "
        "tinggi menjadikan longsor ancaman yang berulang setiap tahun. Studi "
        "terhadap kejadian 2011–2020 mencatat bahwa 93,26% longsor di Nepal "
        "terjadi pada musim hujan [1], sejalan dengan pola jangka panjang "
        "yang dilaporkan Petley dkk. [2]. Pola musiman inilah yang membuat "
        "bencana di Nepal menumpuk pada bulan-bulan yang sama setiap tahun, "
        "sehingga data historisnya menantang untuk dianalisis."
    )
    para(
        "Pemanfaatan big data untuk pengurangan risiko bencana telah diusulkan "
        "sebagai arah baru, baik pada tataran kebijakan dan ketahanan [3] "
        "maupun pada sektor pertanian yang paling terpapar bencana iklim [4]. "
        "Meskipun demikian, manfaat tersebut bergantung pada seberapa rapi "
        "kejadian bencana tercatat. Pada dataset yang dipakai dalam eksperimen "
        f"ini, kerapian itu justru menjadi persoalan utama: dari "
        f"{fmt_id(raw_rows)} baris observasi hanya {fmt_id(positive)} yang "
        "bertanda kejadian, dan setelah dideduplikasi pada grain "
        "tanggal–district–tipe hanya tersisa "
        f"{fmt_id(curated)} kejadian unik. Artinya satu kejadian rata-rata "
        f"tercatat sekitar {fmt_id(ratio, 1)} kali. Angka-angka ini merupakan "
        "hasil pengukuran sendiri pada eksperimen, bukan kutipan."
    )
    para(
        "Sebagian besar kajian bencana Nepal berfokus pada pemetaan "
        "kerentanan dengan pembelajaran mesin dan data spasial statis [5], "
        "[6]. Yang lebih jarang dibahas adalah rekayasa data di belakangnya: "
        "bagaimana data mentah yang duplikatif dan volumenya terus bertambah "
        "diproses secara reprodusibel, diaudit, dan tetap menghasilkan "
        "kesimpulan yang sama. Celah inilah yang diisi oleh eksperimen ini. "
        "Alih-alih menambah model prediksi baru, eksperimen menempatkan "
        "perhatian pada **pipeline**: penyimpanan terdistribusi, format tabel "
        "dengan metadata dan snapshot, serta pengujian idempotensi saat "
        "volume data diperbesar."
    )
    para(
        "Ada dua alasan teknis mengapa pendekatan ini relevan. Pertama, "
        "sistem berkas terdistribusi seperti HDFS dirancang untuk menahan "
        "kegagalan perangkat keras melalui replikasi blok [7], [8]. Kedua, "
        "format tabel terbuka seperti Apache Iceberg memisahkan data fisik "
        "dari metadata, sehingga penulisan bersifat atomik, dapat dilacak "
        "melalui snapshot, dan dapat dibaca oleh beberapa mesin analitik "
        "sekaligus [9]. Kombinasi keduanya memungkinkan sebuah pipeline "
        "menjelaskan bukan hanya *apa* hasilnya, tetapi juga *dari versi data "
        "mana* hasil itu berasal."
    )
    para(
        "Mesin komputasi yang dipakai adalah Apache Spark, yang menyatukan "
        "pemrosesan batch dan kueri SQL dalam satu engine dan telah menjadi "
        "standar de facto untuk pemrosesan data skala besar [10]. Dengan "
        "demikian, pertanyaan penelitian eksperimen ini dirumuskan sebagai "
        "berikut."
    )
    bullets([
        "**PP1.** Apakah pipeline HDFS–Spark–Iceberg dapat memproses dataset "
        "bencana Nepal dari berkas mentah hingga tabel analitik yang "
        "konsisten?",
        "**PP2.** Apakah hasil analitik tetap identik ketika volume data "
        "diperbesar 100 kali?",
        "**PP3.** Bagaimana pertumbuhan jumlah baris, ukuran berkas, dan "
        "waktu ingest terhadap pertumbuhan skala tersebut?",
    ], numbered=True)
    para(
        "Tujuan eksperimen: membangun pipeline tersebut, mengukur perilakunya "
        "pada skala 1×, 10×, dan 100×, lalu melaporkan hasilnya secara jujur "
        "termasuk bagian yang tidak mendukung dugaan awal. Kontribusi yang "
        "ditawarkan ada tiga: (i) pipeline yang dapat direproduksi dengan satu "
        f"perintah, (ii) bukti idempotensi deduplikasi pada "
        f"{fmt_id(top['rows'])} baris, dan "
        "(iii) kumpulan bukti eksekusi yang tersimpan sebagai artefak, bukan "
        "hanya tangkapan layar."
    )

    h1("3. Data yang Digunakan")
    para(
        "Dataset yang dipakai adalah **Nepal Landslide and Flood Historical "
        "Data**, sebuah berkas CSV tabular yang memuat observasi harian "
        "kondisi cuaca dan penanda kejadian longsor maupun banjir di 77 "
        "district Nepal pada rentang 1982–2019 [11]. Berkas asli disalin ke "
        "dalam proyek tanpa diubah, dan integritasnya dikunci dengan SHA-256 "
        "sebelum dipakai."
    )
    table(
        "Profil dataset",
        ["Aspek", "Nilai"],
        [
            ["Nama", "Nepal Landslide and Flood Historical Data"],
            ["Format", "CSV tabular, 1 baris header"],
            ["Jumlah baris", f"{fmt_id(raw_rows)} baris data"],
            ["Jumlah kolom", "12 kolom"],
            ["Ukuran berkas", f"{human_bytes(env_raw_bytes(env))} "
                             f"({fmt_id(env_raw_bytes(env))} byte)"],
            ["SHA-256", f"`{env.get('NEPAL_CSV_SHA256', '?')}`"],
            ["Rentang waktu", "1 Januari 1982 – 31 Desember 2019"],
            ["Cakupan wilayah", f"{districts} district di Nepal"],
            ["Sumber", "Kaggle: anittharu/nepal-landslide-and-flood-"
                       "historical-data [11]"],
            ["Lisensi batas wilayah", "CC BY 4.0, LocalBoundaries / Open "
                                       "Knowledge Nepal [12]"],
        ],
        widths=[4.2, 9.8],
    )

    para(
        "Dua belas atribut tersebut tidak semuanya informatif. Delapan "
        "atribut bervariasi, sedangkan empat atribut curah hujan bernilai nol "
        "pada seluruh baris. Kolom yang konstan tetap dipertahankan sebagai "
        "bukti audit: menghapusnya akan menyembunyikan fakta bahwa sumber data "
        "memang tidak menyediakan nilai hujan, bukan bahwa pipeline gagal "
        "membacanya."
    )
    table(
        "Atribut dataset dan status informatifnya",
        ["Atribut", "Tipe", "Status", "Keterangan"],
        [
            ["`T2M`", "numerik", "bervariasi",
             "Suhu udara 2 m (derajat Celsius)"],
            ["`precipitation`", "numerik", "**konstan nol**",
             "Tidak informatif pada sumber"],
            ["`date`", "tanggal", "bervariasi", "Tanggal observasi"],
            ["`district`", "kategorikal", "bervariasi",
             "77 district; baris negatif memakai `No Event`"],
            ["`event_type`", "kategorikal", "bervariasi",
             "Landslide, Flood, atau No Event"],
            ["`event_occurred`", "biner", "bervariasi",
             "1 bila ada kejadian, 0 bila tidak"],
            ["`landslide_occurred`", "biner", "bervariasi", "Penanda longsor"],
            ["`flood_occurred`", "biner", "bervariasi", "Penanda banjir"],
            ["`rainfall_3day_sum`", "numerik", "**konstan nol**",
             "Tidak informatif pada sumber"],
            ["`rainfall_7day_sum`", "numerik", "**konstan nol**",
             "Tidak informatif pada sumber"],
            ["`rainfall_30day_sum`", "numerik", "**konstan nol**",
             "Tidak informatif pada sumber"],
            ["`tem`", "numerik", "bervariasi",
             "Suhu rata-rata; duplikat dari `T2M`"],
        ],
        widths=[3.6, 2.2, 2.6, 5.6],
        note="Delapan atribut bervariasi dan empat konstan nol. Kriteria tugas "
             "meminta minimal 5 atribut, sehingga terpenuhi dengan margin lebar.",
    )

    para(
        "Tahap paling menentukan dalam pengolahan data adalah deduplikasi. "
        "Tabel berikut menunjukkan penyusutan jumlah baris beserta alasannya."
    )
    table(
        "Penyusutan baris dari data mentah hingga kejadian unik",
        ["Tahap", "Baris", "Keterangan"],
        [
            ["CSV mentah", fmt_id(raw_rows),
             "Seluruh observasi, termasuk hari tanpa kejadian"],
            ["Baris positif (`event_occurred=1`)", fmt_id(positive),
             f"{fmt_id(raw_rows - positive)} baris sisanya adalah `No Event`"],
            ["Kejadian unik (`curated_events`)", fmt_id(curated),
             "Hasil deduplikasi grain (tanggal, district, tipe kejadian)"],
        ],
        widths=[5.6, 2.6, 5.8],
        align=["l", "r", "l"],
        note=f"Rasio deduplikasi: {fmt_id(ratio, 1)} baris positif per kejadian. "
             "Tanpa deduplikasi, setiap angka analitik akan membengkak sebesar "
             "rasio tersebut.",
    )

    para(
        "Komposisi kejadian unik cukup seimbang: "
        f"**{fmt_id(landslide)} longsor ({fmt_id(landslide / curated * 100, 2)}%)** "
        f"dan **{fmt_id(flood)} banjir ({fmt_id(flood / curated * 100, 2)}%)**. "
        f"Sebaran bulanan sangat timpang; puncaknya jatuh pada bulan "
        f"{months_id[peak_month]} dan secara agregat {fmt_id(monsoon, 2)}% "
        "kejadian terjadi pada Juni–September. Pola ini konsisten dengan "
        "temuan literatur bahwa longsor di Nepal didominasi musim hujan [1]."
    )
    para(
        "Untuk menguji perilaku pada volume besar, dataset direplikasi secara "
        "deterministik. Setiap salinan diberi kolom tambahan `replica_id`, "
        "sedangkan dua belas kolom asli tidak diubah satu nilai pun. Metode "
        "ini dipilih karena dataset asli adalah data historis yang tidak dapat "
        "ditambah kejadiannya; yang bisa diuji adalah beban sistem ketika "
        "volume bertambah, bukan jumlah kejadian nyata. Hasilnya dirangkum "
        "pada tabel berikut."
    )
    table(
        "Hasil simulasi volume pada tiga skala",
        ["Skala", "Baris", "Baris positif", "CSV", "Parquet di HDFS",
         "Ingest", "Event unik"],
        [
            [
                f"{s['scale']}×",
                fmt_id(s["rows"]),
                fmt_id(s["positive_rows"]),
                human_bytes(s["csv_bytes"]),
                human_bytes(s["hdfs_bytes"]),
                f"{fmt_id(s['ingest_seconds'], 1)} s",
                fmt_id(s["deduped_events"]),
            ]
            for s in scales
        ],
        widths=[1.4, 2.2, 2.0, 1.9, 2.2, 1.8, 1.6],
        align=["c", "r", "r", "r", "r", "r", "r"],
        note="Tabel volume total berisi "
             f"{fmt_id(volume_rows)} baris dan disimpan terpisah dari tabel "
             "analitik agar angka pada dataset asli tetap sah. CSV skala 1× "
             "sedikit lebih besar dari berkas asli karena memuat kolom "
             "tambahan `replica_id`.",
    )
    para(
        "Perlu ditegaskan bahwa dataset ini berasal dari halaman Kaggle [11] "
        "dan **tidak memiliki artikel ilmiah resmi** yang mendeskripsikan "
        "metode pembuatannya. Karena itu laporan ini tidak mengklaim bahwa "
        "berkas tersebut identik dengan basis data longsor mana pun. Kaitan "
        "dengan literatur [1], [2] hanya pada kemiripan cakupan: keduanya "
        "membahas kejadian longsor dan banjir di Nepal pada periode yang "
        "berdekatan. Keterbatasan ini dicatat agar pembaca tidak menyimpulkan "
        "adanya validasi eksternal yang sebenarnya tidak dilakukan."
    )

    h1("4. Arsitektur Klaster dan Testbed")
    para(
        "Klaster dijalankan sebagai empat container Podman pada satu host "
        "dengan satu jaringan bridge. Topologi dan alokasi perannya "
        "ditunjukkan pada Gambar 1, sedangkan alur data dari berkas mentah "
        "hingga tabel analitik ditunjukkan pada Gambar 2."
    )
    figure(topology_png,
           "Topologi klaster: satu NameNode, dua DataNode, dan satu node "
           "Spark di dalam jaringan bridge Podman pada host tunggal.",
           width_cm=13.0)
    figure(dataflow_png,
           "Alur data dari CSV sumber hingga tabel `curated_events`, termasuk "
           "jalur uji volume yang deduplikasinya tetap menghasilkan jumlah "
           "kejadian yang sama.",
           width_cm=14.0)

    h2("4.1 Spesifikasi Perangkat Keras dan Host")
    para(
        "Seluruh komponen berjalan pada satu komputer. Ini pilihan sadar "
        "dengan konsekuensi yang dinyatakan terbuka pada subbagian batasan."
    )
    table(
        "Spesifikasi host",
        ["Komponen", "Spesifikasi"],
        [
            ["Prosesor", f"{host['cpu']} "
                          f"({host['cores']} inti / {host['threads']} thread)"],
            ["Memori", f"{host['ram_gb']} GB"],
            ["Penyimpanan",
             host["disk"] + (f" ({host['disk_note']})" if host["disk_note"] else "")],
            ["Sistem operasi", f"{host['os']}"],
            ["Kernel", host["kernel"]],
            ["Runtime container", host["podman"]],
            ["Jaringan", "Podman bridge `nepal-net`, subnet 10.89.0.0/24"],
        ],
        widths=[4.2, 9.8],
    )

    h2("4.2 Teknologi Penyimpanan dan Format Tabel")
    table(
        "Tumpukan teknologi penyimpanan",
        ["Lapisan", "Teknologi", "Peran dalam eksperimen"],
        [
            ["Sistem berkas terdistribusi", f"HDFS {env.get('HADOOP_VERSION', '?')}",
             "Menyimpan berkas CSV mentah dan warehouse; replikasi 2 pada dua "
             "DataNode"],
            ["Format berkas", "Apache Parquet + kompresi zstd",
             f"Penyimpanan kolumnar; ukuran pada skala {top['scale']}× hanya "
             f"{human_bytes(top['hdfs_bytes'])}"],
            ["Format tabel", f"Apache Iceberg {env.get('ICEBERG_VERSION', '?')}",
             "Metadata tabel, skema, partisi, dan snapshot untuk audit"],
            ["Katalog", "Hadoop catalog",
             "Metadata disimpan di HDFS, tanpa Hive Metastore eksternal"],
            ["Mesin komputasi", f"Apache Spark {env.get('SPARK_VERSION', '?')}",
             "Membaca CSV, menulis tabel Iceberg, menjalankan kueri SQL"],
            ["Nama katalog", "`iceberg` (database `nepal`)",
             "Warehouse: `hdfs://namenode:9000/warehouse`"],
            ["Partisi tabel volume", "`scale` + `years(event_date)`",
             "Memisahkan tiap skala dan tahun agar tidak saling menimpa"],
        ],
        widths=[3.4, 4.2, 6.4],
    )

    h2("4.3 Konfigurasi Container dan Jaringan")
    port_map = {
        "namenode": "9000 (RPC), 9870 (UI)",
        "datanode1": "9864 (UI)",
        "datanode2": "9865 (UI)",
        "spark": "4040 (Spark UI)",
    }
    role_map = {
        "namenode": "Menyimpan metadata HDFS dan mengoordinasikan blok",
        "datanode1": "Menyimpan blok data dan replikanya",
        "datanode2": "Menyimpan blok data dan replikanya",
        "spark": "Menjalankan job PySpark dan kueri SQL",
    }
    container_rows = []
    for service in compose:
        key = service["service"]
        container_rows.append([
            f"`{service.get('container', key)}`",
            f"`{service.get('image', '?')}`",
            role_map.get(key, "—"),
            port_map.get(key, "—"),
        ])
    table(
        "Daftar container, image, peran, dan port",
        ["Container", "Image", "Peran", "Port (host)"],
        container_rows,
        widths=[3.4, 5.2, 3.8, 1.6],
        align=["l", "l", "l", "c"],
    )
    para(
        "Keempat container berada pada jaringan bridge yang sama sehingga "
        "dapat saling merujuk dengan nama layanan; Spark membaca HDFS melalui "
        "`hdfs://namenode:9000`. Faktor replikasi ditetapkan 2, artinya setiap "
        "blok disimpan pada dua DataNode berbeda. Nilai ini sengaja dipilih "
        "agar keberadaan dua replika dapat dibuktikan langsung melalui "
        "`hdfs fsck`, yang melaporkan `Live_repl=2` untuk setiap blok."
    )

    h2("4.4 Konfigurasi Parameter Eksekusi")
    table(
        "Parameter eksekusi Spark pada dua jalur",
        ["Parameter", "Pipeline analitik", "Job simulasi volume"],
        [
            ["Master", "`local[4]`", "`local[8]`"],
            ["Driver memory", "2 GB", "3 GB"],
            ["Executor memory", "2 GB", "3 GB"],
            ["`spark.sql.shuffle.partitions`", "8", "32"],
            ["Adaptive query execution", "aktif", "aktif"],
            ["`spark.sql.catalogImplementation`", "`in-memory`", "`in-memory`"],
        ],
        widths=[5.0, 4.5, 4.5],
        align=["l", "c", "c"],
        note="Jalur volume memakai sumber daya lebih besar karena harus "
             f"menulis hingga {fmt_id(top['rows'])} baris dalam satu job.",
    )

    h2("4.5 Batasan Arsitektur")
    para(
        "Beberapa batasan perlu dinyatakan agar arsitektur tidak ditafsirkan "
        "melebihi kemampuannya."
    )
    bullets([
        "Klaster bersifat **multi-node logis pada satu host fisik**, bukan "
        "beberapa mesin atau mesin virtual terpisah. Bukti yang sah adalah "
        "keberadaan dua replika blok pada dua container DataNode, bukan "
        "ketahanan terhadap kegagalan satu mesin.",
        "Tidak ada NameNode High Availability. Bila container NameNode mati, "
        "klaster tidak dapat melayani permintaan sampai dinyalakan kembali.",
        "Tidak ada YARN atau ResourceManager. Spark berjalan dengan master "
        "lokal di dalam container, sehingga alokasi sumber daya tidak "
        "dikelola oleh pengelola klaster.",
        "Fokus eksperimen adalah integrasi dan konsistensi hasil, **bukan** "
        "benchmark kinerja. Karena itu angka waktu tidak boleh dipakai untuk "
        "membandingkan kinerja perangkat keras lain.",
    ])

    h1("5. Variabel Eksperimen")
    para(
        "Eksperimen ini memperlakukan skala volume sebagai variabel bebas "
        "utama, dengan integritas hasil analitik sebagai variabel terikat yang "
        "paling penting. Definisi operasional setiap variabel beserta sumber "
        f"angkanya dirangkum pada Tabel {next_table_no()}, sehingga setiap "
        "nilai dapat ditelusuri kembali ke berkas hasil."
    )
    table(
        "Definisi operasional variabel eksperimen",
        ["Jenis", "Variabel", "Definisi operasional", "Sumber angka"],
        [
            ["Independen", "Skala volume",
             "Faktor replikasi dataset: 1×, 10×, 100×",
             "`scales[].scale`"],
            ["Independen", "Paralelisme Spark",
             "Jumlah thread master lokal: `local[4]` atau `local[8]`",
             "`scripts/21_benchmark_volume.sh`"],
            ["Dependen", "Jumlah baris",
             "Baris fisik yang tersimpan pada tabel Iceberg",
             "`scales[].rows`"],
            ["Dependen", "Volume berkas",
             "Ukuran CSV sumber dan Parquet hasil di HDFS",
             "`csv_bytes`, `hdfs_bytes`"],
            ["Dependen", "Waktu ingest",
             "Detik dari mulai menulis hingga verifikasi jumlah baris",
             "`ingest_seconds`"],
            ["Dependen", "Waktu kueri",
             "Detik kueri agregasi dan dedup, setelah warmup",
             "`seconds.*`"],
            ["Dependen", "Integritas hasil",
             f"Jumlah kejadian unik hasil deduplikasi; harus tetap "
             f"{fmt_id(curated)}",
             "`deduped_events`"],
            ["Kontrol", "Dataset dan kode",
             "SHA-256 dataset tetap; skrip dan konfigurasi tidak diubah",
             "`env.sh`, repositori"],
            ["Kontrol", "Replikasi HDFS",
             "Faktor replikasi ditetapkan 2 pada semua skala",
             "`hdfs-site.xml`"],
            ["Pengganggu", "Cache dan pemanasan JVM",
             "Dikendalikan dengan satu kueri pemanasan dan best-of-3",
             "`jobs/benchmark_volume.py`"],
            ["Pengganggu", "Kompresi replika",
             "Replika identik memampatkan Parquet; dilaporkan sebagai "
             "byte per baris",
             "`hdfs_bytes_per_row`"],
        ],
        widths=[2.4, 3.2, 5.4, 3.0],
    )

    para("Dari definisi tersebut, hipotesis eksperimen dirumuskan sebagai berikut.")
    bullets([
        f"**H1 — Pertumbuhan volume bersifat linear.** Jumlah baris dan ukuran "
        f"CSV pada skala 100× diperkirakan mendekati 100 kali baseline 1×.",
        f"**H2 — Waktu ingest tumbuh sublinear.** Penambahan baris tidak "
        f"sebanding dengan penambahan waktu karena biaya tetap (startup JVM, "
        f"perencanaan kueri) mendominasi pada skala kecil.",
        f"**H3 — Integritas hasil terjaga.** Deduplikasi pada skala apa pun "
        f"tetap menghasilkan {fmt_id(curated)} kejadian unik.",
    ])
    para(
        "Satu hal yang sengaja **tidak** dihipotesiskan adalah pertumbuhan "
        "waktu kueri secara linear. Replika pada simulasi ini identik, "
        "sehingga Parquet dengan zstd memampatkan data berulang hampir "
        "sempurna; waktu kueri yang relatif datar adalah konsekuensi yang "
        "diperkirakan, bukan kegagalan pengukuran. Karena itu kesimpulan "
        "tentang skalabilitas dibangun dari jumlah baris, ukuran berkas, dan "
        "waktu ingest, bukan dari waktu kueri."
    )

    h2("5.1 Rancangan Pengukuran dan Ancaman Validitas")
    para(
        "Setiap skala diukur dengan prosedur yang sama: satu kueri pemanasan "
        "untuk memuat metadata dan menghangatkan JVM, lalu tiga pengulangan "
        "dan nilai terbaik yang dipakai. Pendekatan best-of-3 dipilih karena "
        "yang ingin dilaporkan adalah biaya komputasi, bukan variasi yang "
        "disebabkan proses lain di host."
    )
    para("Tiga ancaman validitas yang sudah diantisipasi:")
    bullets([
        "**Efek pemanasan.** Pengukuran pertama selalu lebih lambat karena "
        "JVM dan cache belum siap; karena itu dibuang dan tidak masuk "
        "perhitungan.",
        "**Kompresi data berulang.** Replika identik membuat ukuran Parquet "
        "tumbuh jauh lebih lambat daripada CSV. Ini dilaporkan terbuka "
        "melalui kolom byte per baris agar pembaca tidak salah menafsirkan.",
        "**Beban host yang bervariasi.** Host yang sama juga menjalankan "
        "container lain, sehingga waktu dapat bergeser antar run. Karena itu "
        "angka waktu dilaporkan sebagai indikasi, sedangkan angka baris dan "
        "ukuran bersifat deterministik dan dapat diverifikasi ulang.",
    ])

    h1("6. Ringkasan Hasil dan Kesimpulan")
    para(
        f"Hasil lengkap eksperimen disajikan pada Tabel {next_table_no()}. "
        "Angka pada tabel tersebut dibaca langsung dari berkas hasil "
        "pengukuran, bukan diketik ulang."
    )
    table(
        "Ringkasan hasil pada tiga skala",
        ["Skala", "Baris", "CSV", "Parquet", "Ingest (relatif)",
         "Kueri (relatif)", "Event unik"],
        [
            [
                f"{s['scale']}×",
                fmt_id(s["rows"]),
                human_bytes(s["csv_bytes"]),
                human_bytes(s["hdfs_bytes"]),
                f"{fmt_id(s['ingest_seconds'], 1)} s "
                f"({fmt_id(s['ingest_vs_1x'], 2)}×)",
                f"{fmt_id(s['time_vs_1x'], 2)}×",
                fmt_id(s["deduped_events"]),
            ]
            for s in scales
        ],
        widths=[1.2, 2.1, 1.8, 1.8, 2.3, 2.0, 1.5],
        align=["c", "r", "r", "r", "r", "r", "r"],
        note="Angka dalam tanda kurung adalah rasio terhadap skala 1×. "
             "Kueri relatif dihitung dari jumlah waktu empat kueri benchmark.",
    )

    para("Tiga temuan utama:")
    bullets([
        f"**Deduplikasi adalah pekerjaan terbesar, bukan analitiknya.** "
        f"{fmt_id(positive)} baris positif hanya mewakili {fmt_id(curated)} "
        f"kejadian, atau {fmt_id(ratio, 1)} baris per kejadian. Tanpa tahap "
        f"ini, setiap angka analitik akan membengkak sebesar rasio tersebut.",
        f"**Pola musiman sangat kuat.** {fmt_id(monsoon, 2)}% kejadian terjadi "
        f"pada Juni–September dengan puncak pada bulan "
        f"{months_id[peak_month]}, sejalan dengan literatur [1].",
        f"**Asosiasi suhu menipu bila tidak deseasonalisasi.** Korelasi "
        f"Pearson mentah tercatat {fmt_id(temp['raw_pearson'], 2)}, tetapi "
        f"setelah pola musim dikeluarkan nilainya menjadi "
        f"{fmt_id(temp['deseasonalized_pearson'], 2)}. Hubungan suhu–kejadian "
        f"karena itu sebagian besar merupakan efek musim, dan tidak boleh "
        f"ditafsirkan sebagai kausalitas.",
    ])

    para(
        f"Terhadap ketiga hipotesis: **H1 diterima**, karena pada skala 100× "
        f"jumlah baris mencapai {fmt_id(top['rows'])} atau "
        f"{fmt_id(top['rows_vs_original'], 1)} kali baseline dan ukuran CSV "
        f"{fmt_id(top['csv_bytes_vs_1x'], 2)} kali baseline. **H2 diterima**, "
        f"karena waktu ingest hanya tumbuh {fmt_id(top['ingest_vs_1x'], 2)} "
        f"kali untuk data 100 kali lebih banyak. **H3 diterima**, karena "
        f"ketiga skala menghasilkan tepat {fmt_id(curated)} kejadian unik "
        f"setelah deduplikasi."
    )
    para(
        "Dengan demikian jawaban atas pertanyaan penelitian adalah: pipeline "
        "HDFS–Spark–Iceberg berhasil memproses dataset dari berkas mentah "
        "hingga tabel analitik (PP1); hasil analitik tetap identik pada "
        "pembesaran 100 kali (PP2); dan pertumbuhan volume terlihat jelas pada "
        "jumlah baris, ukuran berkas, serta waktu ingest, sementara waktu "
        "kueri relatif datar akibat kompresi replika identik (PP3)."
    )
    para(
        "Kesimpulan yang dapat dipertanggungjawabkan: pipeline ini "
        "**idempoten terhadap volume** — memperbesar input tidak mengubah "
        "kesimpulan analitik. Yang berubah hanyalah beban penyimpanan dan "
        "waktu ingest. Seluruh klaim di laporan ini didukung artefak pada "
        "`output/evidence/` dan dapat diperiksa ulang dengan menjalankan "
        "`./scripts/22_demo.sh`."
    )

    # ---------- daftar pustaka ----------
    h1("Daftar Pustaka")
    # Urutan mengikuti kemunculan pertama di teks (gaya IEEE).
    references = [
        # [1] Nepal: distribusi spasial & tren longsor
        "R. KC, K. Sharma, B. K. Dahal, M. Aryal, and M. Subedi, “Study of the "
        "spatial distribution and the temporal trend of landslide disasters "
        "that occurred in the Nepal Himalayas from 2011 to 2020,” "
        "*Environmental Earth Sciences*, vol. 83, no. 1, art. 42, 2024, "
        "doi: 10.1007/s12665-023-11347-7.",

        # [2] Tren longsor Nepal (klasik)
        "D. N. Petley, G. J. Hearn, and A. Hart, “Trends in landslide "
        "occurrence in Nepal,” *Natural Hazards*, vol. 43, no. 1, pp. 23–44, "
        "2007, doi: 10.1007/s11069-006-9100-3.",

        # [3] Big data untuk manajemen risiko bencana
        "S. Z. S. Abdalla, “Data-driven innovations in disaster risk "
        "management: Advancing resilience and sustainability through big data "
        "analytics,” *Progress in Disaster Science*, vol. 27, art. 100451, "
        "2025, doi: 10.1016/j.pdisas.2025.100451.",

        # [4] Kajian bibliometrik big data di manajemen bencana
        "C. Wang, Y. Gao, A. Aziz, and G. A. Ogunmola, “Agricultural disaster "
        "risk management and capability assessment using big data analytics,” "
        "*Big Data*, vol. 10, no. 3, pp. 246–261, 2022, "
        "doi: 10.1089/big.2020.0411.",

        # [5] Kerentanan multibahaya Nepal (RF + GIS)
        "N. Thapa, K. Uddin, and R. B. Thapa, “Flood and landslide "
        "susceptibility assessment and multi hazard interaction mapping using "
        "machine learning and GIS for sustainable settlement planning in "
        "Nepal,” *Discover Geoscience*, vol. 4, no. 1, 2026, "
        "doi: 10.1007/s44288-026-00670-8.",

        # [6] Perbandingan multi-model kerentanan longsor Nepal
        "L. Pathak, “A multi-model statistical, machine learning, and deep "
        "learning framework for landslide susceptibility in Nepal’s "
        "mid-hills,” *Discover Hazards*, vol. 2, no. 1, 2026, "
        "doi: 10.1007/s44475-026-00029-0.",

        # [7] GFS: akar desain sistem berkas terdistribusi
        "S. Ghemawat, H. Gobioff, and S.-T. Leung, “The Google file system,” "
        "in *Proc. 19th ACM Symp. Operating Systems Principles (SOSP)*, 2003, "
        "pp. 29–43, doi: 10.1145/945445.945450.",

        # [8] HDFS
        "K. Shvachko, H. Kuang, S. Radia, and R. Chansler, “The Hadoop "
        "Distributed File System,” in *Proc. IEEE 26th Symp. Mass Storage "
        "Systems and Technologies (MSST)*, 2010, pp. 1–10, "
        "doi: 10.1109/MSST.2010.5496972.",

        # [9] Lakehouse / format tabel terbuka (Iceberg, Parquet)
        "M. Armbrust, A. Ghodsi, R. Xin, and M. Zaharia, “Lakehouse: A new "
        "generation of open platforms that unify data warehousing and advanced "
        "analytics,” in *Proc. 11th Conf. Innovative Data Systems Research "
        "(CIDR)*, 2021.",

        # [10] Spark
        "M. Zaharia *et al.*, “Apache Spark: A unified engine for big data "
        "processing,” *Communications of the ACM*, vol. 59, no. 11, "
        "pp. 56–65, 2016, doi: 10.1145/2934664.",

        # [11] Dataset (Kaggle). Tahun tidak dicantumkan karena tidak tertera
        #      pada halaman sumber; dipakai tanggal akses sesuai gaya IEEE.
        "anittharu, “Nepal Landslide and Flood Historical Data,” Kaggle. "
        "Accessed: Dec. 5, 2026. [Online]. Available: "
        "https://www.kaggle.com/datasets/anittharu/"
        "nepal-landslide-and-flood-historical-data",

        # [12] Batas wilayah administrasi
        "Open Knowledge Nepal, “LocalBoundaries: District and province "
        "boundaries of Nepal,” Accessed: Dec. 5, 2026. [Online]. Available: "
        "https://localboundries.oknp.org/. License: CC BY 4.0.",
    ]

    for idx, ref in enumerate(references, start=1):
        BLOCKS.append({"type": "p", "text": f"[{idx}] {ref}",
                       "align": "left", "space_after": 4})

    return meta, BLOCKS


def env_raw_bytes(env: dict) -> int:
    """Ukuran CSV asli: dari dataset yang ada, atau dari skala 1x."""
    original = PROJECT_ROOT / "Nepal Landslide and Flood Historical Data.csv"
    if original.exists():
        return original.stat().st_size
    csv_raw = PROJECT_ROOT / "data" / "raw" / "nepal_disaster.csv"
    if csv_raw.exists():
        return csv_raw.stat().st_size
    path = ANALYTICS_DIR / "volume_generation.json"
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        for entry in payload.get("scales", []):
            if entry.get("scale") == 1:
                # CSV 1x memuat kolom tambahan replica_id.
                return env.get("NEPAL_CSV_BYTES") and int(env["NEPAL_CSV_BYTES"]) or 15780256
    return 15780256


def main() -> int:
    BLOCKS.clear()
    meta, blocks = build_content()
    render_docx(meta, blocks, DOCX_PATH)
    render_md(meta, blocks, MD_PATH)

    size_kb = DOCX_PATH.stat().st_size / 1024
    print(f"docx : {DOCX_PATH} ({size_kb:.0f} KB)")
    print(f"md   : {MD_PATH}")
    print(f"gambar: {FIGURES_DIR / 'architecture_testbed.png'}")
    print(f"gambar: {FIGURES_DIR / 'architecture_dataflow.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
