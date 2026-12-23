"""PDF chat as a page in the browser: the document on one side, the conversation on the other.

A server for this computer only. The address holds a secret made new at each start, because any program or web site on
this computer can reach 127.0.0.1: without it, a site open in another tab could ask questions or show the document.
Nothing is written to disk, by the server or (no-store) by the browser.
"""
import json
import secrets
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ibeto.packs.lesson_path import pdf_page_png, pdf_page_sizes
from ibeto.pdf.session import PdfSession

PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 20_000  # bytes of one question
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
           "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; connect-src 'self'; style-src 'unsafe-inline'; "
                                      "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


class Conversation:
    """One session shared by all tabs: one question at a time, and what was said, for a page that is loaded again."""

    def __init__(self, session: PdfSession):
        self.session, self.turns, self.lock = session, [], threading.Lock()

    def ask(self, question: str) -> Iterator[dict]:
        """{"text": ...} as it is written, then {"pages": [...]}, or {"error": ...} and the turn is forgotten."""
        with self.lock:
            before, text = list(self.session.messages), ""
            try:
                for delta in self.session.stream(question):
                    text += delta
                    yield {"text": delta}
            except Exception as exc:  # whatever a model server does, the page must say so and stay usable
                self.session.messages = before
                print(f"PDF chat: {exc!r}", file=sys.stderr)
                yield {"error": "The answer could not be written. Please ask again."}
                return
            self.turns.append({"question": question, "answer": text, "pages": self.session.pages})
            yield {"pages": self.session.pages}

    def said(self) -> list[dict]:
        with self.lock:  # waits for an answer being written
            return list(self.turns)


@contextmanager
def serve(session: PdfSession, pdf: Path) -> Iterator[str]:
    """The page, running on a free port of 127.0.0.1; gives its address."""
    talk, sizes, root = Conversation(session), pdf_page_sizes(pdf), f"/{secrets.token_urlsafe(16)}/"
    picture = lru_cache(maxsize=64)(lambda n: pdf_page_png(pdf, n))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # the address is a secret, and questions are private
            pass

        def start(self, kind: str, status: int = 200, length: int | None = None):
            self.send_response(status)
            for k, v in {**HEADERS, "Content-Type": kind}.items():
                self.send_header(k, v)
            if length is not None:
                self.send_header("Content-Length", str(length))
            self.end_headers()

        def reply(self, body: bytes, kind: str, status: int = 200):
            self.start(kind, status, len(body))
            self.wfile.write(body)

        def refuse(self, status: int):
            self.reply(b"", "text/plain", status)

        def path_inside(self) -> str | None:
            given = self.path.encode()
            return self.path[len(root):] if secrets.compare_digest(given[:len(root)], root.encode()) else None

        def do_GET(self):
            path = self.path_inside()
            if path == "":
                self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "document":
                self.reply(json.dumps({"name": pdf.name, "pages": sizes}).encode(), "application/json")
            elif path == "turns":
                self.reply(json.dumps(talk.said()).encode(), "application/json")
            elif path and path.startswith("page/") and path[5:] in {str(n) for n in range(1, len(sizes) + 1)}:
                self.reply(picture(int(path[5:])), "image/png")
            else:
                self.refuse(404)

        def do_POST(self):
            if self.path_inside() != "ask":
                return self.refuse(404)
            length = self.headers.get("Content-Length", "")
            if not length.isdecimal() or int(length) > MAX_BODY:
                return self.refuse(413)
            try:
                question = json.loads(self.rfile.read(int(length)))["question"].strip()
            except (ValueError, KeyError, TypeError, AttributeError):
                question = ""
            if not question:
                return self.refuse(400)
            self.start("application/x-ndjson")
            here = True
            for part in talk.ask(question):  # to the end even if the page is gone, so that the conversation stays whole
                if here:
                    try:
                        self.wfile.write(json.dumps(part).encode() + b"\n")
                    except OSError:
                        here = False

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            if not isinstance(sys.exception(), ConnectionError):  # a closed tab is no error
                super().handle_error(request, client_address)

    with Server(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{root}"
        finally:
            server.shutdown()
