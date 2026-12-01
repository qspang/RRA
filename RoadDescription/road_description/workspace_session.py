"""Shared workbench identity, same-origin API gateway and model usage attribution."""
import json
import os

import requests
from flask import Response, abort, g, has_request_context, jsonify, request


def backend():
    return 'http://127.0.0.1:' + str(int(os.environ.get('RRA_ACCOUNT_PORT', '4328')))


def register_gateway(app):
    @app.route('/api/v1/<path:endpoint>', methods=['GET', 'POST', 'PATCH', 'DELETE'])
    def workspace_api(endpoint):
        # Preserve the raw path/query, while forwarding only the public API namespace.
        if any(part in ('.', '..', '') for part in endpoint.split('/')) or '\\' in endpoint:
            abort(404)
        try:
            result = requests.request(
                request.method, backend() + '/api/v1/' + requests.utils.quote(endpoint, safe='/'),
                params=list(request.args.items(multi=True)), data=request.get_data(),
                headers={'Cookie':request.headers.get('Cookie', ''), 'Content-Type':request.content_type or ''},
                timeout=(3, 190), allow_redirects=False)
        except requests.RequestException:
            return jsonify(error={'message':'账号或征询函服务暂不可用'}), 503
        copied = {k:v for k,v in result.headers.items()
                  if k.lower() in {'set-cookie','content-type','content-disposition','cache-control'}}
        return Response(result.content, status=result.status_code, headers=copied)

    @app.before_request
    def authenticate_report():
        if request.endpoint!='coordinates' and (not request.path.startswith('/api/') or request.endpoint=='workspace_api'):
            return
        try:
            session = requests.get(backend()+'/api/v1/auth/session',
                                   headers={'Cookie':request.headers.get('Cookie','')}, timeout=3)
            session.raise_for_status()
            g.account = session.json()['user']
        except (requests.RequestException, ValueError, KeyError):
            return jsonify(error='账号服务暂不可用'), 503
        if not g.account:
            if request.endpoint=='coordinates':
                from flask import redirect
                return redirect('/workbench/?open=coordinates#overview')
            return jsonify(error='请先登录工作台'), 401


def account_snapshot():
    if has_request_context():
        user = getattr(g, 'account', None)
        if user:
            return {k:user[k] for k in ('id','username','role')}
    return None


def begin_attempt(config):
    token = os.environ.get('RRA_INTERNAL_TOKEN')
    account = account_snapshot() or json.loads(os.environ.get('RRA_USAGE_ACCOUNT') or 'null')
    if not token or not account:
        return None
    event = dict(account=account, taskId=config.get('_job_id') or os.environ.get('RRA_USAGE_JOB'),
                 source='report-'+str(config.get('_purpose','generation')), base=config['api_base'],
                 model=config['model_id'])
    try:
        receipt = requests.post(backend()+'/internal/report-usage/begin', json=event,
                                headers={'Authorization':'Bearer '+token},timeout=8)
        receipt.raise_for_status()
        return receipt.json()['id']
    except (requests.RequestException, KeyError, ValueError):
        raise RuntimeError('用量登记暂不可用，未发送本次模型请求') from None


def finish_attempt(receipt_id, response):
    if not receipt_id:
        return
    data = {}
    if response is not None:
        try:
            value = response.json()
            if isinstance(value, dict):
                data = value
        except ValueError:
            pass
    event = dict(id=receipt_id, model=data.get('model'), usage=data.get('usage'),
                 completed=response is not None and response.ok)
    for attempt in range(2):
        try:
            receipt = requests.post(backend()+'/internal/report-usage/finish', json=event,
                                    headers={'Authorization':'Bearer '+os.environ['RRA_INTERNAL_TOKEN']},timeout=8)
            receipt.raise_for_status()
            return
        except requests.RequestException as exc:
            if attempt:
                print(f'[用量登记] 请求 {receipt_id} 等待回传 ({type(exc).__name__})', flush=True)
