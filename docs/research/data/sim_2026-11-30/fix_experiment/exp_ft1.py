import json, sys, urllib.request, concurrent.futures as cf
from pathlib import Path
from ibeto.packs.lookup import grounding, open_pack
SYS = Path("ibeto/prompts/assistant.md").read_text(encoding="utf-8").strip()
pack = open_pack(Path("/tmp/fix20/de.pack.v2.sqlite"))
Q = {"q2": "What is the plural of the German noun Problem?",
     "q3": "Correct my sentence: Ich habe gestern nach Berlin gefahren.",
     "q4": "Why is the German word Kind feminine?"}
RULE = ("Before answering, check the question against these facts. If the question assumes "
        "something the facts contradict (a wrong gender, plural, or auxiliary), say plainly "
        "that it is wrong and give the correct form. When asked to correct a sentence, check "
        "every noun gender, plural and Perfekt auxiliary against the facts before saying it is correct.")
def facts(q, note=True, aux=None):
    f = grounding(pack, q)
    if not note: f = f.split("\n\nGrammar note")[0]
    if aux: f = f.replace("Perfekt auxiliary: haben or sein", aux)
    return f
ARMS = {"ft1_base": ("ibeto-de-ft1-q4km", True, False, None), "ft1_nonote": ("ibeto-de-ft1-q4km", False, False, None)}
OLD = {
  "phone_base": ("phone", True, False, None),
  "bench_base": ("bench", True, False, None),
  "phone_nonote": ("phone", False, False, None),
  "phone_rule": ("phone", True, True, None),
  "phone_nonote_rule": ("phone", False, True, None),
}
AUX = "Perfekt auxiliary: sein (motion to a place: ich bin nach Berlin gefahren); haben only with a direct object (ich habe das Auto gefahren)"
def call(model, system, user, seed):
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.3, "top_k": 40, "top_p": 0.95, "min_p": 0.05, "repeat_penalty": 1.0,
            "max_tokens": 512, "seed": seed}
    r = urllib.request.urlopen(urllib.request.Request("http://localhost:1234/v1/chat/completions",
        json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300)
    return json.load(r)["choices"][0]["message"]["content"].strip()
jobs = []
for arm, (m, note, rule, _) in ARMS.items():
    for qid, q in Q.items():
        jobs.append((arm, qid, m, note, rule, None, q))
for arm, rule in ():
    jobs.append((arm, "q3", "phone", arm.endswith("rule") is False, rule, AUX, Q["q3"]))
N = int(sys.argv[1]); out = []
SYSTEMS = {}
for j in jobs:
    arm, qid, m, note, rule, aux, q = j
    f = facts(q, note, aux); SYSTEMS[(arm, qid)] = (f"{SYS}\n\n{f}" + (f"\n\n{RULE}" if rule else ""), len(f))
def run(j, s):
    arm, qid, m, note, rule, aux, q = j
    system, flen = SYSTEMS[(arm, qid)]; f = 'x' * flen; system = system
    return {"arm": arm, "q": qid, "seed": s, "answer": call(m, system, q, s), "facts_len": len(f)}
with cf.ThreadPoolExecutor(4) as ex:
    out = list(ex.map(lambda a: run(*a), [(j, s) for j in jobs for s in range(N)]))
json.dump(out, open("/tmp/fix20/out_ft1.json", "w"), ensure_ascii=False, indent=1)
print(len(out), "answers")
