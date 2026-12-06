"""出海灵光发现师 · 零依赖 Python 服务（标准库 HTTP + SSE + SQLite）。"""
import json
import os
import re
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from server import inspiration as insp
from server import store
from server.agents import answer_followup, infer_market
from server.engine import EventStream
from server.fileparse import extract_text
from server.text_split import split_paragraphs

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(ROOT, "static")
MARKETS = ["日本", "美国", "英国", "德国", "法国", "韩国", "东南亚"]

store.init_db()
insp.init()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("HTTP_LOG"):
            super().log_message(fmt, *args)

    # ---------------------------------------------------------- helpers
    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _uid(self, query=None):
        uid = self.headers.get("X-User") or ((query or {}).get("u") or [""])[0]
        uid = re.sub(r"[^A-Za-z0-9_-]", "", uid or "")[:32] or insp.DEFAULT_USER
        insp.ensure_user(uid)
        return uid

    def _query(self):
        return parse_qs(urlparse(self.path).query)

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(n).decode() or "{}")
        except Exception:
            return None

    def _read_multipart(self):
        """读取上传表单，返回普通字段与 (文件名, 文件内容)。"""
        n = int(self.headers.get("Content-Length", "0"))
        if n <= 0 or n > 12 * 1024 * 1024:
            return None, None
        raw = self.rfile.read(n)
        header = f"Content-Type: {self.headers.get('Content-Type', '')}\r\nMIME-Version: 1.0\r\n\r\n".encode()
        message = BytesParser(policy=email_policy).parsebytes(header + raw)
        fields, upload = {}, None
        for part in message.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            name = part.get_param("name", header="content-disposition")
            payload = part.get_payload(decode=True) or b""
            filename = part.get_filename()
            if filename:
                upload = (os.path.basename(filename.replace("\\", "/")), payload)
            elif name:
                fields[name] = payload.decode("utf-8", "replace")
        return fields, upload

    def _serve(self, path):
        rel = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        full = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            self._json({"error": "not found"}, 404)
            return
        ext = os.path.splitext(full)[1]
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
                 ".ico": "image/x-icon", ".json": "application/json"}
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", types.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # ---------------------------------------------------------- GET
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._serve(path)
        if path.startswith("/static/"):
            return self._serve(path[len("/static/"):])
        if path == "/api/health":
            return self._json({"ok": True})
        if path == "/api/config":
            return self._json(insp.config())
        if path == "/api/inspiration/topics":
            q = self._query()
            uid = self._uid(q)
            return self._json({"topics": insp.list_topics(
                uid,
                (q.get("channel") or ["zhihu"])[0],
                (q.get("q") or [""])[0],
                (q.get("market") or [""])[0],
                (q.get("lang") or [""])[0],
                (q.get("sort") or ["latest"])[0],
            )})
        if path == "/api/shop/products":
            q = self._query()
            uid = self._uid(q)
            return self._json(insp.list_products(
                uid, (q.get("q") or [""])[0], (q.get("category") or [""])[0],
                (q.get("sort") or ["recommended"])[0], (q.get("maxPrice") or ["0"])[0],
            ))
        m = re.fullmatch(r"/api/shop/products/([A-Za-z0-9-]+)", path)
        if m:
            product = insp.get_product(self._uid(self._query()), m.group(1))
            return self._json(product or {"error": "product not found"}, 200 if product else 404)
        if path == "/api/me":
            return self._json(insp.me(self._uid(self._query())))
        if path == "/api/feedback":
            return self._json(insp.list_feedback())
        if path == "/api/analytics/summary":
            return self._json(insp.analytics())
        m = re.fullmatch(r"/api/missions/([A-Za-z0-9]+)", path)
        if m:
            mission = store.get_mission(m.group(1))
            return self._json(mission or {"error": "mission not found"}, 200 if mission else 404)
        m = re.fullmatch(r"/api/missions/([A-Za-z0-9]+)/stream", path)
        if m:
            return self._stream(m.group(1))
        m = re.fullmatch(r"/api/missions/([A-Za-z0-9]+)/report", path)
        if m:
            mission = store.get_mission(m.group(1))
            if not mission or not mission.get("report"):
                return self._json({"error": "report not ready"}, 404)
            return self._json(mission["report"])
        return self._json({"error": "not found"}, 404)

    # ---------------------------------------------------------- POST
    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/analyze":
            return self._analyze()
        if path == "/api/events":
            uid = self._uid()
            return self._json(insp.track(uid, self._read_json() or {}))
        if path == "/api/feedback":
            uid = self._uid()
            return self._json(insp.add_feedback(uid, self._read_json() or {}))
        if path == "/api/config":
            return self._json(insp.save_config(self._read_json() or {}))
        if path == "/api/shop/products":
            uid = self._uid()
            result = insp.create_product(uid, self._read_json() or {})
            return self._json(result, 400 if result.get("error") else 200)
        m = re.fullmatch(r"/api/shop/products/([A-Za-z0-9-]+)/(approve|purchase)", path)
        if m:
            uid = self._uid()
            if m.group(2) == "approve":
                result = insp.approve_product(m.group(1))
            else:
                result = insp.purchase(uid, m.group(1))
            return self._json(result, 400 if result.get("error") else 200)
        m = re.fullmatch(r"/api/inspiration/topics/([A-Za-z0-9-]+)/favorite", path)
        if m:
            uid = self._uid()
            return self._json({"ok": True, "favorite": insp.toggle_favorite(uid, m.group(1))})
        m = re.fullmatch(r"/api/feedback/(\d+)/resolve", path)
        if m:
            return self._json(insp.resolve_feedback(int(m.group(1))))
        m = re.fullmatch(r"/api/missions/([A-Za-z0-9]+)/cards/([A-Za-z0-9]+)/decision", path)
        if m:
            return self._decision(m.group(1), m.group(2))
        m = re.fullmatch(r"/api/missions/([A-Za-z0-9]+)/ask", path)
        if m:
            return self._ask(m.group(1))
        return self._json({"error": "not found"}, 404)

    def _analyze(self):
        content_type = self.headers.get("Content-Type", "")
        upload = None
        if content_type.startswith("multipart/form-data"):
            try:
                data, upload = self._read_multipart()
            except (ValueError, TypeError):
                data, upload = None, None
            if data is None:
                return self._json({"error": "上传内容为空或超过 12MB"}, 400)
        else:
            data = self._read_json()
        if not data:
            return self._json({"error": "invalid request"}, 400)

        text = (data.get("text") or "").strip()
        source_file = None
        if upload:
            filename, raw = upload
            if len(raw) > 10 * 1024 * 1024:
                return self._json({"error": "单个文件不能超过 10MB"}, 400)
            text = extract_text(filename, raw)
            source_file = {"name": filename, "size": len(raw)}
            if not text:
                return self._json({"error": "无法从文件中提取文本，请改用 TXT / MD 或可复制文本的 DOCX"}, 400)
        text = text[:20000]
        if not text:
            return self._json({"error": "请先输入内容、想法或上传文件"}, 400)
        mode = data.get("mode") or ("long" if len(text) > 80 else "idea")
        if mode not in ("long", "idea"):
            mode = "long"
        market = (data.get("market") or "").strip()[:24] or infer_market(text)
        if not re.fullmatch(r"[\w·&，、\- ]{1,24}", market):
            market = infer_market(text, "日本")
        agent = data.get("agent") if data.get("agent") in ("zq", "bc", "joint") else "joint"
        depth = data.get("depth") if data.get("depth") in ("quick", "standard", "deep") else "standard"
        paragraphs = split_paragraphs(text)
        mid = store.create_mission(mode, market, data.get("goal", ""), text, paragraphs, depth, agent)
        return self._json({
            "missionId": mid, "mode": mode, "market": market, "depth": depth, "agent": agent,
            "paragraphs": paragraphs, "stream": f"/api/missions/{mid}/stream",
            "text": text, "sourceFile": source_file,
        })

    def _decision(self, mid, cid):
        data = self._read_json() or {}
        decision = data.get("decision")
        if decision not in ("keep", "modify", "accept"):
            return self._json({"error": "decision must be keep/modify/accept"}, 400)
        ok = store.set_decision(mid, cid, decision)
        if not ok:
            return self._json({"error": "card not found"}, 404)
        mission = store.get_mission(mid)
        report = mission.get("report")
        if report:
            card = next((c for c in mission["cards"] if c["cardId"] == cid), None)
            if card:
                card["decision"] = decision
                for c in report.get("allCards", []) + report.get("mainCards", []):
                    if c["cardId"] == cid:
                        c["decision"] = decision
                        c["verdict"] = "用户保留" if decision == "keep" else c.get("verdict", "建议采纳")
                if decision == "keep" and card["type"] in ("keep", "insight"):
                    if not any(k.get("cardId") == cid for k in report.get("keepItems", [])):
                        report.setdefault("keepItems", []).append(card)
                store.save_report(mid, report)
        return self._json({"ok": True, "cardId": cid, "decision": decision,
                           "reply": {"who": "bc", "text": "收到。已经记进卷轴，不强制你改。"} if decision == "keep"
                           else {"who": "zq", "text": "好，这条按你的选择更新到报告里。"}})

    def _ask(self, mid):
        mission = store.get_mission(mid)
        if not mission:
            return self._json({"error": "mission not found"}, 404)
        data = self._read_json() or {}
        card = next((c for c in mission["cards"] if c["cardId"] == data.get("cardId")), None)
        if not card:
            return self._json({"error": "card not found"}, 404)
        question = (data.get("question") or "为什么这样判断？").strip()[:300]
        return self._json(answer_followup(mission, card, question))

    # ---------------------------------------------------------- SSE
    def _stream(self, mid):
        mission = store.get_mission(mid)
        if not mission:
            return self._json({"error": "mission not found"}, 404)
        if mission.get("report"):
            stream = EventStream(mission)
            stream.search = mission.get("search") or {"queries": [], "results": [], "providers": [], "market": mission["market"]}
            stream.cards = mission["cards"]
            stream.report = mission["report"]
            stream.arguments = mission["report"].get("arguments", [])
        else:
            try:
                stream = EventStream(mission).prepare()
            except Exception as exc:  # 演示版保护：不让单次分析异常打断服务
                return self._json({"error": "analysis failed", "detail": str(exc)}, 500)
            store.save_search(mid, stream.search)
            store.save_cards(mid, stream.cards)
            store.save_report(mid, stream.report)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True
        try:
            for event, payload, delay in stream.events():
                stream.run_sleep(delay)
                chunk = f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                self.wfile.write(chunk.encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            pass


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    print(f"出海灵光发现师 demo → http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
