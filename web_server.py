"""Loopback-only web adapter for the shared notebook/chat logic."""

import argparse
import json
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from engine import ROOT, build_retriever
from demo import enqueue_demo, handoff_card, log_result, navigate
from care import CareUnavailable, find_care
from personalization import chat_profile, make_setup, public_setup


def create_handler():
    sessions, resource = {}, []
    lock, model_lock = threading.RLock(), threading.Lock()
    capacity = threading.BoundedSemaphore(4)
    care_capacity = threading.BoundedSemaphore(2)
    readiness = {"state": "not_started"}

    def get_retriever():
        with model_lock:
            if not resource:
                readiness["state"] = "loading"
                try:
                    resource.append(build_retriever())
                except Exception:
                    readiness["state"] = "unavailable"
                    raise
                readiness["state"] = "ready"
        return resource[0]

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(45)

        def log_message(self, *_):
            pass

        def allowed_host(self):
            port = self.server.server_address[1]
            return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

        def session(self):
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except Exception:
                cookie = SimpleCookie()
            sid = cookie["sasa_session"].value if "sasa_session" in cookie else ""
            now = time.time()
            with lock:
                for old in [key for key, value in sessions.items() if value["expires"] < now]:
                    del sessions[old]
                if sid not in sessions:
                    if len(sessions) >= 128:
                        del sessions[min(sessions, key=lambda key: sessions[key]["expires"])]
                    sid = secrets.token_urlsafe(32)
                    sessions[sid] = {"profile": {}, "setup": None, "last_question": "", "history": [], "replies": [], "requests": [], "care_requests": [], "events": [], "queue": [], "progress": "Ready to help",
                                     "expires": now + 3600, "lock": threading.RLock()}
                state = sessions[sid]
                state["expires"] = now + 3600
            self.session_cookie = sid
            return state

        def send(self, code, payload, mime="application/json; charset=utf-8"):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if isinstance(payload, dict) else payload
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if getattr(self, "session_cookie", None):
                self.send_header("Set-Cookie", f"sasa_session={self.session_cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=3600")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed_host():
                return self.send(403, {"error": "This demo is available on localhost only."})
            path = urlsplit(self.path).path
            allowed = {
                "/": ("demo.html", "text/html; charset=utf-8"),
                "/theme.css": ("theme.css", "text/css; charset=utf-8"),
                "/onboarding.js": ("onboarding.js", "text/javascript; charset=utf-8"),
                "/assets/mama.png": (r"assets\mama.png", "image/png"),
                "/assets/leaf.png": (r"assets\leaf.png", "image/png"),
            }
            if path == "/health":
                return self.send(200, {"status": "ok", "guidance": readiness["state"]})
            if path == "/api/progress":
                state = self.session()
                return self.send(200, {"message": state["progress"]})
            if path == "/api/conversation":
                state = self.session()
                with state["lock"]:
                    return self.send(200, {"turns": state["replies"], "setup": public_setup(state["setup"], state["profile"])})
            if path not in allowed:
                return self.send(404, {"error": "Not found."})
            filename, mime = allowed[path]
            if path == "/":
                self.session()
            self.send(200, (ROOT / filename).read_bytes(), mime)

        def do_POST(self):
            origin = self.headers.get("Origin")
            scheme = "https://" if __import__("os").environ.get("VERCEL") else "http://"
            if not self.allowed_host() or (origin and origin != scheme + self.headers["Host"]):
                return self.send(403, {"error": "Please use the local Sasa Mama page."})
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send(415, {"error": "Expected a JSON request."})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError()
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError()
            except (ValueError, UnicodeDecodeError):
                return self.send(400, {"error": "Please send a shorter, valid message."})
            state = self.session()
            path = urlsplit(self.path).path
            if path == "/api/conversation":
                return self.do_GET()
            if path == "/api/care":
                if body.get("consent") is not True:
                    return self.send(400, {"error": "Location sharing requires your agreement."})
                with lock:
                    now = time.time()
                    state["care_requests"] = [t for t in state["care_requests"] if now - t < 60]
                    if len(state["care_requests"]) >= 8:
                        return self.send(429, {"error": "Please wait a minute before searching again. For urgent help, call 922 now."})
                    state["care_requests"].append(now)
                if not care_capacity.acquire(blocking=False):
                    return self.send(429, {"error": "The map search is busy. For urgent help, call 922 now."})
                try:
                    return self.send(200, find_care(body))
                except ValueError as error:
                    return self.send(400, {"error": str(error)})
                except CareUnavailable as error:
                    return self.send(503, {"error": str(error)})
                finally:
                    care_capacity.release()
            with state["lock"]:
                if path == "/api/reset":
                    state.update(profile={}, setup=None, last_question="", history=[], replies=[], events=[], queue=[])
                    return self.send(200, {"ok": True})
                if path == "/api/profile":
                    if state["history"]:
                        return self.send(409, {"error": "Please restart chat before changing setup."})
                    try:
                        setup = make_setup(body)
                    except ValueError as error:
                        return self.send(400, {"error": str(error)})
                    setup["id"] = secrets.token_urlsafe(12)
                    state["setup"] = setup
                    state["profile"] = chat_profile(setup)
                    return self.send(200, {"setup": public_setup(setup, state["profile"])})
                if path == "/api/chat":
                    question = body.get("message")
                    if not isinstance(question, str):
                        return self.send(400, {"error": "Please type a question."})
                    now = time.time()
                    state["requests"] = [t for t in state["requests"] if now - t < 60]
                    # Emergency rules must remain available even when ordinary model capacity is full.
                    from demo import language_and_query, CRISIS
                    from safety import normalize, route_question
                    _, query = language_and_query(question)
                    immediate = route_question(query)["route"] == "urgent" or CRISIS.search(normalize(query))
                    acquired = False
                    if not immediate:
                        if len(state["requests"]) >= 12 or not capacity.acquire(blocking=False):
                            return self.send(429, {"error": "The chat is busy. Please try again in a minute. If someone may be seriously unwell, call 922 or seek urgent care now."})
                        acquired = True
                        state["requests"].append(now)
                    try:
                        state["progress"] = "Checking your message..."
                        if state["setup"] and state["profile"].get("weeks_estimated"):
                            state["profile"] = chat_profile(state["setup"])
                        result = navigate(question, state["profile"], state["last_question"],
                                          get_retriever=get_retriever, use_llm=True, history=state["history"],
                                          progress=lambda message: state.update(progress=message))
                    except Exception:
                        return self.send(503, {"error": "I could not load guidance. If someone may be seriously unwell, call 922 or seek urgent care now. Do not wait for this app."})
                    finally:
                        state["progress"] = "Ready to help"
                        if acquired:
                            capacity.release()
                    state["profile"] = result["profile"]
                    if result["route"] not in {"privacy", "invalid"}:
                        state["last_question"] = question[:2000]
                        state["history"] = (state["history"] + [{"question": question[:2000],
                            "answer": result["text"][:3000], "route": result["route"]}])[-6:]
                    state["events"] = (state["events"] + [log_result(result)])[-100:]
                    public = {key: result[key] for key in ("id", "route", "text", "next_step", "safety_note")}
                    public["follow_up"] = result.get("follow_up", "")
                    public["setup"] = public_setup(state["setup"], state["profile"])
                    public["sources"] = [{key: p[key] for key in ("title", "publisher", "url")}
                                         for p in {p["url"]: p for p in result["sources"]}.values()]
                    urls = [p["url"] for p in public["sources"]]
                    source_urls = {p["id"]: p["url"] for p in result["sources"]}
                    public["paragraphs"] = [{"text": c["text"], "citations": list(dict.fromkeys(
                        urls.index(source_urls[sid]) + 1 for sid in c["source_ids"]))}
                        for c in result.get("claims", [])]
                    public["handoff"] = handoff_card(result["profile"]) if result["route"] == "urgent" else ""
                    if result["route"] not in {"privacy", "invalid"}:
                        state["replies"] = (state["replies"] + [{"question": question, "reply": public}])[-6:]
                    return self.send(200, public)
                event = next((e for e in state["events"] if e["id"] == body.get("id")), None)
                if event is None:
                    return self.send(404, {"error": "This reply has expired. Please start a new conversation."})
                if path == "/api/feedback" and type(body.get("value")) is int and body["value"] in (0, 1):
                    event["feedback"] = body["value"]
                    return self.send(200, {"ok": True})
                if path == "/api/action" and body.get("action") == "care_card":
                    if "care_card" not in event["actions"]:
                        event["actions"].append("care_card")
                    return self.send(200, {"ok": True})
                if path == "/api/callback" and body.get("consent") is True:
                    ticket = enqueue_demo(state["queue"], event["id"], True)
                    return self.send(200, {"ticket": ticket["ticket"], "message": "Demo ticket only. No request was sent and nobody will call. Do not wait for this ticket to get care."})
                return self.send(400, {"error": "Please check your selection. Callback simulation requires consent."})

    Handler.warm_up = staticmethod(get_retriever)
    return Handler


def create_server(port=8000):
    Handler = create_handler()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.warm_up = Handler.warm_up
    return server


def serve():
    parser = argparse.ArgumentParser(description="Run the Sasa Mama chatbot locally.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = create_server(args.port)
    print(f"Sasa Mama: http://127.0.0.1:{server.server_address[1]}", flush=True)
    print("General maternal-health information. Press Ctrl+C to stop.", flush=True)
    def warm_up():
        started = time.perf_counter()
        try:
            server.warm_up()
            print(f"Guidance ready in {time.perf_counter() - started:.1f}s.", flush=True)
        except Exception:
            print("Guidance warm-up failed; a question can retry. Emergency guidance remains available.", flush=True)

    threading.Thread(target=warm_up, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
