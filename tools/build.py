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
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'"><title>{esc(title)}</title><link rel="stylesheet" href="{prefix}site.css">{script}</head><body><header><div class="wrap mast"><a class="brand" href="{prefix}index.html">Santhosh Saravanan</a><nav><a href="{prefix}index.html">Subjects</a><a href="{prefix}all.html">Index &amp; search</a></nav></div></header><main class="wrap">{body}</main><footer><div class="wrap">Santhosh Saravanan · Public notes</div></footer></body></html>"""

def build():
    from collections import defaultdict
    from html.parser import HTMLParser
    entries=json.loads((APP/'manifest.json').read_text(encoding='utf-8'))
    if not isinstance(entries,list): raise ValueError('Invalid manifest')
    fields={'slug','title','summary','tags','date','sha256'}; slugs={}; by={}; bodies={}; topics=defaultdict(set); paths={}; outgoing={}; incoming=defaultdict(set)
    for e in entries:
        if not isinstance(e,dict) or set(e)!=fields: raise ValueError('Unexpected manifest fields')
        s=e['slug']
        if not isinstance(s,str) or not SLUG.fullmatch(s) or s in slugs: raise ValueError('Unsafe or duplicate slug')
        if not all(isinstance(e[k],str) and e[k].strip() for k in ['title','summary','date','sha256']): raise ValueError('Invalid metadata')
        datetime.date.fromisoformat(e['date'])
        if not isinstance(e['tags'],list) or not all(isinstance(t,str) and t.strip() for t in e['tags']): raise ValueError('Invalid tags')
        slugs[s]=e['title']; by[s]=e
        paths[s]=[t for t in e['tags'] if ' / ' in t] or ['Unclassified / General']
        for t in paths[s]:
            topics[t].add(s); topics[t.split(' / ')[0]].add(s)
    if {p.name for p in APP.iterdir()} != {'manifest.json'}|{s+'.md' for s in slugs}: raise ValueError('Unexpected approved files')
    class Links(HTMLParser):
        def __init__(self): super().__init__(); self.targets=set()
        def handle_starttag(self,tag,attrs):
            if tag=='a':
                m=re.fullmatch(r'\.\./notes/([a-z0-9-]+)\.html',dict(attrs).get('href',''))
                if m and m[1] in slugs: self.targets.add(m[1])
    for s,e in by.items():
        p=APP/(s+'.md')
        if p.is_symlink() or not p.is_file(): raise ValueError('Not a regular note file')
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=e['sha256']: raise ValueError('Digest mismatch: '+s)
        bodies[s]=render(raw.decode('utf-8'),slugs)
        parser=Links(); parser.feed(bodies[s]); outgoing[s]=parser.targets-{s}
        for target in outgoing[s]: incoming[target].add(s)
    def topicfile(t): return 'topics/'+hashlib.sha256(t.encode()).hexdigest()[:20]+'.html'
    def topiclink(t,prefix=''): return f'<a href="{prefix}{topicfile(t)}">{esc(t.split(" / ")[-1])}</a>'
    def ordered(ss): return sorted(ss,key=lambda s:(slugs[s].casefold(),s))
    def listing(ss,prefix='',search=False):
        return '<ul class="note-list">'+''.join(f'<li data-search="{esc(" ".join([slugs[s],by[s]["summary"],*by[s]["tags"],*paths[s]]))}"><a href="{prefix}notes/{s}.html">{esc(slugs[s])}</a></li>' for s in ordered(ss))+'</ul>'
    pages={}; roots=sorted(t for t in topics if ' / ' not in t)
    home='<section class="intro"><div class="eyebrow">Public knowledge notes</div><h1>Knowledge Garden</h1><p>A collection of notes, concepts and ideas.</p><p><a href="all.html">Browse and search all '+str(len(entries))+' notes</a></p></section><h2>Explore by subject</h2><div class="subjects">'
    for root in roots:
        children=sorted(t for t in topics if t.startswith(root+' / '))
        home+=f'<section><h3>{topiclink(root)}</h3><ul>'+''.join(f'<li>{topiclink(t)} <small>{len(topics[t])}</small></li>' for t in children)+'</ul></section>'
    pages['index.html']=layout('Knowledge Garden',home+'</div>')
    pages['all.html']=layout('All notes','<h1>All notes</h1><input id="search" type="search" placeholder="Search titles, summaries and topics" aria-label="Search notes"><p id="count" aria-live="polite"></p>'+listing(slugs,search=True),script='<script src="search.js" defer></script>')
    for t,ss in topics.items():
        parent=t.split(' / ')[0]; crumb='<a href="../index.html">Subjects</a>'
        if parent!=t: crumb+=' / '+topiclink(parent,'../')
        children=sorted(x for x in topics if x.startswith(t+' / '))
        pages[topicfile(t)]=layout(t,f'<p class="crumb">{crumb}</p><h1>{esc(t.split(" / ")[-1])}</h1>'+(' <ul>'+''.join('<li>'+topiclink(x,'../')+'</li>' for x in children)+'</ul>' if children else '')+listing(ss,'../'),'../')
    for s,e in by.items():
        primary=paths[s][0]; parent=primary.split(' / ')[0]
        crumb='<a href="../index.html">Subjects</a> / '+topiclink(parent,'../')+' / '+topiclink(primary,'../')
        related=sorted((x for x in slugs if x!=s and set(paths[x])&set(paths[s])),key=lambda x:(-len(set(paths[x])&set(paths[s])),slugs[x].casefold()))[:6]
        extra=''
        for title,ss in [('Linked from',incoming[s]),('Related notes',related)]:
            if ss: extra+='<section class="connections"><h2>'+title+'</h2>'+listing(ss,'../')+'</section>'
        pages['notes/'+s+'.html']=layout(e['title'],f'<article class="note"><p class="crumb">{crumb}</p><h1>{esc(e["title"])}</h1><p class="meta">'+ ' · '.join(topiclink(t,'../') for t in paths[s])+'</p>'+bodies[s]+extra+'</article>','../')
    pages['404.html']=layout('Note not found','<h1>Note not found</h1><p><a href="/Notes/">Return to notes</a></p>','/Notes/')
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for name,page in pages.items():
        p=OUT/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(page,encoding='utf-8')
    (OUT/'.nojekyll').touch()
    for asset in ['site.css','search.js']: shutil.copyfile(ROOT/'tools'/asset,OUT/asset)
    print(f'Built {len(entries)} approved notes and {len(topics)} subject indexes.')
if __name__=='__main__': build()
