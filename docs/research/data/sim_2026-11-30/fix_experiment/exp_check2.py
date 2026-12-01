# Verify reviewer-2 rows N (no facts), F (clear auxiliary, no notes), M (explicit gender contrast), + generalisation probes.
import json, re, urllib.request, concurrent.futures as cf
from pathlib import Path
from ibeto.packs.lookup import grounding, open_pack
SYS = Path("ibeto/prompts/assistant.md").read_text(encoding="utf-8").strip()
pack = open_pack(Path("/tmp/fix20/de.pack.v2.sqlite"))
nonote = lambda q: grounding(pack, q).split("\n\nGrammar note")[0]
AUX_OLD = "Perfekt auxiliary: haben or sein"
AUX_NEW = ("Perfekt auxiliary: sein when it means travelling or going somewhere (er ist nach Hamburg gefahren); "
           "haben only with a direct object (er hat das Auto gefahren)")
G = {"n": ("NEUTER", "das", "masculine or feminine"), "f": ("FEMININE", "die", "masculine or neuter"), "m": ("MASCULINE", "der", "feminine or neuter")}
def gender_fix(f):
    return re.sub(r"^(\S+) — noun, ([mfn]) \((der|die|das)\)",
                  lambda m: f"{m[1]} — noun, gender: {G[m[2]][0]} ({G[m[2]][1]} {m[1]}); it is not {G[m[2]][2]}", f, flags=re.M)
Q = {"q2": "What is the plural of the German noun Problem?",
     "q3": "Correct my sentence: Ich habe gestern nach Berlin gefahren.",
     "q3b": "Correct my sentence: Wir haben letzte Woche nach Wien gefahren.",
     "q3c": "Correct my sentence: Ich habe das Auto meines Vaters gefahren.",
     "q4": "Why is the German word Kind feminine?",
     "q4b": "Why is the German word Mädchen feminine?",
     "q4c": "Why is the German word Haus masculine?",
     "q1": "Is hotel der, die or das in German?"}
ARMS = {"N_nofacts": lambda q: SYS,
        "F_aux_nonote": lambda q: f"{SYS}\n\n{nonote(q).replace(AUX_OLD, AUX_NEW)}",
        "M_gender": lambda q: f"{SYS}\n\n{gender_fix(grounding(pack, q))}",
        "BFM_all": lambda q: f"{SYS}\n\n{gender_fix(nonote(q).replace(AUX_OLD, AUX_NEW))}"}
jobs = [(a, k, f(q), q, s) for a, f in ARMS.items() for k, q in Q.items() for s in range(10)]
def call(system, user, seed):
    body = {"model": "phone", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.3, "top_k": 40, "top_p": 0.95, "min_p": 0.05, "repeat_penalty": 1.0, "max_tokens": 512, "seed": seed}
    r = urllib.request.urlopen(urllib.request.Request("http://localhost:1234/v1/chat/completions",
        json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300)
    return json.load(r)["choices"][0]["message"]["content"].strip()
print(gender_fix(nonote(Q["q4"])).splitlines()[1]); print([l for l in nonote(Q["q3b"]).splitlines() if "auxiliary" in l])
with cf.ThreadPoolExecutor(4) as ex:
    out = list(ex.map(lambda j: {"arm": j[0], "q": j[1], "seed": j[4], "answer": call(j[2], j[3], j[4])}, jobs))
json.dump(out, open("/tmp/fix20/out_check2.json", "w"), ensure_ascii=False, indent=1); print(len(out), "answers")
