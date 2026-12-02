"""Click through real projects, cases, drafts and account changes in the shared UI."""
import uuid

from docx import Document
import pymupdf

from road_description.io import write_json
from road_description.report_files import GROUPS
from workbench_browser import workbench_browser


def seed_reports(jobs, project):
    ids = []
    for index in range(2):
        jid = uuid.uuid4().hex
        ids.append(jid)
        folder = jobs/jid
        write_json(folder/'job.json', dict(id=jid, title='同名案例', source='kml', status='completed',
                   project_id=project['id'], project_version=project['version'],
                   project_generation=project['generation'], created_at=f'2026-01-0{index+1}T10:00:00+08:00'))
        for key in ('description', 'assembly'):
            plugin, stems = GROUPS[key]
            write_json(folder/'output/agents'/plugin/'result.json', {})
            doc = Document()
            if key == 'assembly':
                doc.add_paragraph('3.3.2 南方案路径 ········ 3')
            for title in ('3.3.1 北方案路径', '3.3.2 南方案路径'):
                doc.add_heading(title)
                doc.add_paragraph(f'案例{index} {title}待核。')
            path = folder/'output'/(stems[0]+'.docx')
            doc.save(path)
            with pymupdf.open() as pdf:
                pdf.new_page()
                pdf.save(path.with_suffix('.pdf'))
    return ids


def test_project_tabs_chapter_links_and_private_draft(tmp_path, monkeypatch):
    monkeypatch.delenv('RRA_PLANNER_URL', raising=False)
    with workbench_browser(tmp_path, monkeypatch) as (pw, browser, base, password):
        page = browser.new_context().new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        manage = 'header [data-action=manage-projects]'
        def login(username):
            page.locator('[name=username]').fill(username)
            page.locator('[name=password]').fill(password)
            page.locator('#signin-form button').click()
            pw.expect(page.locator(manage)).to_be_visible()

        def new_project(tab, name):
            tab.locator(manage).click()
            tab.locator('[data-action=new-project]').click()
            tab.locator('#project-form [name=name]').fill(name)
            tab.locator('#project-form-submit').click()
            pw.expect(tab.locator(manage)).to_contain_text(name)
            return tab.evaluate('JSON.parse(document.body.dataset.workspaceProject)')

        page.goto(base+'/workbench/#letters')
        login('test-admin')
        alpha = new_project(page, '工程甲')
        page.goto(base+'/workbench/#overview')
        page.get_by_role('link',name='按起终点规划').click()
        pw.expect(page.locator('#scope')).to_contain_text(alpha['id'])
        pw.expect(page.locator('#submit')).to_be_disabled()
        page.get_by_role('button',name='重新检测连接').click()
        pw.expect(page.locator('#connection')).to_contain_text('未配置')
        monkeypatch.setattr('road_description.service.planner_status',lambda _:dict(state='ready',message='规划器已连接'))
        monkeypatch.setattr('road_description.service.JobManager.run',lambda self,jid: None)
        page.get_by_role('button',name='重新检测连接').click()
        page.locator('#start').fill('100， 200')
        page.locator('#end').fill('2000, 300')
        page.locator('#case-name').fill('规划入口验证')
        page.locator('#submit').click()
        pw.expect(page.locator('#status')).to_contain_text('排队中')
        case_url=page.locator('#review').get_attribute('href')
        assert '?job=' in case_url
        page.reload()
        pw.expect(page.locator('#status')).to_contain_text('排队中')
        pw.expect(page.locator('.workspace-links a').filter(has_text='方案比选')).to_have_attribute(
            'href',case_url.replace('#description','#comparison'))
        page.locator('#cancel').click()
        pw.expect(page.locator('#status')).to_contain_text('已取消')
        page.get_by_role('link',name='返回工程总览导入 KML / JSON').click()
        pw.expect(page.locator(manage)).to_contain_text('工程甲')
        ids = seed_reports(tmp_path/'jobs', alpha)
        other = page.context.new_page()
        other.on('pageerror', lambda error: errors.append(str(error)))
        other.goto(base+'/workbench/#overview')
        beta = new_project(other, '工程乙')
        # A project created in the other tab appears without refreshing this page.
        page.locator(manage).click()
        pw.expect(page.locator('.project-list-row').filter(has_text='工程乙')).to_be_visible()
        page.keyboard.press('Escape')
        page.reload()
        pw.expect(page.locator(manage)).to_contain_text('工程甲')
        page.locator('.sidebar [data-page=overview]').click()
        cases = page.locator('[data-project-cases] tbody tr')
        pw.expect(cases).to_have_count(3)
        cases.locator(f'a[href*="{ids[0]}"]').click()
        page.locator('.sidebar [data-page=description]').click()
        reader = page.locator('#rd-reading')
        reader.locator('.toc-entry').filter(has_text='3.3.2').click()
        reader.get_by_role('link', name='查看合册原稿中的本节').click()
        book = page.locator('.rd-book-body')
        pw.expect(book.locator('.rd-paper h2')).to_have_text('3.3.2 南方案路径')
        pw.expect(book.locator('.toc-entry').filter(has_text='3.3.2')).to_have_count(1)
        book.get_by_role('link', name='打开本节路径描述与审校').click()
        pw.expect(reader.locator('.rd-paper h2')).to_have_text('3.3.2 南方案路径')
        reader.locator('[data-start]').click()
        editor = page.locator('dialog.rd-editor')
        private = '工程甲中管理员尚未保存的南方案草稿。'
        editor.locator('textarea').fill(private)
        page.reload()
        reader.locator('[data-start]').click()
        pw.expect(editor.locator('textarea')).to_have_value(private)
        page.reload()
        page.locator('#rd-history').select_option(ids[1])
        pw.expect(reader.locator('.rd-paper')).to_contain_text('案例1')
        page.go_back()
        pw.expect(page.locator('#rd-history')).to_have_value(ids[0])
        pw.expect(reader.locator('.rd-paper')).to_contain_text('案例0')
        page.go_forward()
        pw.expect(page.locator('#rd-history')).to_have_value(ids[1])
        page.go_back()
        assert page.request.post(base+'/api/v1/admin/users',
                                 data={'username':'engineer','password':password}).ok
        page.locator('[data-action=account-logout]').click()
        pw.expect(other.locator('#signin-form')).to_be_visible()
        login('engineer')
        pw.expect(other.locator('.account-role')).to_contain_text('普通用户')
        pw.expect(page.locator(manage)).to_contain_text('工程甲')
        reader.locator('.toc-entry').filter(has_text='3.3.2').click()
        reader.locator('[data-start]').click()
        pw.expect(editor.locator('textarea')).to_have_value('案例0 3.3.2 南方案路径待核。')
        editor.locator('[data-close]').click()
        page.locator('[data-action=account-logout]').click()
        login('test-admin')
        reader.locator('[data-start]').click()
        pw.expect(editor.locator('textarea')).to_have_value(private)
        page.once('dialog', lambda modal: modal.accept())
        editor.locator('[data-close]').click()
        # Changing views via browser history must dismiss the old view's modal.
        page.locator('.sidebar [data-page=letters]').click()
        page.locator(manage).click()
        page.go_back()
        pw.expect(page.locator('#dialog')).not_to_be_visible()
        pw.expect(page.locator('#rd-history')).to_have_value(ids[0])

        # Return to A before a slow case list for B completes.
        pending = []
        delayed = '**/api/kml-jobs/recent?projectId='+beta['id']+'&*'
        page.route(delayed, lambda route: pending.append(route))
        def choose(name):
            page.locator(manage).click()
            page.locator('.project-list-row').filter(has_text=name).locator('[data-action=select-project]').click()

        with page.expect_request(lambda req: beta['id'] in req.url and '/recent?' in req.url):
            choose('工程乙')
        pw.expect(page.locator(manage)).to_contain_text('工程乙')
        choose('工程甲')
        pw.expect(page.locator('#rd-history')).to_have_value(ids[0])
        with page.expect_response(lambda res: beta['id'] in res.url and '/recent?' in res.url):
            pending[0].continue_()
        pw.expect(reader.locator('.rd-paper')).to_contain_text('案例0')
        pw.expect(page.locator('#rd-history option')).to_have_count(3)
        page.unroute(delayed)
        other.reload()
        pw.expect(other.locator(manage)).to_contain_text('工程乙')
        other.locator('.sidebar [data-page=overview]').click()
        pw.expect(other.locator('[data-project-cases]')).to_contain_text('暂无线路案例')
        # A recreated project with the same ID/version still needs a new selection.
        records=page.request.get(base+'/api/v1/projects').json()['records']
        record=next(r for r in records if r['entry']['context']['project']['id']==beta['id'])
        assert page.request.post(base+'/api/v1/projects',data={
            'action':'delete','key':record['key'],'expectedRevision':record['revision'],
            'expectedGeneration':record['generation']}).ok
        recreated=page.request.post(base+'/api/v1/projects',data={'entry':record['entry'],'workingCopies':{}})
        assert recreated.ok and recreated.json()['generation']!=record['generation']
        other.reload()
        pw.expect(other.locator(manage)).to_contain_text('选择工程')
        assert not errors
