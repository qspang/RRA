"""Browser regression for report section links, task switching, and draft recovery."""
import json
from pathlib import Path
import shutil
import threading
import uuid

from docx import Document
import pytest
import pymupdf
from werkzeug.serving import make_server

from road_description.report_files import GROUPS
from road_description.service import create_app


def test_navigate_back_to_same_job_chapter_and_draft(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    source = Path(__file__).resolve().parents[1]
    if not (source/'frontend_integration/route-planning-agent/dist/index.html').is_file():
        pytest.skip('需要本机工作台前端')
    config = tmp_path/'config.json'
    config.write_text('{}')
    jobs = tmp_path/'jobs'
    ids = []
    for i in range(2):
        jid = uuid.uuid4().hex
        ids.append(jid)
        folder = jobs/jid
        folder.mkdir(parents=True)
        (folder/'job.json').write_text(json.dumps(dict(id=jid,title=f'工程{i}',source='kml',status='completed',
                                                      created_at=f'2026-01-0{i+1}T10:00:00+08:00')))
        for key in ['description','assembly']:
            plugin, stems = GROUPS[key]
            result = folder/'output/agents'/plugin/'result.json'
            result.parent.mkdir(parents=True)
            result.write_text('{}')
            doc = Document()
            if key=='assembly':
                doc.add_paragraph('3.3.2 南方案路径 ········ 3')
            for title in ['3.3.1 北方案路径','3.3.2 南方案路径']:
                doc.add_heading(title)
                doc.add_paragraph(f'工程{i} {title}待核。')
            path = folder/'output'/(stems[0]+'.docx')
            doc.save(path)
            with pymupdf.open() as pdf:
                pdf.new_page()
                pdf.save(path.with_suffix('.pdf'))
    with playwright.sync_playwright() as pw:
        binary = shutil.which('google-chrome') or pw.chromium.executable_path
        if not Path(binary).exists():
            pytest.skip('需要 Chrome 或 Playwright Chromium')
        browser = pw.chromium.launch(executable_path=binary)
        server = make_server('127.0.0.1',0,create_app(config,jobs,authenticated=False),threaded=True)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            page = browser.new_page()
            page.goto(f'http://127.0.0.1:{server.server_port}/workbench/#overview')
            page.get_by_role('link',name='阅读路径描述').click()
            page.locator('#rd-history').select_option(ids[0])
            reader = page.locator('#rd-reading')
            reader.locator('.toc-entry').filter(has_text='3.3.2').click()
            reader.get_by_role('link',name='查看合册原稿中的本节').click()
            book = page.locator('.rd-book-body')
            playwright.expect(book.locator('.rd-paper h2')).to_have_text('3.3.2 南方案路径')
            playwright.expect(book.locator('.toc-entry').filter(has_text='3.3.2')).to_have_count(1)
            book.get_by_role('link',name='打开本节路径描述与审校').click()
            reader.locator('[data-start]').click()
            editor = page.locator('dialog.rd-editor')
            editor.locator('textarea').fill('尚未保存的南方案草稿。')
            page.reload()
            reader.locator('[data-start]').click()
            playwright.expect(editor.locator('textarea')).to_have_value('尚未保存的南方案草稿。')
            page.once('dialog',lambda modal:modal.accept())
            editor.locator('[data-close]').click()
            page.locator('#rd-demo').click()
            page.get_by_role('button',name='查看报告任务').click()
            playwright.expect(page.locator('#rd-history')).to_have_value(ids[0])
            playwright.expect(reader.locator('.rd-paper h2')).to_have_text('3.3.2 南方案路径')
        finally:
            browser.close()
            server.shutdown()
            thread.join()
            server.server_close()
