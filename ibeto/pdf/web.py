"""PDF chat as a page in the browser: the document on one side, the conversation on the other.

A server for this computer only. The address holds a secret made new at each start, because any program or web site on
this computer can reach 127.0.0.1: without it, a site open in another tab could ask questions or show the document.
Nothing is written to disk, by the server or (no-store) by the browser: not the document, the words or the voice.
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

import numpy as np

from ibeto.packs.lesson_path import pdf_page_png, pdf_page_sizes
from ibeto.pdf.session import PdfSession
from ibeto.pdf.voice import speak_along

PAGE = Path(__file__).with_name("page.html")
MAX_BODY = 20_000  # bytes of one question
HEARD_RATE = 16_000  # what Whisper wants, and the page sends: 16-bit mono
MAX_SOUND = 2 * HEARD_RATE * 120  # bytes: two minutes
PORT = 47_821  # the same at each start if it is free: browsers remember the microphone's permission by address and port
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
           "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; connect-src 'self'; style-src 'unsafe-inline'; "
                                      "script-src 'unsafe-inline' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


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
def serve(session: PdfSession, pdf: Path, ears=None, voice=None) -> Iterator[str]:
    """The page, running on 127.0.0.1; gives its address. With `ears` (WhisperSTT) and `voice` (ZonosTTS) it can be spoken
    to, and a spoken question gets a spoken answer."""
    talk, sizes, root = Conversation(session), pdf_page_sizes(pdf), f"/{secrets.token_urlsafe(16)}/"
    picture = lru_cache(maxsize=64)(lambda n: pdf_page_png(pdf, n))

    hearing = threading.Lock()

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
                self.reply(json.dumps({"name": pdf.name, "pages": sizes, "voice": bool(ears and voice)}).encode(), "application/json")
            elif path == "turns":
                self.reply(json.dumps(talk.said()).encode(), "application/json")
            elif path and path.startswith("page/") and path[5:] in {str(n) for n in range(1, len(sizes) + 1)}:
                self.reply(picture(int(path[5:])), "image/png")
            else:
                self.refuse(404)

        def do_POST(self):
            path = self.path_inside()
            if path != "ask" and not (path == "listen" and ears):
                return self.refuse(404)
            length = self.headers.get("Content-Length", "")
            if not length.isdecimal() or int(length) > (MAX_BODY if path == "ask" else MAX_SOUND):
                return self.refuse(413)
            body = self.rfile.read(int(length))
            self.listen(body) if path == "listen" else self.ask(body)

        def listen(self, body: bytes):
            if len(body) % 2:
                return self.refuse(400)
            with hearing:
                text = ears.transcribe(np.frombuffer(body, dtype="<i2").astype(np.float32) / 32768, only_speech=True) if body else ""
            self.reply(json.dumps({"text": text}).encode(), "application/json")

        def ask(self, body: bytes):
            try:
                asked = json.loads(body)
                question, aloud = asked["question"].strip(), voice and asked.get("aloud") is True
            except (ValueError, KeyError, TypeError, AttributeError):
                question = ""
            if not question:
                return self.refuse(400)
            self.start("application/x-ndjson")
            parts, gone = talk.ask(question), threading.Event()
            if aloud:
                parts = speak_along(parts, voice, lambda: session.language, gone)
            for part in parts:  # to the end even if the page is gone, so that the conversation stays whole
                if not gone.is_set():
                    try:
                        self.wfile.write(json.dumps(part).encode() + b"\n")
                    except OSError:
                        gone.set()

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            if not isinstance(sys.exception(), ConnectionError):  # a closed tab is no error
                super().handle_error(request, client_address)

    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:  # another iBeto has it
        server = Server(("127.0.0.1", 0), Handler)
    with server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{root}"
        finally:
            server.shutdown()
