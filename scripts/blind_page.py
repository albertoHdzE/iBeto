"""The page for blind marks, shared by voice_listen_back.py (voices) and pdf_chat_grading.py (answers). Marks stay in the
reader's browser until saved as a file; the page sends nothing."""
CSS = """body{font:16px/1.5 system-ui;max-width:860px;margin:2rem auto;padding:0 1rem;color-scheme:light dark}
.t{opacity:.75}.c{display:flex;flex-wrap:wrap;gap:.75rem;align-items:center;padding:.5rem 0;border-top:1px solid #8884}
label{padding:.4rem}input[type=text]{flex:1;min-width:10rem;font:inherit}button{font:inherit;padding:.6rem 1rem;margin:2rem 0}"""


def choices(name: str, values, hint: str) -> str:
    """One item's marks (value, or (value, label)) and its note."""
    pairs = [v if isinstance(v, tuple) else (v, v) for v in values]
    return ("<span>" + "".join(f"<label><input type=radio name={name} value={v}>{t}</label>" for v, t in pairs)
            + f"</span><input type=text data-n={name} aria-label='Note for {name}' placeholder='{hint}'>")


def html(title: str, intro: str, body: str, store: str) -> str:
    """`store`: the browser's name for these marks and the saved file's; a new sheet needs a new one."""
    return f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width"><title>{title}</title><style>
{CSS}
</style><h1>{title}</h1><p>{intro}</p>
{body}<button id=s>Save my marks</button> <span id=n></span><script>
const K='{store}',m=JSON.parse(localStorage[K]||'{{}}');
const all=new Set([...document.querySelectorAll('input[type=radio]')].map(i=>i.name));
const count=()=>n.textContent=[...all].filter(x=>m[x]?.mark!=null).length+' of '+all.size+' marked';
for(const i of document.querySelectorAll('input')){{const n=i.dataset.n||i.name,f=i.dataset.n?'note':'mark';
 if(f=='note')i.value=m[n]?.note||'';else i.checked=String(m[n]?.mark)==i.value;
 i.oninput=()=>{{(m[n]??={{}})[f]=f=='mark'&&!isNaN(i.value)?+i.value:i.value;localStorage[K]=JSON.stringify(m);count()}}}}
count();s.onclick=()=>{{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(m,null,1)]));
 a.download=K+'.json';a.click()}}</script></html>"""
