"""Four module entry points share real account sessions and a durable project list."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time

import pytest
import requests
from werkzeug.serving import make_server

from road_description.service import create_app
from road_description.io import write_json


def test_shared_session_and_project_lifecycle(tmp_path, monkeypatch):
    pw = pytest.importorskip('playwright.sync_api')
    node, chrome = shutil.which('node'), shutil.which('google-chrome')
    letters = Path(__file__).resolve().parents[2] / 'ConsultationLetters'
    if not node or not chrome or not (letters/'node_modules/@electric-sql/pglite').is_dir():
        pytest.skip('需要 Node.js 22+、Chrome 和征询函 npm 依赖')
    if int(subprocess.check_output([node, '-p', 'process.versions.node.split(".")[0]'])) < 22:
        pytest.skip('需要 Node.js 22+')

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = str(sock.getsockname()[1])
    monkeypatch.setenv('RRA_ACCOUNT_PORT',port)
    config = tmp_path/'config.json'
    config.write_text('{}')
    password = secrets.token_urlsafe(16)
    env = {**os.environ,'PORT':port,'TX_DATA_DIR':str(tmp_path/'state'),'TX_DATABASE_URL':'',
           'TX_ADMIN_USERNAME':'test-admin','TX_ADMIN_PASSWORD':password,
           'LLM_API_KEY':'','LLM_MODEL':''}
    with ExitStack() as scope:
        backend = subprocess.Popen([node,'server.mjs'],cwd=letters,env=env)
        scope.callback(lambda: backend.wait(timeout=10))
        scope.callback(backend.terminate)
        for _ in range(100):
            try:
                if requests.get(f'http://127.0.0.1:{port}/api/v1/auth/session',timeout=1).ok:
                    break
            except requests.ConnectionError:
                pass
            assert backend.poll() is None
            time.sleep(.1)
        web = make_server('127.0.0.1',0,create_app(config,tmp_path/'jobs'),threaded=True)
        threading.Thread(target=web.serve_forever,daemon=True).start()
        scope.callback(web.server_close)
        scope.callback(web.shutdown)
        base=f'http://127.0.0.1:{web.server_port}'
        assert requests.get(base+'/api/kml-jobs/recent').status_code == 401
        assert requests.get(base+'/api/v1/projects').status_code == 401
        browser = scope.enter_context(pw.sync_playwright()).chromium.launch(executable_path=chrome)
        scope.callback(browser.close)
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
        pw.expect(page.locator('header [data-action=manage-projects]')).to_have_count(0)
        pw.expect(page.get_by_role('button', name='工程管理', exact=True)).to_have_count(0)
        page.locator('[data-action=nav][data-page=letters]').first.click()
        manage=page.get_by_role('region', name='当前工程').get_by_role('button', name='工程管理', exact=True)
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
            pw.expect(page.locator('header [data-action=manage-projects]')).to_have_count(0)
            if kind != 'letters':
                pw.expect(page.get_by_role('button', name='工程管理', exact=True)).to_have_count(0)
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
        scheme=dict(id='upper',name='北方案',metrics={'length_m':5000},events=[event])
        write_json(folder/'output/route_facts.json',dict(schemes=[scheme,{**scheme,'id':'lower','name':'南方案'}]))
        mismatch=page.request.get(base+f'/api/kml-jobs/{jid}/letter-candidates?projectId=wrong').status
        assert mismatch==409
        resources=page.request.get(base+'/api/v1/letter-resources').json()
        page.locator('[data-op=import-report]').click()
        page.locator('#gis-load').click()
        pw.expect(page.locator('.gis-matters')).to_contain_text('测试高速')
        page.locator('[data-pick="0"]').check()
        page.locator('#gis-reviewer').fill('浏览器核验人员')
        page.locator('#gis-confirm').check()
        page.locator('#gis-apply').click()
        pw.expect(page.locator('#dialog')).not_to_be_visible()
        stored=page.evaluate("Object.keys(localStorage).filter(k=>k.includes('tx-letters-v2-')).map(k=>JSON.parse(localStorage[k]))")
        imported=next(a for item in stored for a in item.get('input',{}).get('agreements',[]) if a.get('recipientEvidence',{}).get('sourceJob')==jid)
        assert imported['unit']=='' and imported['scope']=='K1.234'
        assert imported['recipientEvidence']['spatialReviewedBy']=='浏览器核验人员'
        page.reload()
        project_toolbar = page.get_by_role('region', name='当前工程').locator('.project-manager-tools')
        pw.expect(project_toolbar.locator(':scope > *')).to_have_count(2)
        agreement_checkbox = page.locator(f'#letter-agreement-{imported["id"]}').get_by_role('checkbox')
        pw.expect(agreement_checkbox).to_be_checked()
        for checked in (False, True):
            with page.expect_response(lambda r: r.url.endswith('/api/v1/projects') and
                                      r.request.method == 'POST' and r.ok):
                agreement_checkbox.set_checked(checked)
            pw.expect(project_toolbar.locator(':scope > *')).to_have_count(2)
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
        manage.click()
        page.locator('[data-action=delete-listed-project]').click()
        page.locator('#delete-project-submit').click()
        pw.expect(page.locator('.project-list-empty')).to_be_visible()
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
