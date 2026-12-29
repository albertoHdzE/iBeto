"""Does the PDF chat notice what is being said: a question to the paper, a word to iBeto, or something of the speaker's own?

    uv run python scripts/pdf_chat_talk.py kinds [--part dev|check|paper]    what `kind_of` makes of each sentence
    uv run python scripts/pdf_chat_talk.py talk [--part dev|check]           the replies to `itself` and `own`, to be read

Written 2026-12-23 before any code or prompt for it. `dev` may be used while changing the prompt, `check` only at the end.
`paper` = all development questions, follow-ups and requests for references: every one of them must stay a question to the paper.
"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

from pdf_chat_followups import FOLLOW
from pdf_chat_questions import Q
from pdf_chat_references import ASK, FIRST

from ibeto.config import load_config
from ibeto.pdf.session import pdf_models

DATA = Path.home() / "ibeto-data/pdfchat"
MAIN = ("What is this paper about?", ("It is about restructuring: the authors think that the same process helps people solve creative problems and "
        "understand sentences that mislead them at first."))
WHO = ("Who took part?", "Eighty-five undergraduate students took part in the first experiment and ninety-seven in the second.")
NOT = ("Do you have any other similar source to compare?", "The document cites Chuderski and Jastrzebski (2018) on insight and working memory.")
ES = ("¿De qué trata el artículo?", "Trata de cómo la gente cambia su idea de un problema o de una frase que al principio entendió mal.")
# (what was said before and its answer, what is said now, kind)
SAID = {
    "dev": [
        (None, "Oh well, thank you. I really want to ask you something about this paper, can I?", "itself"),
        (NOT, "Yeah, I know, but I mean you. Are you able to find any other similar kind of student?", "itself"),
        (NOT, "Okay, okay, stop, stop. So I want to ask you, do you have the capacity to search on internet something similar?", "itself"),
        (MAIN, ("Understood, so let me tell you, so one day I started a study on psychology, but it was more related on the structure of the brain, and it was "
         "more to do with biological kind of profiling, or in other words, it was like trying to discover a certain kind of dynamics into the brain using public "
         "data and some open repositories, so I wonder if you think it could be kind of aligned with the main subject of this paper."), "own"),
        (MAIN, "What languages do you speak?", "itself"),
        (None, "Are you a real person?", "itself"),
        (MAIN, "Can you speak a bit slower?", "itself"),
        (WHO, "That reminds me of my own students. They always read the last sentence first.", "own"),
        (MAIN, "What do you think about it, honestly?", "own"),
        (MAIN, "I don't really believe that. When I solve a puzzle I just try everything.", "own"),
        (ES, "¿Y tú puedes buscar en internet?", "itself"),
        (ES, "A mí me pasa siempre con los chistes, los entiendo tarde.", "own"),
        (MAIN, "Hast du das ganze Dokument gelesen?", "itself"),
        (MAIN, "What do the authors think about it?", "paper"),
        (WHO, "Can you tell me how they chose them?", "paper"),
        (WHO, "I think they were paid, is that right?", "paper"),
        (MAIN, "I wonder how they measured that.", "paper"),
        (MAIN, "Do you know what a Rebus puzzle is?", "paper"),
        (MAIN, "I study psychology too, so tell me, which statistical test did they use?", "paper"),
        (ES, "¿Me puedes explicar mejor el segundo experimento?", "paper"),
        (MAIN, "Can you find the part where they talk about working memory?", "paper"),
        (None, "Could you summarise it for me?", "paper"),
    ],
    "check": [
        (None, "Can we talk about this article for a while?", "itself"),
        (MAIN, "Are you connected to the internet?", "itself"),
        (MAIN, "Who made you?", "itself"),
        (NOT, "No, I am asking about you, not about the paper. Could you look for something else?", "itself"),
        (WHO, "Do you remember what I say to you tomorrow?", "itself"),
        (ES, "¿Eres una inteligencia artificial?", "itself"),
        (MAIN, "My daughter is learning to read and she makes exactly this kind of mistake.", "own"),
        (MAIN, "I worked some years with data of brain networks, and I see something similar there. What's your opinion?", "own"),
        (WHO, "Hmm, for me that is not enough people to believe it.", "own"),
        (MAIN, "Do you find this convincing yourself?", "own"),
        (ES, "Yo hice mi tesis sobre algo parecido, sobre la memoria.", "own"),
        (MAIN, "Das erinnert mich an meine Arbeit als Lehrer.", "own"),
        (MAIN, "Do you know if they controlled for intelligence?", "paper"),
        (WHO, "I guess they were all young, weren't they?", "paper"),
        (MAIN, "I am curious about the limitations.", "paper"),
        (MAIN, "Can you explain to me what an anagram has to do with it?", "paper"),
        (MAIN, "Tell me more about the garden path sentences.", "paper"),
        (ES, "¿Sabes cuántas personas participaron?", "paper"),
        (MAIN, "In my work we use bigger samples. How many people did they have here?", "paper"),
        (MAIN, "Können Sie mir sagen, was sie am Ende herausgefunden haben?", "paper"),
    ]}


def paper_said():
    asked = {q[0]: q for q in Q}
    yield from ((None, q[3], "paper") for q in Q)
    yield from (((asked[f[1]][3], asked[f[1]][5]), f[3], "paper") for f in FOLLOW)
    for part in ASK.values():
        for doc, qs in part.items():
            yield from (((FIRST[doc], "It says a little about that."), q, "paper") for q in qs)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("do", choices=("kinds", "talk"))
    p.add_argument("--part", choices=("dev", "check", "paper"), default="dev")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    cases = list(paper_said()) if a.part == "paper" else SAID[a.part]
    rows, ms = [], []
    with pdf_models(load_config()) as open_pdf:
        s = open_pdf(DATA / "pdfs/en.pdf")
        for before, said, want in cases:
            s.messages, s.language = s.messages[:1], "en"
            if before:
                s.messages += [{"role": "user", "content": before[0]}, {"role": "assistant", "content": before[1]}]
            row = {"said": said, "want": want}
            if a.do == "kinds":
                t0 = time.perf_counter()
                row["got"] = s.kind_of(said)
                ms.append((time.perf_counter() - t0) * 1000)
                if row["got"] != want:
                    print(f"BAD {want} -> {row['got']}: {said}", flush=True)
            elif want != "paper":
                row["reply"] = "".join(s.stream(said))
                row |= {"got": s.kind, "pages": s.pages}
                print(f"[{want}{'' if s.kind == want else ' -> ' + s.kind}] {said}\n      {row['reply']}  {s.pages}", flush=True)
            else:
                continue
            rows.append(row)
    wrong = Counter((r["want"], r["got"]) for r in rows if r["got"] != r["want"])
    print(f"{a.part}: {len(rows) - sum(wrong.values())} of {len(rows)} taken for the right kind; wrong: {dict(wrong)}"
          + (f"; median {sorted(ms)[len(ms) // 2]:.0f} ms" if ms else ""))
    if a.out:
        a.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
