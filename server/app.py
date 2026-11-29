import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .api import ApiError, SolvedApi
from .service import Service
from .config import load_env
from .snapshots import SnapshotStore


def handler_for(service, extension_ids=()):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def origin(self):
            origin = self.headers.get("Origin")
            if origin is None:
                return None
            match = re.fullmatch(r"chrome-extension://([a-p]{32})", origin)
            if not match or extension_ids and match[1] not in extension_ids:
                raise ApiError(403, "ORIGIN_DENIED", "허용되지 않은 확장 프로그램이야.")
            return origin

        def reply(self, status, data, retry_after=None):
            try:
                self._reply(status, data, retry_after)
            except ConnectionError:
                pass

        def _reply(self, status, data, retry_after=None):
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            if getattr(self, "allowed_origin", None):
                self.send_header("Access-Control-Allow-Origin", self.allowed_origin)
                self.send_header("Vary", "Origin")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if retry_after:
                self.send_header("Retry-After", str(retry_after))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            try:
                self.allowed_origin = self.origin()
                if urlsplit(self.path).path != '/api/profile/refresh':
                    raise ApiError(404, 'NOT_FOUND', '지원하지 않는 기능이야.')
                self.send_response(204)
                if self.allowed_origin:
                    self.send_header('Access-Control-Allow-Origin', self.allowed_origin)
                    self.send_header('Vary', 'Origin')
                self.send_header('Access-Control-Allow-Methods', 'POST')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                self.end_headers()
            except ApiError as error:
                self.reply(error.status, {'error': {'code': error.code, 'message': str(error)}})

        def do_POST(self):
            try:
                if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
                    raise ApiError(403, 'HOST_DENIED', '로컬 서버 주소를 확인해 줘.')
                self.allowed_origin = self.origin()
                if self.path != '/api/profile/refresh' or self.headers.get('Transfer-Encoding'):
                    raise ApiError(404, 'NOT_FOUND', '지원하지 않는 기능이야.')
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 1024:
                        raise ValueError()
                    body = json.loads(self.rfile.read(length))
                except (ValueError, UnicodeError):
                    raise ApiError(400, 'INVALID_BODY', '조회할 계정 정보를 확인해주세요.') from None
                if not isinstance(body, dict) or set(body) != {'handle'}:
                    raise ApiError(400, 'INVALID_BODY', '조회할 계정 정보를 확인해주세요.')
                self.reply(200, service.refresh(body['handle']))
            except ApiError as error:
                self.reply(error.status, {'error': {'code': error.code, 'message': str(error), 'retryAfter': error.retry_after}}, error.retry_after)
            except ConnectionError:
                pass
            except Exception:
                logging.exception('Refresh failed')
                self.reply(500, {'error': {'code': 'INTERNAL_ERROR', 'message': '서버 처리 중 오류가 발생했어.'}})

        def do_GET(self):
            try:
                if self.headers.get("Host") not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
                    raise ApiError(403, "HOST_DENIED", "로컬 서버 주소를 확인해 줘.")
                self.allowed_origin = self.origin()
                url = urlsplit(self.path)
                params = parse_qs(url.query, keep_blank_values=True)
                if any(len(v) != 1 for v in params.values()):
                    raise ApiError(400, "INVALID_PARAMS", "중복된 요청 값이 있어.")
                params = {k: v[0] for k, v in params.items()}
                if url.path == "/health" and not params:
                    data = {"ok": True, "apiVersion": 4}
                elif url.path == "/api/profile" and set(params) == {"handle"}:
                    data = service.profile(params["handle"])
                else:
                    data = self.feature(url.path, params)
                self.reply(200, data)
            except ApiError as exc:
                self.reply(exc.status, {"error": {"code": exc.code, "message": str(exc), "retryAfter": exc.retry_after}}, exc.retry_after)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                logging.exception("Request failed")
                self.reply(500, {"error": {"code": "INTERNAL_ERROR", "message": "서버 처리 중 오류가 발생했어."}})

        def feature(self, path, params):
            if path in {'/api/tags', '/api/inner'} and {'handle'} <= set(params) <= {'handle', 'goal', 'difficulty', 'mode', 'snapshotAt', 'snapshotRevision'}:
                return service.analyze_tags(params) if path == '/api/tags' else service.analyze_inner(params)
            if path == "/api/analysis" and {"handle"} <= set(params) <= {"handle", "goal", "difficulty", "mode", "snapshotAt", "snapshotRevision"}:
                return service.analyze(params)
            if path == "/api/recommend" and {"handle"} <= set(params) <= {"handle", "goal", "difficulty", "mode", "weak", "snapshotAt", "snapshotRevision"}:
                return service.recommend(params)
            raise ApiError(404, "NOT_FOUND", "지원하지 않는 기능이야.")

    return Handler


def main():
    load_env()
    port = int(os.environ.get("PORT", "8765"))
    api = SolvedApi(os.environ.get("SOLVED_CLIENT_ID", ""), os.environ.get("SOLVED_CLIENT_SECRET", ""))
    ids = tuple(filter(None, os.environ.get("ALLOWED_EXTENSION_IDS", "").split(",")))
    store = SnapshotStore(os.environ.get('DATA_PATH', '.local/algosaurus.sqlite3'))
    limit = int(os.environ.get('DAILY_REFRESH_LIMIT', '20'))
    if not 1 <= limit <= 100:
        raise ValueError('DAILY_REFRESH_LIMIT must be between 1 and 100')
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_for(Service(api, store, limit), ids))
    print(f"Algosaurus: http://127.0.0.1:{port} (solved.ac API v4)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()


if __name__ == "__main__":
    main()
