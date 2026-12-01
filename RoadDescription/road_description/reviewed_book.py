"""Apply reviewed route prose to the matching chapters of an existing report."""
from collections import defaultdict
from pathlib import Path
import re
import subprocess

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
import pymupdf

from .document import render_pdf
from .io import file_hash, read_json
from .terminology import check_document


TOC_ENTRY = re.compile(r'^(.+?)\s+([·.…]{2,})\s+(\d+|—)$')
SECTION = re.compile(r'^(3(?:\.\d+)+)\s+')
ROUTES = {'3.3.1', '3.3.2'}


def set_text(paragraph, value):
    # Keep graphics, bookmarks and paragraph formatting when changing plain report prose.
    runs = [r for r in paragraph.runs if r.text]
    if not runs:
        paragraph.add_run(value)
        return
    for i, run in enumerate(runs):
        for child in list(run._r):
            if child.tag==qn('w:br') and child.get(qn('w:type')) in ('page','column'):
                continue
            if child.tag in (qn('w:t'), qn('w:tab'), qn('w:br'), qn('w:cr')):
                run._r.remove(child)
        if i == 0:
            run.add_text(value)


def route_paragraphs(doc):
    section = None
    for index, element in enumerate(doc.element.body):
        if element.tag != qn('w:p'):
            continue
        p = Paragraph(element, doc)
        text = p.text.strip()
        if TOC_ENTRY.match(text):
            continue
        match = SECTION.match(text)
        if match:
            section = match[1]
        elif section in ROUTES and text:
            yield str(index), section, text, p


def apply_revisions(description, assembly, edits):
    targets = defaultdict(list)
    for _, section, text, paragraph in route_paragraphs(assembly):
        targets[section, text].append(paragraph)
    originals = list(route_paragraphs(description))
    source_counts = defaultdict(int)
    for _, section, text, _ in originals:
        source_counts[section, text] += 1
    count = 0
    for idx, section, text, _ in originals:
        if idx not in edits:
            continue
        matches = targets[section, text]
        if len(matches) != 1 or source_counts[section, text] != 1:
            raise ValueError(f'{section} 的原段落无法唯一对应到合册，请核对分册和合册版本。')
        set_text(matches[0], edits[idx])
        count += 1
    if not count:
        raise ValueError('请先在 3.3.1 或 3.3.2 保存需要汇入的段落。')
    return count


def render_reviewed_book(source, book, edits, directory, soffice):
    doc = Document(book)
    applied = apply_revisions(Document(source), doc, edits)
    check_document(doc)
    entries = [(p,m) for p in doc.paragraphs if (m := TOC_ENTRY.match(p.text.strip()))]
    path = Path(directory)/'审校合册.docx'
    for _ in range(4):
        doc.save(path)
        try:
            result = render_pdf(path, soffice)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError('审校合册排版服务不可用或超时，请核对 LibreOffice 后重试。') from exc
        if result['status'] != 'completed':
            raise ValueError('审校合册 PDF 排版失败，请检查 LibreOffice。')
        with pymupdf.open(result['path']) as pdf:
            pages = {''.join(title.split()):page for _,title,page in pdf.get_toc()}
        changed = False
        for p,match in entries:
            page = pages.get(''.join(match[1].split()))
            if not page or page < 1:
                raise ValueError('审校合册无法核对目录页码：'+match[1])
            text = f'{match[1]} {match[2]} {page}'
            if p.text != text:
                set_text(p,text)
                changed = True
        if not changed:
            return applied
    raise ValueError('审校合册目录分页未稳定。')

def current_book(folder, assembly, draft):
    info = draft.get('book')
    if not info or not assembly.is_file() or file_hash(assembly) != info['assembly_source']:
        return None
    files = folder/'revisions'/'books'/info['edition']
    if all((files/('审校合册.'+ext)).is_file() for ext in ('pdf','docx')):
        return info
    return None


def task_reviewed_book(folder, description, assembly):
    revisions = folder/'revisions'/'description'
    if not revisions.is_dir() or not description.is_file():
        return None
    saved = revisions/(file_hash(description)+'.json')
    return current_book(folder, assembly, read_json(saved)) if saved.is_file() else None
