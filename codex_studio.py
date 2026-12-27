"""Project-scoped Codex launcher and stdio MCP adapter. No model credentials."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

from plugin import studio_mcp

ROOT = Path(__file__).resolve().parent
# The socket identifies this checkout, and version, so an upgrade never reuses an older server.
IDENT = 'panel-' + hashlib.sha256(os.fsencode(ROOT) + studio_mcp.VERSION.encode()).hexdigest()[:16]


def endpoint():
    return studio_mcp.directory() / (IDENT + '.ctl')


def query(path, stop=False):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        try:
            conn.connect(str(path))
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        conn.sendall(b'stop\n' if stop else b'port\n')
        with conn.makefile('rb') as f:
            response = f.readline(12)
    if not response.strip().isdigit() or not 0 < int(response) < 65536:
        raise ValueError('工作台返回的本机端口无效')
    return 'http://127.0.0.1:'+str(int(response))+'/#codex'


def serve():
    import studio
    path = endpoint()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        def ready(server):
            listener.bind(str(path))
            path.chmod(0o600)
            listener.listen(6)
            def control():
                while True:
                    try:
                        conn, _ = listener.accept()
                    except OSError:
                        return
                    try:
                        with conn:
                            conn.settimeout(2)
                            with conn.makefile('rb') as pipe:
                                req = pipe.readline(12)
                            if req not in (b'port\n', b'stop\n'):
                                continue
                            conn.sendall(str(server.server_port).encode()+b'\n')
                            if req == b'stop\n':
                                server.shutdown()
                                return
                    except OSError:
                        continue
            threading.Thread(target=control, daemon=True).start()
        try:
            studio.serve(studio.initial(), browser=False, ready=ready, codex=True)
        finally:
            if listener.getsockname():
                path.unlink(missing_ok=True)


def launch(example=None):
    if example not in (None,'tea-jar'):
        raise ValueError('未知内置示例')
    path = endpoint()
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        url = query(path)
        reused = bool(url)
        if not url:
            if path.is_socket():
                path.unlink()
            elif path.exists() or path.is_symlink():
                raise ValueError('工作台通信路径被占用，已保留原文件')
            # A separate session keeps the preview alive after the MCP client exits.
            child = subprocess.Popen([sys.executable, '-B', str(ROOT/'codex_studio.py'), '_serve'],
                cwd=ROOT, start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(200):
                if child.poll() is not None:
                    raise ValueError('启动失败，请检查 Python 依赖及项目目录')
                url = query(path)
                if url:
                    break
                time.sleep(.05)
            if not url:
                child.terminate()
                child.wait(timeout=3)
                raise ValueError('工作台启动超时')
    if example:
        url=url.replace('/#codex','/tea-jar#codex')
    return {'url':url, 'reused':reused, 'placement':'right',
            'next':'在当前 Codex 对话的右侧内置浏览器显示此 URL。优先复用同址标签，不刷新。页面自动连接。按右侧工作台编号调用 studio_state，严禁误改其他标签。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['launch','status','stop','mcp','state','apply','_serve'],
                        default='launch', nargs='?')
    parser.add_argument('--workspace')
    parser.add_argument('--example', choices=['tea-jar'])
    args = parser.parse_args()
    if args.action == '_serve':
        return serve()
    if args.action == 'mcp':
        return studio_mcp.main(launch=launch)
    if args.action == 'launch':
        result = launch(args.example)
    elif args.action == 'state':
        result = studio_mcp.call('studio_state',{'workspace':args.workspace} if args.workspace else {},panel_only=True)
    elif args.action == 'apply':
        result = studio_mcp.call('studio_apply', json.load(sys.stdin))
    else:
        url = query(endpoint(), stop=args.action=='stop')
        result = {'url':url, 'stop_requested':bool(url and args.action=='stop')}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as e:
        sys.exit(str(e))
