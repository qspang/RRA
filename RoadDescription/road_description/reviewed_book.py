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
    if not set(edits).issubset({idx for idx, _, _, _ in originals}):
        raise ValueError('路径描述中有修订段落未包含在合册范围，请核对后再合并。')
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
    applied = apply_all_revisions(source, doc) if isinstance(source, list) else apply_revisions(Document(source), doc, edits)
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
        return {key:value for key,value in info.items() if key != 'sources'}
    return None


def task_reviewed_book(folder, description, assembly):
    manifest = folder/'revisions/book.json'
    if manifest.is_file():
        info = read_json(manifest)
        if info.get('sources') != book_sources(folder):
            return None
        return current_book(folder, assembly, {'book':info})
    if any(item['edits'] for item in book_sources(folder) if item['kind']!='description'):
        return None
    revisions = folder/'revisions'/'description'
    if not revisions.is_dir() or not description.is_file():
        return None
    saved = revisions/(file_hash(description)+'.json')
    return current_book(folder, assembly, read_json(saved)) if saved.is_file() else None


def book_sources(folder):
    from .report_files import route_documents, document_paths
    job = read_json(folder/'job.json') if (folder/'job.json').exists() else {}
    names = route_documents(job)
    result = []
    for kind,filename in document_paths(job).items():
        if kind=='assembly':
            continue
        path = folder/'output'/filename
        if not path.is_file():
            continue
        signature = file_hash(path)
        saved = folder/'revisions'/kind/(signature+'.json')
        draft = read_json(saved) if saved.is_file() else {'version':0,'edits':{}}
        result.append(dict(kind=kind, **({'name':names[kind]} if kind in names and kind not in ('upper','lower') else {}), path=str(path), source=signature,
                           version=draft['version'], edits=draft['edits']))
    return result


def scoped_paragraphs(doc, kind, scheme_names=None):
    scheme_names = scheme_names or {'北方案':'upper','南方案':'lower'}
    section = 'intro' if kind in scheme_names.values() else None
    scheme = kind if kind in scheme_names.values() else None
    published=None
    for index, element in enumerate(doc.element.body):
        if element.tag != qn('w:p'):
            continue
        paragraph = Paragraph(element, doc)
        text = paragraph.text.strip()
        if not text or TOC_ENTRY.match(text):
            continue
        if kind=='assembly' and text.endswith('路径合规性分析') and text[:-7] in scheme_names:
            published=scheme_names[text[:-7]]
            section,scheme='intro',published
            continue
        match = SECTION.match(text)
        if match:
            section = match[1]
            if kind == 'assembly':
                scheme = published
            continue
        if kind == 'assembly':
            if text in scheme_names:
                scheme = scheme_names[text]
                continue
            matched = next(((scope, scheme_names[name]) for name in scheme_names
                            for scope,suffix in [('intro','核查依据与范围'),('conclusion','核查结论与待办')]
                            if text == name+suffix), None)
            if matched:
                section,scheme = matched
                continue
            if text in ('路径合规性分析：核查依据与范围','南北方案核查结论与待办','各方案核查结论与待办'):
                section, scheme = None, None
                continue
        if kind in scheme_names.values() and text=='本方案核查结论与待办':
            section = 'conclusion'
            continue
        if section is None or (kind=='description' and not re.fullmatch(r'3\.3\.\d+',section)):
            continue
        yield str(index), (section, scheme, text), paragraph


def apply_all_revisions(sources, assembly):
    targets = defaultdict(list)
    scheme_names = {'北方案':'upper','南方案':'lower'}
    scheme_names.update({s['name']:s['kind'] for s in sources if 'name' in s})
    for _, key, paragraph in scoped_paragraphs(assembly, 'assembly',scheme_names):
        targets[key].append(paragraph)
    changes = {}
    labels = {'description':'路径描述','comparison':'方案比选','upper':'北方案合规','lower':'南方案合规'}
    labels.update({kind:name+'合规' for name,kind in scheme_names.items()})
    for source in sources:
        if not source['edits']:
            continue
        rows = list(scoped_paragraphs(Document(source['path']), source['kind'],scheme_names))
        counts = defaultdict(int)
        for _, key, _ in rows:
            counts[key] += 1
        occurrences = defaultdict(int)
        covered = set()
        for idx, key, _ in rows:
            position = occurrences[key]
            occurrences[key] += 1
            if idx not in source['edits']:
                continue
            covered.add(idx)
            if len(targets[key]) != counts[key]:
                raise ValueError(labels[source['kind']]+'中有原段落无法唯一匹配合册，请核对章节和版本。')
            # The assembly preserves paragraph order within a section and scheme.
            paragraph = targets[key][position]
            value = source['edits'][idx]
            identity = paragraph._p
            if identity in changes and changes[identity][1] != value:
                raise ValueError('路径描述与比选对同一段落保存了不同修改，请统一修改内容后生成合册。')
            changes[identity] = (paragraph, value)
        if set(source['edits']) != covered:
            raise ValueError(labels[source['kind']]+'中有修订段落未包含在合册范围，请核对后再合并。')
    if not changes:
        raise ValueError('请先保存需要汇入合册的段落修改。')
    for paragraph, value in changes.values():
        set_text(paragraph, value)
    return len(changes)
