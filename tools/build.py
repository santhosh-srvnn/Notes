#!/usr/bin/env python3
"""Build only explicit, checksum-pinned, approved public note copies. No network."""
import hashlib, html, json, pathlib, re, shutil, urllib.parse, datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
APP=ROOT/"approved"; OUT=ROOT/"docs"
SLUG=re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,78}[a-z0-9])?$")
esc=lambda s:html.escape(str(s),quote=True)
def valid_url(url):
    try:
        u=urllib.parse.urlsplit(url)
        return u.scheme in ("http","https") and bool(u.hostname) and not u.username and not u.password and not any(x.isspace() for x in url)
    except ValueError:return False
def inline(text, slugs, prefix=""):
    # Tokenize links first; no raw HTML or embeds are interpreted.
    pat=r"(!?\[\[[^\]\n]+\]\]|!?\[[^\]\n]+\]\([^()\n]+\)|`[^`\n]+`|\*\*[^*\n]+\*\*|(?<!\*)\*[^*\n]+\*)"
    result=[]
    for token in re.split(pat,text):
        if token.startswith("!") and (token.startswith("![[") or token.startswith("![")):
            raise ValueError("Embeds/images need separately reviewed static assets; remove or replace.")
        elif token.startswith("[["):
            spec=token[2:-2]; slug,_,label=spec.partition("|")
            if slug not in slugs: raise ValueError("Unresolved/unapproved internal link: use an approved public slug.")
            result.append(f'<a href="{prefix}notes/{esc(slug)}.html">{esc(label or slugs[slug])}</a>')
        elif token.startswith("[") and "](" in token:
            label,url=token[1:-1].split("](",1)
            if not valid_url(url):raise ValueError("Unapproved or unsafe link scheme; review links.")
            result.append(f'<a href="{esc(url)}" rel="noreferrer">{esc(label)}</a>')
        elif token.startswith("`") and token.endswith("`") and len(token)>2:result.append("<code>"+esc(token[1:-1])+"</code>")
        elif token.startswith("**") and token.endswith("**") and len(token)>4:result.append("<strong>"+esc(token[2:-2])+"</strong>")
        elif token.startswith("*") and token.endswith("*") and len(token)>2:result.append("<em>"+esc(token[1:-1])+"</em>")
        else:result.append(esc(token))
    return "".join(result)
def render(text, slugs):
    if text.startswith("---\n"):raise ValueError("Remove private frontmatter; supply reviewed title/tags in manifest.")
    lines=text.splitlines();out=[];para=[];items=[];kind=None;fence=None;code=[];prefix="../"
    def flush():
        nonlocal kind
        if para:out.append("<p>"+inline(" ".join(para),slugs,prefix)+"</p>");para.clear()
        if items:out.append("<"+kind+">"+"".join("<li>"+inline(x,slugs,prefix)+"</li>" for x in items)+"</"+kind+">");items.clear();kind=None
    i=0
    while i<len(lines):
        line=lines[i];i+=1
        if fence is not None:
            if line.strip().startswith("```"):out.append("<pre><code>"+esc("\n".join(code))+"</code></pre>");fence=None;code=[]
            else:code.append(line)
            continue
        if line.startswith("```"):flush();fence=True;continue
        if not line.strip():flush();continue
        h=re.match(r"^(#{1,6})\s+(.*)$",line)
        li=re.match(r"^\s*([-*]|\d+\.)\s+(.*)$",line)
        if h:flush();level=min(6,len(h[1])+1);out.append(f"<h{level}>"+inline(h[2],slugs,prefix)+f"</h{level}>")
        elif li:
            wanted="ol" if li[1][0].isdigit() else "ul"
            if wanted!=kind:flush();kind=wanted
            items.append(li[2])
        elif line.startswith(">"):flush();out.append("<blockquote>"+inline(line[1:].strip(),slugs,prefix)+"</blockquote>")
        elif line.startswith("|") and i<len(lines) and re.fullmatch(r"\s*\|?[\s:|\-]+\|?\s*",lines[i]):
            flush();headers=line.strip().strip("|").split("|");i+=1;rows=[]
            while i<len(lines) and lines[i].startswith("|"):rows.append(lines[i].strip().strip("|").split("|"));i+=1
            cell=lambda v,tag:"<"+tag+">"+inline(v.strip(),slugs,prefix)+"</"+tag+">"
            out.append('<div class="table-scroll"><table><thead><tr>'+''.join(cell(v,"th") for v in headers)+'</tr></thead><tbody>'+''.join("<tr>"+''.join(cell(v,"td") for v in row)+"</tr>" for row in rows)+"</tbody></table></div>")
        else:
            if items:flush()
            para.append(line)
    if fence is not None:raise ValueError("Unclosed code block")
    flush();return "\n".join(out)
def layout(title, body, prefix="", script=""):
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="description" content="Curated public knowledge notes."><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'"><title>{esc(title)}</title><link rel="stylesheet" href="{prefix}site.css">{script}</head>
<body><header><div class="wrap"><a class="brand" href="{prefix}index.html">Santhosh · Notes</a><nav aria-label="Main navigation"><a href="{prefix}index.html">All notes</a></nav></div></header><main class="wrap">{body}</main><footer><div class="wrap">Santhosh Saravanan · Public notes</div></footer></body></html>'''
def build():
    entries=json.loads((APP/"manifest.json").read_text(encoding="utf-8"))
    if not isinstance(entries,list):raise ValueError("Manifest must be a list")
    fields={"slug","title","summary","tags","date","sha256"};slugs={}
    for e in entries:
        if not isinstance(e,dict) or set(e)!=fields:raise ValueError("Unexpected manifest fields")
        slug=e["slug"]
        if not isinstance(slug,str) or not SLUG.fullmatch(slug) or slug in slugs:raise ValueError("Unsafe or duplicate slug")
        if not all(isinstance(e[k],str) and e[k].strip() for k in ["title","summary","date","sha256"]):raise ValueError("Invalid metadata")
        datetime.date.fromisoformat(e["date"])
        if not isinstance(e["tags"],list) or not all(isinstance(t,str) and t.strip() for t in e["tags"]):raise ValueError("Invalid tags")
        slugs[slug]=e["title"]
    expected={"manifest.json"}|{slug+".md" for slug in slugs}
    if {p.name for p in APP.iterdir()}!=expected:raise ValueError("Unexpected/unlisted approved files")
    pages={};cards=[];alltags=set()
    for e in sorted(entries,key=lambda x:(x["date"],x["title"]),reverse=True):
        slug=e["slug"];source=APP/(slug+".md")
        if source.is_symlink() or not source.is_file():raise ValueError("Not a regular note file")
        raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=e["sha256"]:raise ValueError("Approved note digest mismatch; re-review before publishing.")
        body=render(raw.decode("utf-8"),slugs)
        tags='<ul class="tags">'+''.join("<li>"+esc(t)+"</li>" for t in e["tags"])+"</ul>"
        alltags.update(e["tags"])
        date=f'<time class="date" datetime="{esc(e["date"])}">{esc(e["date"])}</time>'
        pages[slug+".html"]=layout(e["title"]+" · Notes",f'<article class="note"><a class="back" href="../index.html">← All notes</a><h1>{esc(e["title"])}</h1>{date}{tags}{body}</article>',"../")
        cards.append(f'<li class="card" data-tags="{esc(json.dumps(e["tags"],ensure_ascii=False))}"><a class="title" href="notes/{slug}.html">{esc(e["title"])}</a><p>{esc(e["summary"])}</p>{tags}{date}</li>')
    intro='<section class="intro"><div class="eyebrow">Knowledge garden</div><h1>Notes</h1><p>A public collection of curated notes, explorations and ideas.</p></section>'
    if entries:
        opts=''.join(f'<option value="{esc(t)}">{esc(t)}</option>' for t in sorted(alltags))
        section=f'<div class="toolbar"><input type="search" id="search" aria-label="Search notes" placeholder="Search titles, summaries and tags"><select id="tag" aria-label="Filter by topic"><option value="">All topics</option>{opts}</select></div><p id="count" class="count" aria-live="polite">{len(entries)} notes</p><ul class="cards">'+''.join(cards)+'</ul><p id="no-match" class="empty" hidden>No matching notes.</p>'
        script='<script src="search.js" defer></script>'
    else:section='<div class="empty">No notes have been published yet.</div>';script=''
    # Only after complete validation clear output; never copy input tree wholesale.
    if OUT.exists():shutil.rmtree(OUT)
    (OUT/"notes").mkdir(parents=True)
    for name,page in pages.items():(OUT/"notes"/name).write_text(page,encoding="utf-8")
    (OUT/"index.html").write_text(layout("Notes · Santhosh",intro+section,script=script),encoding="utf-8")
    (OUT/".nojekyll").write_text("",encoding="utf-8")
    (OUT/"404.html").write_text(layout("Note not found",'<h1>Note not found</h1><p>This note may have moved or been withdrawn.</p><p><a href="/Notes/">All notes</a></p>').replace('href="site.css"','href="/Notes/site.css"').replace('href="index.html"','href="/Notes/"'),encoding="utf-8")
    for asset in ["site.css","search.js"]:shutil.copyfile(ROOT/"tools"/asset,OUT/asset)
    print(f"Built {len(entries)} approved notes.")
if __name__=="__main__":build()
