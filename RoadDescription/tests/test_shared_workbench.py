"""Four module entry points share real account sessions and a durable project list."""
import json

from road_description.io import write_json
from workbench_browser import workbench_browser


def test_shared_session_and_project_lifecycle(tmp_path, monkeypatch):
    with workbench_browser(tmp_path, monkeypatch) as (pw, browser, base, password):
        page=browser.new_page()
        errors=[]
        page.on('pageerror',lambda error: errors.append(str(error)))
        page.goto(base+'/#letters')
        page.locator('[name=username]').fill('test-admin')
        page.locator('[name=password]').fill(password)
        page.locator('#signin-form button').click()
        pw.expect(page.locator('main [data-module="letters"]')).to_be_visible()
        # The project tools wrap to the left on phones. Their menu must still fit.
        page.set_viewport_size({'width': 390, 'height': 844})
        page.locator('.letter-more summary').click()
        menu = page.locator('.letter-more-menu').bounding_box()
        assert menu and 0 <= menu['x'] <= 390 - menu['width']
        page.locator('.letter-more summary').click()
        page.get_by_role('button', name='打开工程列表').click()
        pw.expect(page.locator('#dialog')).to_be_visible()
        page.keyboard.press('Escape')
        page.set_viewport_size({'width': 1440, 'height': 900})
        page.goto(base+'/')
        pw.expect(page.locator('.workspace-agents')).to_be_visible()
        pw.expect(page.locator('.workspace-agent')).to_have_count(4)
        page.locator('[data-action=account-admin]').click()
        pw.expect(page.locator('#account-add')).to_be_visible()
        page.locator('#dialog [data-action=close]').first.click()
        page.locator('[data-action=settings]').click()
        page.locator('[data-action=report-model-settings]').click()
        page.locator('#report-model-form [name=api_base]').fill('https://models.example.test/v1')
        page.locator('#report-model-form [name=model_id]').fill('browser-test-model')
        page.locator('#report-model-form [name=api_key]').fill('browser-test-key')
        page.locator('#report-model-save').click()
        pw.expect(page.locator('#report-model-form [role=status]')).to_contain_text('配置已保存')
        assert page.locator('#report-model-form [name=api_key]').input_value() == ''
        page.locator('#report-model-save').click()
        pw.expect(page.locator('#report-model-form [role=status]')).to_contain_text('配置已保存')
        assert page.request.get(base+'/api/report-models').json()['models']['llm']['key_configured']
        page.locator('#dialog [data-action=close]').first.click()
        page.locator('[data-action=settings]').click()
        page.locator('[data-action=account-usage]').click()
        pw.expect(page.locator('#dialog .usage-section')).to_have_count(2)
        page.locator('#dialog [data-action=close]').first.click()
        pw.expect(page.locator('header [data-action=manage-projects]')).to_be_visible()
        page.locator('[data-action=nav][data-page=letters]').first.click()
        manage=page.locator('header [data-action=manage-projects]')
        manage.click()
        assert page.evaluate('document.activeElement.tagName')=='BODY'
        page.locator('[data-action=new-project]').click()
        page.locator('#project-form [name=name]').fill('联调工程')
        page.locator('#project-form-submit').click()
        pw.expect(page.locator('#dialog')).not_to_be_visible()
        manage.click()
        page.locator('[data-action=edit-listed-project]').click()
        page.locator('#project-form [name=name]').fill('测试线路甲')
        page.locator('#project-form-submit').click()
        pw.expect(page.locator('.project-list-row')).to_contain_text('测试线路甲')
        page.reload()
        manage.click()
        pw.expect(page.locator('.project-list-row')).to_contain_text('测试线路甲')
        page.locator('[data-action=select-project]').click()
        for kind in ('description','comparison','compliance','letters'):
            page.locator(f'[data-action=nav][data-page={kind}]').first.click()
            pw.expect(page.locator(f'main [data-module="{kind}"]')).to_be_visible()
            pw.expect(page.locator('header [data-action=manage-projects]')).to_be_visible()
            if kind != 'letters':
                pw.expect(manage).to_contain_text('测试线路甲')
                pw.expect(page.locator('.rd-empty')).to_be_visible()
            else:
                pw.expect(manage).to_be_visible()
                pw.expect(page.locator('.letter-preview')).to_be_visible()
                pw.expect(page.get_by_role('button', name='确认清单', exact=True)).to_have_count(0)
                pw.expect(page.get_by_role('button', name='下载输入 JSON', exact=True)).to_have_count(0)
                pw.expect(page.get_by_text('支持一般、接地极、河道、公路', exact=False)).to_have_count(0)
                add_actions = page.get_by_role('group', name='新增协议事项')
                pw.expect(add_actions.get_by_role('button', name='从路径报告导入', exact=True)).to_be_visible()
                pw.expect(add_actions.get_by_role('button', name='手动新增', exact=True)).to_be_visible()
        manage.click()
        page.get_by_role('button',name='取消选择',exact=True).click()
        page.reload()
        pw.expect(manage).to_contain_text('选择工程')
        manage.click()
        page.locator('[data-action=select-project]').click()
        pw.expect(manage).to_contain_text('测试线路甲')
        # GIS -> current project report -> directory preview -> confirmed draft matters.
        stored = page.evaluate("Object.keys(localStorage).filter(k=>k.includes('tx-letters-v2-')).map(k=>JSON.parse(localStorage[k]))")
        letter_input = next(item['input'] for item in stored if item.get('input',{}).get('project',{}).get('name')=='测试线路甲')
        project = letter_input['project']
        jid = 'e'*32
        folder = tmp_path/'jobs'/jid
        write_json(folder/'job.json',dict(id=jid,source='kml',status='completed',title='浏览器联测报告',
                    project_id=project['id'],project_version=project['version'],created_at='2026-12-02T09:00:00+08:00'))
        write_json(folder/'output/agents/assembly/result.json',{})
        event=dict(category='高速公路',label='测试高速',feature_uid='highway-test',relation='cross',start_m=1234,end_m=1234,fact_id='E1')
        scheme=dict(id='upper',name='北方案',metrics={'length_m':5000,'tortuosity':1},counties=[],events=[event])
        write_json(folder/'output/route_facts.json',dict(schemes=[scheme,{**scheme,'id':'lower','name':'南方案'}]))
        from docx import Document
        for sid, name in [('upper','北方案'),('lower','南方案')]:
            path=folder/f'output/agents/route_compliance/{sid}/{name}_路径合规性分析.docx'
            path.parent.mkdir(parents=True)
            book=Document()
            book.add_heading('3.4.8.1 主要跨越概况')
            book.add_paragraph(name+'测试高速')
            book.save(path)
        write_json(folder/'output/agents/route_compliance/result.json',{'schemes':{}})
        other=tmp_path/'jobs'/('f'*32)
        write_json(other/'job.json',dict(id=other.name,source='kml',status='completed',title='较新案例',
                   project_id=project['id'],project_version=project['version'],created_at='2026-12-03T09:00:00+08:00'))
        write_json(other/'output/route_facts.json',{'schemes':[scheme]})
        page.goto(base+'/workbench/?job='+jid+'#compliance')
        page.locator('[data-kind=lower]').click()
        pw.expect(page.locator('.rd-paper')).to_contain_text('南方案测试高速')
        page.locator('.sidebar [data-page=letters]').click()
        assert 'doc=' not in page.url
        page.go_back()
        pw.expect(page.locator('[data-kind=lower]')).to_have_attribute('aria-pressed','true')
        page.go_forward()
        pw.expect(page.locator('main')).to_have_attribute('data-view','letters')
        mismatch=page.request.get(base+f'/api/kml-jobs/{jid}/letter-candidates?projectId=wrong').status
        assert mismatch==409
        resources=page.request.get(base+'/api/v1/letter-resources').json()
        page.locator('[data-op=import-report]').click()
        pw.expect(page.locator('#gis-job')).to_have_value(jid)
        pw.expect(page.locator('#gis-scheme')).to_have_value('lower')
        # The second job already has facts, even though assembly has not published its report.
        page.locator('#gis-job').select_option(other.name)
        pw.expect(page.locator('#gis-load')).to_be_enabled()
        page.locator('#gis-job').select_option(jid)
        pw.expect(page.locator('#gis-scheme')).to_have_value('lower')
        page.locator('#gis-load').click()
        pw.expect(page.locator('.gis-matters')).to_contain_text('测试高速')
        page.locator('[data-pick="0"]').check()
        page.locator('#gis-reviewer').fill('浏览器核验人员')
        page.locator('#gis-confirm').check()
        page.locator('#gis-apply').click()
        pw.expect(page.locator('#dialog')).not_to_be_visible()
        stored=page.evaluate("Object.keys(localStorage).filter(k=>k.includes('tx-letters-v2-')).map(k=>JSON.parse(localStorage[k]))")
        imported=next(a for item in stored for a in item.get('input',{}).get('agreements',[]) if a.get('recipientEvidence',{}).get('sourceJob')==jid)
        assert imported['recipientEvidence']['sourceScheme']=='lower'
        assert imported['unit']=='' and imported['scope']=='K1.234'
        assert imported['recipientEvidence']['spatialReviewedBy']=='浏览器核验人员'
        page.reload()
        project_toolbar = page.get_by_role('region', name='当前工程').locator('.project-manager-tools')
        pw.expect(project_toolbar.locator(':scope > *')).to_have_count(1)
        agreement_checkbox = page.locator(f'#letter-agreement-{imported["id"]}').get_by_role('checkbox')
        pw.expect(agreement_checkbox).to_be_checked()
        for checked in (False, True):
            with page.expect_response(lambda r: r.url.endswith('/api/v1/projects') and
                                      r.request.method == 'POST' and r.ok):
                agreement_checkbox.set_checked(checked)
            pw.expect(project_toolbar.locator(':scope > *')).to_have_count(1)
            pw.expect(project_toolbar.get_by_text('已保存到数据库', exact=True)).to_have_count(0)
        batch_actions = page.get_by_role('group', name='批量处理协议清单')
        with page.expect_download() as toolbar_download:
            batch_actions.get_by_role('button', name='批量导出 JSON', exact=True).click()
        toolbar_json = json.loads(toolbar_download.value.path().read_text(encoding='utf-8'))
        assert toolbar_json['project']['id'] == project['id']
        assert imported in toolbar_json['agreements']
        batch_actions.get_by_role('button', name='批量编辑', exact=True).click()
        batch_edit = page.get_by_role('dialog', name='批量编辑协议清单')
        pw.expect(batch_edit).to_be_visible()
        pw.expect(batch_edit.locator('.modal-footer button')).to_have_text(['保存清单', '取消'])
        page.keyboard.press('Escape')
        assert page.request.get(base+'/api/v1/letter-resources').json()==resources
        page.locator('[data-op=import-report]').click()
        page.locator('#gis-load').click()
        pw.expect(page.locator('#dialog')).to_contain_text('本次读取 0 项')
        page.keyboard.press('Escape')
        original=next(r for r in page.request.get(base+'/api/v1/projects').json()['records'] if r['entry']['context']['project']['id']==project['id'])
        # Export the exact historical task from the overview (template mode never calls a model).
        context_id=page.request.post(base+'/api/v1/context',data=original['entry']['context']).json()['contextId']
        test_input={**letter_input,'agreements':[{**imported,'unit':'测试公路管理单位','recipientEvidence':None}]}
        task=page.request.post(base+'/api/v1/tasks',data={'contextId':context_id,'agentType':'letters',
            'routeIds':[letter_input['route']['id']],'options':{'mode':'template','lettersInput':test_input}})
        assert task.ok, task.text()
        page.goto(base+'/workbench/#overview')
        ledger=page.locator('[data-action=export-letter-ledger][data-id="'+task.json()['id']+'"]')
        with page.expect_download() as ledger_download:
            ledger.click()
        assert ledger_download.value.suggested_filename.endswith('.xlsx')
        from zipfile import ZipFile
        with ZipFile(ledger_download.value.path()) as workbook:
            assert 'xl/workbook.xml' in workbook.namelist()
        manage.click()
        page.locator('[data-action=delete-listed-project]').click()
        page.locator('#delete-project-submit').click()
        pw.expect(page.locator('.project-list-empty')).to_be_visible()
        owner_endpoint=base+f'/api/kml-jobs/{jid}/project'
        owner={'projectId':project['id'],'projectVersion':project['version']}
        assert page.request.get(owner_endpoint).json()['project_id']==''
        assert page.request.post(owner_endpoint,data=owner).status==409
        created=page.request.post(base+'/api/v1/projects',data={'entry':original['entry'],'workingCopies':{}})
        assert created.ok and created.json()['generation']!=original['generation']
        assert jid not in page.request.get(base+'/api/kml-jobs/recent',params=owner).json()['ids']
        assert jid in page.request.get(base+'/api/kml-jobs/recent?projectId=&projectVersion=').json()['ids']
        assert page.request.get(base+f'/api/kml-jobs/{jid}/letter-candidates',params=owner).status==409
        assert page.request.post(owner_endpoint,data={**owner,'projectGeneration':original['generation']}).status==409
        assert page.request.post(owner_endpoint,data={**owner,'projectGeneration':created.json()['generation']}).ok
        assert jid in page.request.get(base+'/api/kml-jobs/recent',params=owner).json()['ids']
        # A second active project with an identically titled case must not leak a history row,
        # selection, or letter working copy into the first project.
        from copy import deepcopy
        second=deepcopy(original['entry'])
        second_project=second['context']['project']
        second_project.update(id='independent-project-b',name='独立工程乙')
        second['key']=json.dumps([second_project['id'],second_project['version']],ensure_ascii=False,separators=(',',':'))
        created_b=page.request.post(base+'/api/v1/projects',data={'entry':second,'workingCopies':{}})
        assert created_b.ok
        b_jid='b'*32
        write_json(tmp_path/'jobs'/b_jid/'job.json',dict(id=b_jid,source='kml',status='queued',title='浏览器联测报告',
                   project_id=second_project['id'],project_version=second_project['version'],
                   project_generation=created_b.json()['generation']))
        with page.expect_response(lambda r:r.url.endswith('/api/v1/tasks') and r.request.method=='GET'):
            page.reload()
        manage.click()
        page.locator('.project-list-row').filter(has_text='独立工程乙').locator('[data-action=select-project]').click()
        rows=page.locator('[data-project-cases] tbody tr')
        pw.expect(rows).to_have_count(1)
        assert b_jid in rows.first.locator('a').first.get_attribute('href')
        for module in ('letters','comparison','description','compliance'):
            page.locator('.sidebar [data-page='+module+']').click()
            pw.expect(manage).to_contain_text('独立工程乙')
            if module!='letters':
                pw.expect(page.locator('#rd-history')).to_have_value(b_jid)
                pw.expect(page.locator('#rd-history option')).to_have_count(1)
        manage.click()
        page.locator('.project-list-row').filter(has_text=project['id']).locator('[data-action=select-project]').click()
        pw.expect(page.locator('#rd-history')).to_have_value(jid)
        page.reload()
        pw.expect(page.locator('#rd-history')).to_have_value(jid)
        assert errors == []
        # Browser API requests share the HttpOnly session cookie.
        admin = page.request
        endpoint = base+'/api/v1/admin/users'
        account = admin.post(endpoint,data={'username':'ordinary','password':password}).json()['user']
        ordinary = browser.new_context().request
        r=ordinary.post(base+'/api/v1/auth/login',data={'username':'ordinary','password':password})
        assert r.ok and not r.json()['user']['mustChangePassword']
        assert ordinary.get(endpoint).status==403
        assert ordinary.get(base+'/api/report-models').status==403
        assert ordinary.post(base+'/api/report-models',data={'channel':'llm'}).status==403
        assert ordinary.post(base+'/api/report-models/test',data={'channel':'llm'}).status==403
        assert ordinary.get(base+'/api/kml-jobs/recent').ok
        report=ordinary.get(base+'/api/v1/usage').json()
        assert [row['id'] for row in report['accounts']]==[account['id']]
        assert admin.patch(endpoint+'/'+account['id'],data={'enabled':False,'username':'ordinary'}).ok
        assert ordinary.get(base+'/api/kml-jobs/recent').status==401
        assert admin.delete(endpoint+'/'+account['id']).ok
