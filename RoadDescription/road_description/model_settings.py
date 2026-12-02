"""Administrator-managed report model settings, kept in an ignored local store."""
import base64
import copy
import io
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from flask import abort, g, jsonify, request
from PIL import Image

from .io import read_json
from .model_runtime import credential, model_call

CHANNELS = ('llm', 'vlm')
FIELDS = ('enabled', 'api_base', 'model_id', 'max_concurrency', 'max_tokens', 'timeout_s', 'json_mode')


class ReportModelSettings:
    def __init__(self, manager):
        self.manager = manager
        self.path = Path(manager.base['project_root'])/'.secrets/report-models.json'
        self.saved = {'revision': 0, 'models': {}}
        if self.path.is_file():
            self.saved.update(read_json(self.path))
        self.apply()

    def apply(self):
        for channel, overrides in self.saved['models'].items():
            settings = self.manager.base.setdefault(channel, {})
            settings.update(overrides)
            # An explicit clear must not fall back to the original credential.
            settings.update(credential_file=str(self.path), api_key_env='RRA_REPORT_'+channel.upper()+'_KEY')
            if channel == 'llm':
                for options in self.manager.base.get('agents', {}).values():
                    if isinstance(options, dict) and 'llm' in options:
                        options['llm'].update(settings)

    def snapshot(self, config, folder, saved=None):
        saved = self.saved if saved is None else saved
        if not saved['models']:
            return
        destination = folder/'.model-credentials.json'
        with open(destination, 'w', encoding='utf-8', opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
            import json
            json.dump(saved, stream)
        def rebind(value):
            if isinstance(value, dict):
                if value.get('credential_file') == str(self.path):
                    value['credential_file'] = str(destination)
                for item in value.values():
                    rebind(item)
            elif isinstance(value, list):
                for item in value:
                    rebind(item)
        rebind(config)

    def public(self):
        models = {}
        for channel in CHANNELS:
            config = self.manager.base.get(channel, {})
            try:
                configured = bool(credential(config))
            except OSError:
                configured = False
            models[channel] = {**{field:config.get(field) for field in FIELDS}, 'key_configured':configured}
        return {'revision':self.saved['revision'], 'models':models}

    def update(self, body):
        if not isinstance(body, dict) or body.get('channel') not in CHANNELS:
            raise ValueError('请选择 LLM 或 VLM 配置。')
        with self.manager.lock:
            if body.get('revision') != self.saved['revision']:
                return jsonify(error='模型配置已更新，请重新打开窗口后保存。'), 409
            channel = body['channel']
            settings = {field:self.manager.base.get(channel, {}).get(field) for field in FIELDS}
            settings.update({field:body[field] for field in FIELDS if field in body})
            for field in ('enabled', 'json_mode'):
                if not isinstance(settings[field], bool):
                    raise ValueError(field+' 须为布尔值')
            for field, low, high in [('max_concurrency',1,15),('max_tokens',128,65536),('timeout_s',10,600)]:
                value = settings.get(field)
                if type(value) is not int or not low <= value <= high:
                    raise ValueError(f'{field} 须为 {low} 至 {high} 的整数')
            base = str(settings.get('api_base') or '').strip().rstrip('/')
            url = urlsplit(base)
            if url.scheme not in ('http','https') or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError('API 地址须为不含凭据和查询参数的 HTTP(S) 地址')
            model = str(settings.get('model_id') or '').strip()
            if not model or len(model) > 160:
                raise ValueError('请填写有效模型名称，最多 160 字符')
            key = body.get('api_key', '')
            if not isinstance(key, str) or len(key) > 4096 or '\n' in key or '\r' in key:
                raise ValueError('密钥格式无效')
            if type(body.get('clear_key', False)) is not bool:
                raise ValueError('清除密钥选项无效')
            settings.update(api_base=base, model_id=model)
            try:
                existing = credential(self.manager.base.get(channel, {})) if not key.strip() and not body.get('clear_key') else ''
            except OSError:
                existing = ''
            updated = copy.deepcopy(self.saved)
            updated['models'][channel] = settings
            updated['RRA_REPORT_'+channel.upper()+'_KEY'] = '' if body.get('clear_key') else (key.strip() or existing)
            updated['revision'] += 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                pending = Path(stream.name)
                try:
                    import json
                    json.dump(updated, stream, ensure_ascii=False, indent=2)
                    stream.flush()
                    os.fsync(stream.fileno())
                    stream.close()
                    pending.replace(self.path)
                finally:
                    pending.unlink(missing_ok=True)
            self.saved = updated
            self.apply()
            print(f'[模型配置] {channel.upper()} 本机设置已保存（版本 {updated["revision"]}），后续任务生效。', flush=True)
            return jsonify(self.public())


def register_model_settings(app, manager):
    store = ReportModelSettings(manager)
    app.extensions['report_models'] = store
    manager.model_settings = store

    @app.route('/api/report-models', methods=['GET', 'POST'])
    def report_models():
        if app.config['WORKSPACE_AUTH'] and getattr(g, 'account', {}).get('role') != 'admin':
            abort(403)
        if request.method == 'POST':
            return store.update(request.get_json())
        return jsonify(store.public())

    @app.post('/api/report-models/test')
    def report_model_test():
        if app.config['WORKSPACE_AUTH'] and getattr(g, 'account', {}).get('role') != 'admin':
            abort(403)
        body = request.get_json()
        if not isinstance(body, dict) or body.get('channel') not in CHANNELS:
            raise ValueError('请选择 LLM 或 VLM')
        with manager.lock:
            config = copy.deepcopy(manager.base.get(body['channel'], {}))
        if not config.get('enabled') or not credential(config):
            raise ValueError('请先启用模型并配置密钥')
        content = '返回 JSON 对象 {"ok":true}。'
        if body['channel'] == 'vlm':
            stream = io.BytesIO()
            Image.new('RGB', (64,64), 'red').save(stream, format='PNG')
            content = [
                {'type':'text','text':'观察图片中的主色，返回 JSON 对象，color 字段使用英文颜色名，不添加其他字段。'},
                {'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode()}}]
        try:
            result, usage = model_call(dict(config, _purpose='connection_test', max_retries=0),
                                      [{'role':'user','content':content}])
            valid = result.get('ok') is True if body['channel']=='llm' else result.get('color')=='red'
            if not valid:
                raise ValueError('模型未通过响应内容检查')
        except (ValueError, RuntimeError, OSError):
            return jsonify(error='模型连接或响应检查失败，请核对 API 地址、密钥、模型能力和服务日志。'), 502
        return jsonify(ok=True, model=config['model_id'], usage=usage)
