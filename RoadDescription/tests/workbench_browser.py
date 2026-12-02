"""Isolated authenticated workbench with real HTTP services and Chromium."""
from contextlib import ExitStack, contextmanager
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


@contextmanager
def workbench_browser(tmp_path, monkeypatch):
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
        thread = threading.Thread(target=web.serve_forever,daemon=True)
        thread.start()
        scope.callback(thread.join)
        scope.callback(web.server_close)
        scope.callback(web.shutdown)
        base=f'http://127.0.0.1:{web.server_port}'
        assert requests.get(base+'/api/kml-jobs/recent').status_code == 401
        assert requests.get(base+'/api/v1/projects').status_code == 401
        browser = scope.enter_context(pw.sync_playwright()).chromium.launch(executable_path=chrome)
        scope.callback(browser.close)
        yield pw, browser, base, password
