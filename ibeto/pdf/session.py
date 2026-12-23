"""A conversation about one PDF: for every question the passages are searched again and put in the prompt."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ibeto.audio.tts import detect_lang, latin_language
from ibeto.config import Config
from ibeto.core.session import ConversationSession
from ibeto.llm.lmstudio import LMStudioBackend
from ibeto.pdf.chat import Hit, Index, gather, messages, read_pdf, reference_list
from ibeto.pdf.models import KEY, embedder, embedding_server, rerank, rerank_server, server
from ibeto.pdf.talk import asks_for_references, is_courtesy
from ibeto.prompts import load_prompt

# The setting measured on the development questions (docs/research/pdf_chat_handoff_2026-12-22.md).
SIZE, OVERLAP = 450, 0  # characters in a chunk
POOL, OPENING = 40, 10  # chunks the reranker reads, and how many of them come from the start of the document
BUDGET = 2700  # characters of text in the prompt
LISTED = 2  # chunks of the document's list of references that come on top when somebody asks for references, each with the one before and after:
# a chunk alone begins or ends inside an entry, and the model then gives a title to the wrong author
LISTED_AS = "From the document's list of the works by other people that it cites (there are more in the list): "
HISTORY = 6  # earlier messages the model still sees
LANGUAGES = {"en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian", "pt": "Portuguese",
             "ja": "Japanese", "zh": "Chinese", "ar": "Arabic"}


def in_turn(*rankings: list[int]) -> list[int]:
    """The best of each ranking, then the second best of each, and so on, without repeats."""
    return list(dict.fromkeys(i for places in zip(*rankings, strict=True) for i in places))


def find(index: Index, reranker: str, *texts: str, budget: int = BUDGET, pool: int = POOL,
         opening: int = OPENING) -> tuple[list[Hit], list[int]]:
    """The text for the prompt, and the chunks it was chosen from. Several texts (what was said, and the same rewritten)
    are searched one by one and share the budget. Asked for references, some of the document's own list come on top."""
    candidates = [index.candidates(t, pool, opening) for t in texts]
    ranked = in_turn(*(rerank(reranker, t, index.chunks, c) for t, c in zip(texts, candidates, strict=True)))
    hits = gather(index.chunks, ranked, budget)
    if any(map(asks_for_references, texts)) and (listed := reference_list(index.chunks)):
        near = [i for i in index.meaning(texts[-1], len(index.chunks)) if i in set(listed)][:pool]
        best = [i for i in rerank(reranker, texts[-1], index.chunks, near) if not any(index.chunks[i].text in h.text for h in hits)]
        hits += [Hit(h.page, LISTED_AS + h.text, h.score) for h in gather(index.chunks, best[:LISTED], LISTED * budget, around=1)]
    return hits, list(dict.fromkeys(i for c in candidates for i in c))


def rewrite(backend, before: str, reply: str, question: str, language: str) -> str:
    """A follow-up ("And why?") as a question that can be searched for. It can go wrong when the subject changes, so the
    words as said are always searched too. Development cases with the answer found, of 53: both 51, rewritten alone 48,
    as said 45, the question before added 41 (docs/research/pdf_chat_computer_plan_2026-12-22.md)."""
    said = f"Last question: {before}\nAnswer: {reply}\nThey say now: {question}"
    return (backend.chat([{"role": "system", "content": load_prompt("pdf_rewrite").replace("{language}", language)},
                          {"role": "user", "content": said}]) or "").strip() or question


def language_of(text: str, before: str = "en") -> str:
    """Language code of a question; one too short to tell ("Combien ?") keeps the language `before` it."""
    if set("¿¡") & set(text):
        return "es"
    code = detect_lang(text)
    return code if code != "default" else latin_language(text, before) or before


class PdfSession(ConversationSession):
    def __init__(self, backend, search: Callable[..., list[Hit]], rewriter=None):
        super().__init__(backend, "")
        self.search, self.rewriter, self.hits, self.language = search, rewriter or backend, [], "en"
        self.courtesy = False  # the last thing said was only "thank you" or the like

    def stream(self, user_text: str, image: str | None = None) -> Iterator[str]:
        self.language, self.courtesy = language_of(user_text, self.language), is_courtesy(user_text)
        language, texts = LANGUAGES[self.language], [user_text]
        if len(self.messages) > 2:
            before, reply = (m["content"] for m in self.messages[-2:])
            texts.append(rewrite(self.rewriter, before, reply, user_text, language))
        self.hits = self.search(*dict.fromkeys(texts))
        system = messages(user_text, self.hits, language)[0]
        if any(h.text.startswith(LISTED_AS) for h in self.hits):
            system["content"] += "\n\n" + load_prompt("pdf_references")
        self.messages = [system, *self.messages[1:][-HISTORY:]]
        yield from super().stream(user_text)

    @property
    def pages(self) -> list[int]:
        """Pages of the text the last answer was made from: from the index, never from the model.
        None (an empty list) for a courtesy: the passages found for it say nothing."""
        return [] if self.courtesy else sorted({h.page for h in self.hits})


@contextmanager
def pdf_models(cfg: Config):
    """The three models of the config, running: gives open_pdf(file) -> PdfSession."""
    with embedding_server(cfg.pdf_embed_model) as eb, rerank_server(cfg.pdf_rerank_model) as rb, \
            server(cfg.pdf_model, "-c", "8192", "-np", "1", "--jinja", "--reasoning-budget", "0") as lb:
        name = Path(cfg.pdf_model).name
        backend = LMStudioBackend(f"{lb}/v1", KEY, name, temperature=0.3, max_tokens=300)
        rewriter = LMStudioBackend(f"{lb}/v1", KEY, name, temperature=0, max_tokens=100)

        def open_pdf(pdf: Path) -> PdfSession:
            index = Index(read_pdf(pdf, size=SIZE, overlap=OVERLAP), embedder(eb, cfg.pdf_embed_model))
            return PdfSession(backend, lambda *texts: find(index, rb, *texts)[0], rewriter)
        yield open_pdf
