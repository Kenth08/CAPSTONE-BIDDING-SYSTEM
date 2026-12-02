"""Render the submission Markdown files to branded PDFs with fpdf2."""
import re
import sys
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

ROOT = Path(sys.argv[1])
SRC = ROOT / "docs" / "submission"
OUT = SRC / "pdf"
OUT.mkdir(exist_ok=True)
LOGO = ROOT / "frontend" / "public" / "email-logo.png"
SHOTS = SRC / "screenshots"


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
FONTS = Path("C:/Windows/Fonts")

GREEN = (16, 185, 129)
DARK = (10, 15, 30)
MUTED = (100, 116, 139)
TEXT = (30, 41, 59)


def clean(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)   # links -> text
    text = text.replace("`", "")
    text = text.replace("__", "_")  # avoid fpdf italic marker collisions
    return text


class Doc(FPDF):
    def __init__(self, title):
        super().__init__(format="A4")
        self.doc_title = title
        self.set_margins(20, 20, 20)
        self.set_auto_page_break(True, 22)
        self.add_font("Body", "", FONTS / "segoeui.ttf")
        self.add_font("Body", "B", FONTS / "segoeuib.ttf")
        self.add_font("Body", "I", FONTS / "segoeuii.ttf")
        self.add_font("Body", "BI", FONTS / "segoeuiz.ttf")
        self.add_font("Mono", "", FONTS / "consola.ttf")
        self.cover = True

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, f"Procurechain  ·  {self.doc_title}", align="L")
        self.set_draw_color(*GREEN)
        self.set_line_width(0.6)
        self.line(20, 17, 190, 17)
        self.ln(10)

    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-14)
        self.set_font("Body", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, f"Page {self.page_no() - 1}", align="C")

    def cover_page(self, title, subtitle):
        self.add_page()
        self.set_fill_color(*DARK)
        self.rect(0, 0, 210, 297, "F")
        self.set_fill_color(*GREEN)
        self.rect(0, 118, 210, 3, "F")
        if LOGO.exists():
            self.image(str(LOGO), x=20, y=40, w=26)
        self.set_text_color(255, 255, 255)
        self.set_xy(20, 75)
        self.set_font("Body", "B", 26)
        self.multi_cell(170, 12, title)
        self.set_x(20)
        self.set_font("Body", "", 13)
        self.set_text_color(203, 213, 225)
        self.multi_cell(170, 7, subtitle)
        self.set_xy(20, 135)
        self.set_font("Body", "", 11)
        lines = [
            "Procurechain: E-Procurement Blockchain System",
            "Transparent public procurement, anchored on the blockchain",
            "",
            "Hosted system: https://eprocurement.dpdns.org",
            "Repository: https://github.com/Kenth08/CAPSTONE-BIDDING-SYSTEM",
            "",
            "Group: «Group number»",
            "Members: Kenth Charles Repollo, Jeff Mico Guerra, Kurt John Philip Pacia",
            "Davao del Norte State College · IT415 · BSIT 4C · A.Y. 2026–2027",
        ]
        for line in lines:
            self.set_x(20)
            self.cell(170, 7, line, new_x="LMARGIN", new_y="NEXT")
        self.cover = False

    # ── blocks ──
    def heading(self, level, text):
        sizes = {1: 18, 2: 14, 3: 12}
        if level <= 2 and self.get_y() > 240:
            self.add_page()
        self.ln(4 if level > 1 else 2)
        self.set_font("Body", "B", sizes.get(level, 11))
        self.set_text_color(*(DARK if level > 1 else GREEN))
        self.multi_cell(0, 7 if level > 1 else 9, clean(text), markdown=True, align="L")
        if level <= 2:
            self.set_draw_color(226, 232, 240)
            self.set_line_width(0.3)
            self.line(20, self.get_y() + 1, 190, self.get_y() + 1)
            self.ln(3)
        else:
            self.ln(1)

    def para(self, text, size=10, color=TEXT, indent=0, style=""):
        self.set_font("Body", style, size)
        self.set_text_color(*color)
        self.set_x(20 + indent)
        self.multi_cell(170 - indent, 5.4, clean(text), markdown=True, align="L")
        self.ln(1.5)

    def bullet(self, marker, text, indent=0):
        self.set_font("Body", "", 10)
        self.set_text_color(*TEXT)
        x = 22 + indent
        self.set_x(x)
        self.cell(6, 5.4, marker)
        self.multi_cell(170 - (x - 20) - 6, 5.4, clean(text), markdown=True, align="L")
        self.ln(0.6)

    def quote(self, text):
        y = self.get_y()
        self.set_fill_color(236, 253, 245)
        self.set_font("Body", "I", 9.5)
        self.set_text_color(4, 120, 87)
        self.set_x(24)
        self.multi_cell(164, 5.2, clean(text), markdown=True, fill=True)
        self.set_draw_color(*GREEN)
        self.set_line_width(1)
        self.line(21, y, 21, self.get_y())
        self.ln(2)

    def screenshot(self, label):
        image = SHOTS / f"{slug(label)}.png"
        if image.exists():
            from PIL import Image
            with Image.open(image) as im:
                ratio = im.height / im.width
            w = 160 if ratio < 0.8 else 110
            h = w * ratio
            if self.get_y() + h + 10 > 275:
                self.add_page()
            x = 20 + (170 - w) / 2
            y = self.get_y() + 1
            self.image(str(image), x=x, y=y, w=w)
            self.set_draw_color(203, 213, 225)
            self.set_line_width(0.3)
            self.rect(x, y, w, h)
            self.set_xy(20, y + h + 1.5)
            self.set_font("Body", "I", 8.5)
            self.set_text_color(*MUTED)
            self.multi_cell(170, 4.5, f"Figure: {label[0].upper() + label[1:]}", align="C")
            self.ln(3)
            return
        if self.get_y() > 245:
            self.add_page()
        y = self.get_y() + 1
        self.set_draw_color(148, 163, 184)
        self.set_line_width(0.3)
        self.set_dash_pattern(dash=2, gap=1.5)
        self.rect(30, y, 150, 28)
        self.set_dash_pattern()
        self.set_xy(30, y + 10)
        self.set_font("Body", "I", 9)
        self.set_text_color(*MUTED)
        self.multi_cell(150, 5, f"Insert screenshot: {label}", align="C")
        self.set_y(y + 31)

    def code(self, lines):
        self.set_fill_color(241, 245, 249)
        self.set_font("Mono", "", 8.5)
        self.set_text_color(*TEXT)
        for line in lines:
            self.set_x(22)
            self.cell(166, 4.6, line, fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def table_block(self, rows):
        header, body = rows[0], rows[1:]
        n = len(header)
        lengths = [max(len(clean(r[i])) if i < len(r) else 0 for r in rows) for i in range(n)]
        total = sum(min(max(l, 6), 70) for l in lengths)
        widths = [min(max(l, 6), 70) / total * 170 for l in lengths]
        self.set_font("Body", "", 8.5)
        self.set_text_color(*TEXT)
        self.set_draw_color(203, 213, 225)
        self.set_line_width(0.2)
        self.set_fill_color(241, 245, 249)
        head_style = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=DARK)
        with self.table(col_widths=widths, headings_style=head_style, line_height=4.8,
                        text_align="LEFT", markdown=True, padding=1.6,
                        cell_fill_color=(241, 245, 249), cell_fill_mode="ROWS") as table:
            for r in [header] + body:
                row = table.row()
                for i in range(n):
                    row.cell(clean(r[i]) if i < len(r) else "")
        self.ln(3)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def render(md_name, pdf_name, title, subtitle):
    raw = (SRC / md_name).read_text(encoding="utf-8").splitlines()
    lines = []
    for ln in raw:
        st = ln.strip()
        is_cont = (ln.startswith("  ") and st and not re.match(r"^(\d+\. |- |\* |\||\[Screenshot)", st)
                   and lines and re.match(r"^\s*(\d+\. |- |\* )", lines[-1]))
        if is_cont:
            lines[-1] = lines[-1].rstrip() + " " + st
        else:
            lines.append(ln)
    pdf = Doc(title)
    pdf.cover_page(title, subtitle)
    pdf.add_page()
    i, para = 0, []

    def flush():
        if para:
            pdf.para(" ".join(para))
            para.clear()

    first_h1 = True
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            flush()
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            pdf.code(block)
        elif s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            flush()
            rows = [split_row(s)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            pdf.table_block(rows)
            continue
        elif s.startswith("#"):
            flush()
            level = len(s) - len(s.lstrip("#"))
            text = s.lstrip("#").strip()
            if level == 1 and first_h1:
                first_h1 = False   # the title is on the cover
            else:
                pdf.heading(level, text)
        elif s.startswith(">"):
            flush()
            q = [s.lstrip("> ").strip()]
            while i + 1 < len(lines) and lines[i + 1].strip().startswith(">"):
                i += 1
                q.append(lines[i].strip().lstrip("> ").strip())
            pdf.quote(" ".join(x for x in q if x))
        elif s == "---":
            flush()
        elif re.match(r"^\[Screenshot", s):
            flush()
            for label in re.findall(r"\[Screenshot[s]?:?\s*([^\]]*)\]", s):
                pdf.screenshot(label)
        elif re.match(r"^(- \[[ x]\] |- |\* )", s):
            flush()
            indent = (len(line) - len(line.lstrip())) * 2
            text = re.sub(r"^(- \[[ x]\] |- |\* )", "", s)
            marker = "[  ]" if s.startswith("- [") else "•"
            pdf.bullet(marker, text, indent)
        elif re.match(r"^\d+\. ", s):
            flush()
            num, text = s.split(". ", 1)
            indent = (len(line) - len(line.lstrip())) * 2
            pdf.bullet(f"{num}.", text, indent)
        elif not s:
            flush()
        elif s.startswith("**"):
            flush()
            pdf.para(s)
        else:
            para.append(s)
        i += 1
    flush()
    pdf.set_title(title)
    pdf.set_author("E-Procurement Blockchain System")
    pdf.output(str(OUT / pdf_name))
    print("wrote", OUT / pdf_name, pdf.page_no(), "pages")


render("USER_MANUAL.md", "UserManual.pdf", "System User Manual",
       "Step-by-step guide for every role and feature")
render("FEATURE_EVIDENCE.md", "FeatureEvidence.pdf", "Feature Implementation Evidence",
       "Section I required features mapped to source code and tests")
render("LMS_SUBMISSION.md", "LMS_Submission.pdf", "Final Submission Details",
       "LMS submission form, proof of implementation and test accounts")
render("DEMO_VIDEO_SCRIPT.md", "DemoVideoScript.pdf", "Demo Video Script",
       "Scene-by-scene recording plan covering every requirement")
