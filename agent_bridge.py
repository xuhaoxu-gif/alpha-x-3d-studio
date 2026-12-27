"""Opt-in bridge between one browser tab and a same-user stdio MCP plugin."""
import json
import secrets
import socketserver
import threading
import time

import model_chat
from plugin.studio_mcp import directory, LIMIT

IDLE = 45
LOCK = threading.Lock()


class Request(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(35)
        try:
            line = self.rfile.readline(LIMIT+1)
            if not line.endswith(b'\n'):
                raise ValueError('请求过长')
            result = self.server.bridge.tool(json.loads(line))
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
            if len(payload) >= LIMIT:
                raise ValueError('设计过大，请先选中单件')
        except (ValueError, TimeoutError) as exc:
            payload = json.dumps({'error':str(exc)[:260]}).encode()
        except Exception:
            payload = b'{"error":"Invalid design or operation"}'
        try:
            self.wfile.write(payload+b'\n')
        except OSError:
            pass


class Bridge:
    def __init__(self, model, body):
        self.model = model
        self.condition = threading.Condition()
        self.session = secrets.token_hex(24)
        self.workspace = secrets.token_hex(6)
        self.active = True
        self.codex_panel = False
        self.read = False
        self.pending = None
        self.seen = time.monotonic()
        self.update(body)
        self.path = directory() / (self.workspace+'.sock')
        self.server = socketserver.ThreadingUnixStreamServer(str(self.path), Request)
        self.path.chmod(0o600)
        self.server.daemon_threads = True
        self.server.timeout = 1
        self.server.bridge = self

    def run(self, owner):
        try:
            while self.live():
                self.server.handle_request()
        finally:
            self.stop()
            self.server.server_close()
            self.path.unlink(missing_ok=True)
            with LOCK:
                owner.agents.pop(self.session, None)

    def live(self):
        return self.active and time.monotonic()-self.seen < IDLE

    def cancel(self):
        self.pending = None
        self.condition.notify_all()

    def stop(self):
        with self.condition:
            self.active = False
            self.cancel()

    def update(self, body):
        self.spec = body['spec']
        self.target = body.get('target')
        self.revision = self.workspace+'.'+secrets.token_hex(12)

    def browser(self, action, body):
        with self.condition:
            if not self.live():
                raise ValueError('连接已过期，请重新连接本机 Agent')
            self.seen = time.monotonic()
            if action == 'disconnect':
                self.stop()
                return {}
            if action == 'sync':
                self.update(body)
                self.cancel()
            elif action == 'ack':
                item = self.pending
                if not item or item['id'] != body.get('id'):
                    raise ValueError('本轮确认已过期，请检查当前模型后重新连接')
                if body.get('ok') is True:
                    self.update(body)
                    item['confirmed'] = True
                    item['revision'] = self.revision
                self.cancel()
            elif action == 'heartbeat':
                # Don't let a concurrent host edit arrive after an in-panel turn.
                if self.pending:
                    self.cancel()
            elif action == 'poll':
                if self.pending:
                    return {'edit':self.pending}
            else:
                raise ValueError('未知操作')
            return {'revision':self.revision,'read':self.read}

    def tool(self, args):
        method = args['method']
        with self.condition:
            if method == 'ping':
                return {'active':self.live(),'codex_panel':self.codex_panel}
            if not self.live():
                raise ValueError('工作台已断开')
            if self.pending:
                raise ValueError('上一轮仍在应用，请稍后重新读取')
            spec, target, revision = self.spec, self.target, self.revision
        if method == 'studio_state':
            self.read = True
            summary = model_chat.describe(spec, target, self.model, {})
            return dict(summary, workspace=self.workspace, revision=revision)
        if method != 'studio_apply' or args.get('revision') != revision:
            raise ValueError('设计或选择已变化，请先调用 studio_state')
        intent = args.get('intent')
        if not isinstance(intent,str) or not 1 <= len(intent.strip()) <= 500:
            raise ValueError('请简述本次修改')
        result = model_chat.apply_plan(spec, args['plan'], target, self.model, {})
        item = dict(result, intent=intent, id=secrets.token_hex(12), revision=revision)
        with self.condition:
            if not self.live() or self.revision != revision or self.pending:
                raise ValueError('工作台已变化，请重新读取设计')
            self.pending = item
            self.condition.wait_for(lambda:self.pending is not item, timeout=18)
            if self.pending is item:
                self.cancel()
            if not item.get('confirmed'):
                raise ValueError('页面未确认或设计已变化，请先读取当前状态，勿重复提交')
            return dict(answer=result['answer'], changed=result['changed'], revision=item['revision'])


def route(owner, action, body, model):
    with LOCK:
        if action == 'connect':
            if not hasattr(owner, 'agents'):
                owner.agents = {}
            if len(owner.agents) >= 8:
                raise ValueError('请先关闭不用的工作台连接')
            conn = Bridge(model, body)
            conn.codex_panel = bool(getattr(owner,'auto_link',False))
            owner.agents[conn.session] = conn
            threading.Thread(target=conn.run, args=(owner,), daemon=True).start()
            return dict(session=conn.session, workspace=conn.workspace, revision=conn.revision)
        conn = getattr(owner,'agents',{}).get(body.get('session'))
    if not conn:
        raise ValueError('工作台未连接')
    return conn.browser(action, body)


def close(owner):
    with LOCK:
        for conn in getattr(owner,'agents',{}).values():
            conn.stop()
