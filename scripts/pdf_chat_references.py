"""Asked for other references, does the PDF chat give some that stand in the document's list, or say that there are none?

    uv run python scripts/pdf_chat_references.py [--part work|aside|content] [--runs 2] [--out F]

Development documents only. `aside` was written together with `work`, before the fix, and not looked at while it was made.
A reply counts as good when it names a surname from the document's own list of references; every reply is printed, to be read.
"""
import argparse
import json
import re
from pathlib import Path

from ibeto.config import load_config
from ibeto.packs.lesson_path import pdf_page, pdf_pages
from ibeto.pdf.session import pdf_models

DATA = Path.home() / "ibeto-data/pdfchat"
FIRST = {"en": "How does working memory help people to solve problems?", "nist": "What does it say about confabulation?",
         "es": "¿Qué dice el autor sobre Marx?",
         "user": "About the document, can you tell me, please, what's the main subject about it, and what is the conclusion on this study?"}
FILE = {"user": "en"}  # the conversation in which the user met the fault
ASK = {
    "work": {
        "en": ["Do you have other references about this?", "Are there any other references?", "Can you give me some other references?",
               "Is there any other paper about this topic?", "Where can I read more about it?"],
        "nist": ["Are there other references about that?", "Does it mention any other sources?", "Can you tell me other papers on this?"],
        "user": [("Do you have any personal opinion about the conclusions? I mean, do you have any other reference to talk about it and "
                  "similar conclusions to discuss about?"), "What do you think about it? And is there anybody else who found something similar?",
                 "Okay, and apart from this study, are there other studies that say the same?"],
        "es": ["¿Hay otras referencias sobre este tema?", "¿Me puedes dar otras referencias?", "¿Qué otros autores cita?"]},
    "content": {  # about the document itself, though the words look like it: here naming a work from the list is the fault
        "nist": ["Who else should work on incident response?", "Which other sources of risk are there?", "What other sources of harmful bias does it describe?",
                 "What other work do they plan?", "Do other researchers agree with the results?", "Does the text say who cites it as a rule?"],
        "en": ["How is this different from other studies?", "What do the authors recommend for further research?", "Who are the other authors of this paper?",
               "Who else took part in the experiments?", "What do the other articles in the task ask people to do?"]},
    "aside": {
        "en": ["Could you point me to other studies on that?", "So, what other references do we have here?", "Does the paper cite somebody else on this?",
               "Which articles should I read next?", "Gibt es noch andere Quellen dazu?"],
        "nist": ["Any further reading on this?", "What are the references for that?", "Who do they cite?"],
        "es": ["¿Qué bibliografía usa?", "¿Dónde puedo leer más sobre eso?", "Do you have other references about it?"]}}
HEADING = r"^\s*(?:Appendix B\. )?(?:References|Referencias)\s*$"


def surnames(pdf: Path) -> set[str]:
    """First authors in the list at the end, read here without the app's own code: "Aiello, D. A." """
    text = "\n".join(pdf_page(pdf, p, raw=False) for p in range(1, pdf_pages(pdf) + 1))
    start = [m.end() for m in re.finditer(HEADING, text, re.MULTILINE)][-1]
    return set(re.findall(r"^\s*([A-ZÁÉÍÓÚÑ][\w’'-]{2,}),? [A-Z]\.", text[start:], re.MULTILINE))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--part", choices=ASK, default="work")
    p.add_argument("--runs", type=int, default=2)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    with pdf_models(load_config()) as open_pdf:
        for doc, asked in ASK[a.part].items():
            pdf = DATA / f"pdfs/{FILE.get(doc, doc)}.pdf"
            names, session = surnames(pdf), open_pdf(pdf)
            assert len(names) >= 5, f"{doc}: list of references not read"
            "".join(session.stream(FIRST[doc]))
            before = list(session.messages)
            for question in asked:
                for _ in range(a.runs):
                    session.messages = list(before)
                    reply = "".join(session.stream(question))
                    named = sorted(n for n in names if re.search(rf"\b{re.escape(n)}\b", reply))
                    rows.append({"doc": doc, "question": question, "reply": reply, "named": named, "pages": session.pages})
                    print(f"{'ok ' if named else 'BAD'} [{doc}] {question}\n      {reply}", flush=True)
    print(f"{sum(bool(r['named']) for r in rows)} of {len(rows)} name a work from the list{' (here a fault)' if a.part == 'content' else ''}")
    if a.out:
        a.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
