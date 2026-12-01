# Gemini proposal test: app code decides the verdict, model only phrases it. Same inputs/sampler as exp.py.
import json, sys, urllib.request, concurrent.futures as cf
from pathlib import Path
from ibeto.packs.lookup import grounding, open_pack
SYS = Path("ibeto/prompts/assistant.md").read_text(encoding="utf-8").strip()
pack = open_pack(Path("/tmp/fix20/de.pack.v2.sqlite"))
Q = {"q2": "What is the plural of the German noun Problem?",
     "q3": "Correct my sentence: Ich habe gestern nach Berlin gefahren.",
     "q4": "Why is the German word Kind feminine?"}
V = {"q2": "Checked by iBeto: the plural of das Problem is die Probleme.",
     "q3": "Checked by iBeto: the sentence has an error. Motion to a place with fahren takes sein, not haben. Correct sentence: Ich bin gestern nach Berlin gefahren.",
     "q4": "Checked by iBeto: the question's premise is wrong. Kind is not feminine; it is neuter: das Kind."}
TAIL = "Tell the learner this result first, then explain it simply in at most two sentences."
FACTS = {k: grounding(pack, q).split("\n\nGrammar note")[0] for k, q in Q.items()}
def systems(k):
    return {"verdict_full": f"{SYS}\n\n{FACTS[k]}\n\n{V[k]} {TAIL}",
            "verdict_tiny": f"You are iBeto, a German tutor. {V[k]} {TAIL}"}
def call(system, user, seed, temp):
    body = {"model": "phone", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temp, "top_k": 40, "top_p": 0.95, "min_p": 0.05, "repeat_penalty": 1.0, "max_tokens": 512, "seed": seed}
    r = urllib.request.urlopen(urllib.request.Request("http://localhost:1234/v1/chat/completions",
        json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300)
    return json.load(r)["choices"][0]["message"]["content"].strip()
base = {k: f"{SYS}\n\n{grounding(pack, q)}" for k, q in Q.items()}   # exactly as the app
jobs = []
for k, q in Q.items():
    for arm, s in systems(k).items():
        jobs += [(arm + "_t0.3", k, s, q, seed, 0.3) for seed in range(10)]
        jobs += [(arm + "_t0", k, s, q, seed, 0.0) for seed in range(3)]
    jobs += [("app_t0", k, base[k], q, seed, 0.0) for seed in range(3)]
with cf.ThreadPoolExecutor(4) as ex:
    out = list(ex.map(lambda j: {"arm": j[0], "q": j[1], "seed": j[4], "answer": call(j[2], j[3], j[4], j[5])}, jobs))
json.dump(out, open("/tmp/fix20/out_verdict.json", "w"), ensure_ascii=False, indent=1)
print(len(out), "answers")
