from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import socket
import sys
import time
import traceback
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import APP_NAME, __version__
from .package import MAX_ZIP_BYTES
from .runtime_paths import default_data_dir, is_frozen
from .service import App, AppError

logger = logging.getLogger("zhigeng.http")

COOKIE_NAME = "zhigeng_session"
MAX_JSON_BODY = 4 * 1024 * 1024
MAX_REQUEST_BODY = MAX_ZIP_BYTES + 1

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self'; "
    "manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


@dataclass
class HttpContext:
    app: App
    token: str
    no_auth: bool
    verbose: bool = False

    @property
    def auth_required(self) -> bool:
        return not self.no_auth

    @property
    def session_value(self) -> str:
        return hmac.new(
            b"zhigeng-session-v1", self.token.encode("utf-8"), hashlib.sha256
        ).hexdigest()


class _RequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ZhigengHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, server_address: tuple[str, int], context: HttpContext):
        self.context = context
        super().__init__(server_address, make_handler(context))

    def handle_error(self, request: Any, client_address: Any) -> None:
        logger.exception("Unhandled request error from %s", client_address)


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def make_handler(context: HttpContext) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "Zhigeng"
        sys_version = ""

        # ------------------------------------------------------------- plumbing
        def log_message(self, format: str, *args: Any) -> None:
            if context.verbose:
                logger.info("%s - %s", self.address_string(), format % args)

        def _send(
            self,
            status: int,
            body: bytes,
            *,
            content_type: str = "application/json; charset=utf-8",
            headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in SECURITY_HEADERS.items():
                self.send_header(key, value)
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, value: Any, *, headers: dict[str, str] | None = None) -> None:
            self._send(status, _json_bytes(value), headers=headers)

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

        def _read_body(self, limit: int) -> bytes:
            data = getattr(self, "_request_body", b"")
            if len(data) > limit:
                raise _RequestError(413, "请求体过大")
            return data

        def _load_request_body(self) -> None:
            self._request_body = b""
            if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                self.close_connection = True
                raise _RequestError(411, "不支持分块传输，请提供 Content-Length")
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError as exc:
                self.close_connection = True
                raise _RequestError(400, "Content-Length 无效") from exc
            if length < 0:
                self.close_connection = True
                raise _RequestError(400, "Content-Length 无效")
            if length > MAX_REQUEST_BODY:
                self.close_connection = True
                raise _RequestError(413, "请求体过大")
            if length:
                data = self.rfile.read(length)
                if len(data) != length:
                    self.close_connection = True
                    raise _RequestError(400, "请求体不完整")
                self._request_body = data

        def _read_json(self, limit: int = MAX_JSON_BODY) -> dict[str, Any]:
            raw = self._read_body(limit)
            if not raw:
                return {}
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise _RequestError(400, "请求体不是合法的 UTF-8 JSON") from exc
            if not isinstance(value, dict):
                raise _RequestError(400, "请求体必须是 JSON 对象")
            return value

        def _cookie_authenticated(self) -> bool:
            if context.no_auth:
                return True
            raw_cookie = self.headers.get("Cookie", "")
            if not raw_cookie:
                return False
            cookie = SimpleCookie()
            try:
                cookie.load(raw_cookie)
            except Exception:
                return False
            morsel = cookie.get(COOKIE_NAME)
            return bool(
                morsel
                and hmac.compare_digest(morsel.value, context.session_value)
            )

        def _bearer_authenticated(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.lower().startswith("bearer "):
                return False
            supplied = header[7:].strip()
            return bool(supplied and hmac.compare_digest(supplied, context.token))

        def _authorized(self) -> bool:
            return context.no_auth or self._cookie_authenticated() or self._bearer_authenticated()

        def _require_auth(self) -> None:
            if not self._authorized():
                raise _RequestError(401, "请先登录")
            self._check_origin()

        def _check_origin(self) -> None:
            if self.command in ("GET", "HEAD"):
                return
            origin = self.headers.get("Origin")
            if not origin:
                return
            try:
                origin_netloc = urllib.parse.urlparse(origin).netloc.lower()
            except ValueError:
                raise _RequestError(403, "请求来源无效")
            if origin_netloc and origin_netloc != self.headers.get("Host", "").lower():
                raise _RequestError(403, "跨站请求被拒绝")

        def _session_cookie_header(self) -> str:
            return (
                f"{COOKIE_NAME}={context.session_value}; Path=/; HttpOnly; SameSite=Strict; "
                "Max-Age=2592000"
            )

        def _clear_cookie_header(self) -> str:
            return f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"

        # --------------------------------------------------------------- methods
        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_HEAD(self) -> None:  # noqa: N802
            self._dispatch("HEAD")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def do_PATCH(self) -> None:  # noqa: N802
            self._dispatch("PATCH")

        def do_PUT(self) -> None:  # noqa: N802
            self._dispatch("PUT")

        def do_DELETE(self) -> None:  # noqa: N802
            self._dispatch("DELETE")

        def _dispatch(self, method: str) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            try:
                # Always consume the body first. Otherwise keep-alive connections
                # get out of sync when an endpoint does not use its request body.
                self._load_request_body()
                if path.startswith("/api/"):
                    self._dispatch_api(method, path, query)
                elif method in ("GET", "HEAD"):
                    self._serve_static(path)
                else:
                    raise _RequestError(405, "只支持 GET")
            except _RequestError as exc:
                self._error(exc.status, exc.message)
            except AppError as exc:
                self._error(exc.status, exc.message)
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:  # noqa: BLE001
                logger.error("Unhandled error for %s %s\n%s", method, path, traceback.format_exc())
                try:
                    self._error(500, "服务器内部错误，请查看服务端日志")
                except Exception:
                    pass

        # ------------------------------------------------------------------ API
        def _dispatch_api(self, method: str, path: str, query: dict[str, list[str]]) -> None:
            app = context.app

            # Public endpoints
            if path == "/api/health" and method == "GET":
                self._json(200, {"ok": True, "app": APP_NAME, "version": __version__})
                return
            if path == "/api/session" and method == "GET":
                self._json(
                    200,
                    {
                        "appName": APP_NAME,
                        "version": __version__,
                        "authRequired": context.auth_required,
                        "authenticated": self._authorized(),
                    },
                )
                return
            if path == "/api/login" and method == "POST":
                if context.no_auth:
                    self._json(200, {"ok": True})
                    return
                payload = self._read_json(4096)
                supplied = str(payload.get("token") or "")
                if not supplied or not hmac.compare_digest(supplied, context.token):
                    time.sleep(0.4)
                    raise _RequestError(401, "访问令牌不正确")
                self._json(200, {"ok": True}, headers={"Set-Cookie": self._session_cookie_header()})
                return
            if path == "/api/logout" and method == "POST":
                self._json(
                    200,
                    {"ok": True},
                    headers={"Set-Cookie": self._clear_cookie_header()},
                )
                return

            self._require_auth()
            # Exact routes
            if path == "/api/state" and method == "GET":
                self._json(200, app.state_payload())
                return
            if path == "/api/sources/import" and method == "POST":
                raw = self._read_body(MAX_ZIP_BYTES + 1)
                if len(raw) > MAX_ZIP_BYTES:
                    raise _RequestError(413, "ZIP 文件过大")
                source = app.install_zip(raw)
                self._json(201, {"source": app._serialize_source(source)})
                return
            if path == "/api/sources" and method == "POST":
                payload = self._read_json()
                files = payload.get("files")
                source = app.install_files(files)
                self._json(201, {"source": app._serialize_source(source)})
                return
            if path == "/api/notifications/read-all" and method == "POST":
                updated = app.mark_all_read()
                self._json(200, {"ok": True, "updated": updated})
                return
            if path == "/api/channels" and method == "POST":
                payload = self._read_json()
                channel = app.add_channel(payload)
                self._json(201, {"channel": app._serialize_channel(channel)})
                return
            if path == "/api/settings/ai" and method == "PUT":
                payload = self._read_json()
                ai = app.update_ai_settings(payload)
                self._json(200, {"ai": ai})
                return
            if path == "/api/ai/test" and method == "POST":
                message = app.ai_test()
                self._json(200, {"ok": True, "message": message})
                return
            if path == "/api/ai/generate" and method == "POST":
                payload = self._read_json()
                result = app.ai_generate(
                    str(payload.get("prompt") or ""), str(payload.get("schedule") or "")
                )
                self._json(200, result)
                return
            if path == "/api/settings/general" and method == "PUT":
                payload = self._read_json()
                timezone_name = app.set_timezone(str(payload.get("timezone") or ""))
                self._json(200, {"timezone": timezone_name})
                return

            # Notifications
            match = re.fullmatch(r"/api/notifications/([^/]+)/read", path)
            if match and method == "POST":
                payload = self._read_json()
                read = bool(payload.get("read", True))
                app.mark_notification_read(urllib.parse.unquote(match.group(1)), read=read)
                self._json(200, {"ok": True})
                return

            # Templates
            match = re.fullmatch(r"/api/templates/([^/]+)/install", path)
            if match and method == "POST":
                source = app.install_template(urllib.parse.unquote(match.group(1)))
                self._json(201, {"source": app._serialize_source(source)})
                return
            match = re.fullmatch(r"/api/templates/([^/]+)/download", path)
            if match and method == "GET":
                filename, data = app.template_download(urllib.parse.unquote(match.group(1)))
                self._send_zip(filename, data)
                return

            # Sources
            match = re.fullmatch(r"/api/sources/([^/]+)/run", path)
            if match and method == "POST":
                run = app.run_source(urllib.parse.unquote(match.group(1)))
                self._json(200, {"run": run})
                return
            match = re.fullmatch(r"/api/sources/([^/]+)/runs", path)
            if match and method == "GET":
                limit = 20
                if query.get("limit"):
                    try:
                        limit = int(query["limit"][0])
                    except ValueError as exc:
                        raise _RequestError(400, "limit 必须是整数") from exc
                runs = app.source_runs(urllib.parse.unquote(match.group(1)), limit)
                self._json(200, {"runs": runs})
                return
            match = re.fullmatch(r"/api/sources/([^/]+)/package", path)
            if match and method == "GET":
                filename, data = app.package_download(urllib.parse.unquote(match.group(1)))
                self._send_zip(filename, data)
                return
            match = re.fullmatch(r"/api/sources/([^/]+)", path)
            if match:
                source_id = urllib.parse.unquote(match.group(1))
                if method == "PATCH":
                    payload = self._read_json()
                    source = app.update_source(source_id, payload)
                    self._json(200, {"source": app._serialize_source(source)})
                    return
                if method == "DELETE":
                    app.delete_source(source_id)
                    self._json(200, {"ok": True})
                    return

            # Channels
            match = re.fullmatch(r"/api/channels/([^/]+)/test", path)
            if match and method == "POST":
                result = app.test_channel(urllib.parse.unquote(match.group(1)))
                self._json(200, {"result": result})
                return
            match = re.fullmatch(r"/api/channels/([^/]+)", path)
            if match:
                channel_id = urllib.parse.unquote(match.group(1))
                if method == "PATCH":
                    payload = self._read_json()
                    channel = app.update_channel(channel_id, payload)
                    self._json(200, {"channel": app._serialize_channel(channel)})
                    return
                if method == "DELETE":
                    app.delete_channel(channel_id)
                    self._json(200, {"ok": True})
                    return

            raise _RequestError(404, "接口不存在")

        def _send_zip(self, filename: str, data: bytes) -> None:
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename) or "package.zip"
            self._send(
                200,
                data,
                content_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
            )

        # --------------------------------------------------------------- static
        def _serve_static(self, path: str) -> None:
            web_dir = context.app.web_dir.resolve()
            if path in ("/", "/index.html"):
                relative = "index.html"
            elif path == "/favicon.ico":
                relative = "icons/favicon-32.png"
            else:
                try:
                    decoded = urllib.parse.unquote(path)
                except Exception as exc:
                    raise _RequestError(400, "路径无效") from exc
                relative = decoded.lstrip("/")
            if "\\" in relative or "\x00" in relative:
                raise _RequestError(404, "文件不存在")
            candidate = (web_dir / relative).resolve()
            if web_dir not in candidate.parents and candidate != web_dir:
                raise _RequestError(404, "文件不存在")
            if not candidate.is_file():
                raise _RequestError(404, "文件不存在")
            data = candidate.read_bytes()
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            if candidate.suffix == ".js":
                content_type = "text/javascript; charset=utf-8"
            elif candidate.suffix in (".html", ".htm"):
                content_type = "text/html; charset=utf-8"
            elif candidate.suffix == ".css":
                content_type = "text/css; charset=utf-8"
            elif candidate.suffix == ".webmanifest":
                content_type = "application/manifest+json; charset=utf-8"
            elif candidate.suffix == ".svg":
                content_type = "image/svg+xml"
            no_cache = candidate.suffix in (".html", ".js", ".css", ".webmanifest") or candidate.name == "sw.js"
            headers: dict[str, str] = {}
            if no_cache:
                headers["Cache-Control"] = "no-cache"
            else:
                headers["Cache-Control"] = "public, max-age=86400"
            if candidate.suffix == ".html":
                headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
            self._send(200, data, content_type=content_type, headers=headers)

    return Handler


def ensure_access_token(data_dir: Path) -> tuple[str, str]:
    """Return (token, source). Source is 'env', 'file' or 'generated'."""
    env_token = os.environ.get("ZHIGENG_TOKEN", "").strip()
    if env_token:
        if len(env_token) < 8:
            raise SystemExit("ZHIGENG_TOKEN 至少需要 8 个字符，请换一个更长的令牌。")
        return env_token, "env"
    token_file = data_dir / "access-token.txt"
    if token_file.exists():
        token = token_file.read_text(encoding="utf-8").strip()
        if len(token) >= 8:
            return token, "file"
    token = secrets.token_urlsafe(18)
    data_dir.mkdir(parents=True, exist_ok=True)
    token_file.write_text(token + "\n", encoding="utf-8")
    try:
        os.chmod(token_file, 0o600)
    except OSError:
        pass
    return token, "generated"


def make_server(
    app: App,
    *,
    token: str,
    host: str = "127.0.0.1",
    port: int = 0,
    no_auth: bool = False,
    verbose: bool = False,
) -> ZhigengHTTPServer:
    context = HttpContext(app=app, token=token, no_auth=no_auth, verbose=verbose)
    return ZhigengHTTPServer((host, port), context)


def _network_urls(host: str, port: int) -> list[str]:
    urls: list[str] = []
    if host in ("0.0.0.0", "::", ""):
        try:
            _, _, addresses = socket.gethostbyname_ex(socket.gethostname())
        except OSError:
            addresses = []
        for address in addresses:
            if address.startswith("127."):
                continue
            urls.append(f"http://{address}:{port}")
        if not urls:
            urls.append(f"http://127.0.0.1:{port}")
    else:
        shown_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
        urls.append(f"http://{shown_host}:{port}")
    return urls


def _browser_url(host: str, port: int) -> str:
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    shown_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"http://{shown_host}:{port}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="zhigeng",
        description="知更 - 只让重要的事来找你的通知聚合器",
    )
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1；手机访问请用 0.0.0.0")
    parser.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    parser.add_argument(
        "--data-dir",
        default=None,
        help="数据目录；源码运行默认为项目下的 data，打包版默认为用户数据目录",
    )
    parser.add_argument("--no-auth", action="store_true", help="关闭登录令牌（仅限本机回环地址）")
    parser.add_argument(
        "--open",
        dest="open_browser",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="启动后自动打开浏览器；打包版默认打开，源码运行默认不打开",
    )
    parser.add_argument("--verbose", action="store_true", help="输出请求日志")
    parser.add_argument("--version", action="store_true", help="显示版本后退出")
    args = parser.parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0

    if args.no_auth and args.host not in ("127.0.0.1", "localhost", "::1"):
        parser.error("--no-auth 只能与 127.0.0.1 / localhost / ::1 一起使用")
    if not (1 <= args.port <= 65535):
        parser.error("端口必须在 1-65535 之间")

    data_dir = (
        Path(args.data_dir).expanduser().resolve()
        if args.data_dir
        else default_data_dir()
    )
    data_dir.mkdir(parents=True, exist_ok=True)

    token = ""
    token_source = "disabled"
    if not args.no_auth:
        token, token_source = ensure_access_token(data_dir)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = App(data_dir, start_scheduler=True)
    try:
        server = make_server(
            app,
            token=token,
            host=args.host,
            port=args.port,
            no_auth=args.no_auth,
            verbose=args.verbose,
        )
    except OSError as exc:
        app.shutdown()
        print(f"无法监听 {args.host}:{args.port}：{exc}", file=sys.stderr)
        print("这个端口可能已被其他应用占用。如果浏览器里显示的不是知更，请换一个端口，例如：", file=sys.stderr)
        print(f"  python -m zhigeng --port 18765", file=sys.stderr)
        return 1
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    port = server.server_address[1]
    print("")
    print(f"  {APP_NAME} {__version__} - 只让重要的事来找你")
    print("  " + "-" * 46)
    for url in _network_urls(args.host, port):
        print(f"  打开页面: {url}")
    if args.no_auth:
        print("  登录认证: 已关闭（仅本机使用）")
    else:
        if token_source == "env":
            print("  登录令牌: 使用环境变量 ZHIGENG_TOKEN")
        else:
            print(f"  登录令牌: {token}")
        print("  令牌保存在数据目录的 access-token.txt 中，请勿分享给他人。")
    print(f"  时区: {app.timezone_name()}")
    print(f"  数据目录: {data_dir}")
    if args.host in ("0.0.0.0", "::"):
        print("  手机访问：连接同一局域网，打开上面的局域网地址并输入登录令牌。")
    print("  按 Ctrl+C 停止。")
    print("")
    should_open = args.open_browser if args.open_browser is not None else is_frozen()
    if should_open:
        try:
            webbrowser.open(_browser_url(args.host, port))
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\n正在停止…")
    finally:
        server.shutdown()
        server.server_close()
        app.shutdown()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
