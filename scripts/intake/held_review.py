#!/usr/bin/env python3
"""held_review.py - one page to decide the CHECK pile.

Usage: held_review.py REPORT.csv SOURCE_DIR READING_DIR OUT.html
Read-only. For every held work (same title already in a library under another
author) it shows the new file beside the library book, with author, size and
summary, and three choices: FILE (different work), DISCARD (duplicate), LATER.
"Download decisions" saves held_decisions.txt for the next step.
"""
import csv, html, os, re, sys, zipfile
from collections import OrderedDict


def info(path):
    d = dict(title='', author='', desc='', kb=os.path.getsize(path) // 1024, ao3='')
    if not path.lower().endswith('.epub'):
        return d
    try:
        z = zipfile.ZipFile(path)
        opf = next(n for n in z.namelist() if n.lower().endswith('.opf'))
        s = z.read(opf).decode('utf-8', 'replace')
        g = lambda tag: [html.unescape(re.sub('<[^>]+>', ' ', x)).strip() for x in re.findall(r'<dc:%s[^>]*>(.*?)</dc:%s>' % (tag, tag), s, re.S)]
        d['title'] = (g('title') or [''])[0]
        d['author'] = ', '.join(g('creator'))
        desc = (g('description') or [''])[0]
        d['desc'] = re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', html.unescape(desc)))[:420]
        for n in z.namelist():
            if n.lower().endswith(('.opf', 'html', 'htm')):
                m = re.search(rb'archiveofourown\.org/works/(\d+)', z.read(n))
                if m:
                    d['ao3'] = m.group(1).decode(); break
    except Exception as e:
        d['desc'] = '(unreadable: %s)' % str(e)[:60]
    return d


def card(label, name, i):
    e = html.escape
    ao3 = f' · AO3 {e(i["ao3"])}' if i['ao3'] else ''
    return (f'<div class="s"><div class="l">{label}</div><div class="n">{e(name)}</div>'
            f'<div class="m">{e(i["author"]) or "no author in file"} · {i["kb"]:,} KB{ao3}</div>'
            f'<div class="d">{e(i["desc"]) or "<i>no summary in file</i>"}</div></div>')


def main():
    report, src, reading, out = sys.argv[1:5]
    groups = OrderedDict()
    for r in csv.DictReader(open(report, encoding='utf-8')):
        if r['verdict'].startswith('CHECK'):
            groups.setdefault(r['folder'], []).append(r)
    rows = []
    for folder, rs in sorted(groups.items(), key=lambda kv: kv[1][0]['title'].lower()):
        left = ''.join(card('NEW FILE', r['file'], info(os.path.join(src, r['file']))) for r in rs)
        right = ''
        for m in rs[0]['library_title_match'].split('; '):
            d = os.path.join(reading, m)
            eps = sorted(f for f in os.listdir(d) if not f.startswith('.')) if os.path.isdir(d) else []
            ep = next((f for f in eps if f.lower().endswith('.epub')), eps[0] if eps else None)
            i = info(os.path.join(d, ep)) if ep else dict(title='', author='', desc='(folder not found)', kb=0, ao3='')
            right += card('IN LIBRARY', m, i)
        rows.append(f'<div class="r" data-f="{html.escape(folder)}"><div class="h">{html.escape(rs[0]["title"])}</div>'
                    f'<div class="p">{left}{right}</div>'
                    '<div class="b"><button data-v="FILE">File it: different work</button>'
                    '<button data-v="DISCARD">Discard: duplicate</button><button data-v="LATER">Later</button></div></div>')
    page = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Held pile review</title><style>
body{background:#1c1a18;color:#ece7df;font:14px system-ui;margin:0;padding:16px;max-width:1100px}
h1{font-size:18px;margin:0 0 4px} p{color:#b8b0a5;margin:0 0 12px}
.bar{position:sticky;top:0;background:#1c1a18;padding:8px 0;z-index:2;display:flex;gap:12px;align-items:center}
.r{background:#242220;border:2px solid #3a3633;border-radius:8px;padding:12px;margin-bottom:14px}
.h{font-size:16px;font-weight:600;margin-bottom:8px}
.p{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}
.s{background:#1c1a18;border-radius:6px;padding:10px}
.l{font-size:11px;font-weight:700;color:#7fc1c2;letter-spacing:.05em}
.n{font-weight:600;margin:2px 0;word-break:break-word}.m{color:#b8b0a5;font-size:12px}.d{font-size:13px;margin-top:6px;color:#d6cfc5}
.b{margin-top:10px;display:flex;gap:8px;flex-wrap:wrap}
button{background:#4a4541;color:#ece7df;border:0;border-radius:6px;padding:10px 14px;font-size:14px;cursor:pointer}
button.on{background:#4f8a8b;color:#fff}.r.done{border-color:#4f8a8b}
#dl{background:#4f8a8b;color:#fff}
</style><h1>Held pile: %d works</h1>
<p>Same title already in your library under another author. Pick one per work, then download.</p>
<div class="bar"><button id="dl">Download decisions</button><span id="n"></span></div>%s
<script>
const rs=[...document.querySelectorAll('.r')],n=document.getElementById('n');
function c(){n.textContent=rs.filter(r=>r.dataset.v).length+' of '+rs.length+' decided'}
rs.forEach(r=>r.querySelectorAll('.b button').forEach(b=>b.onclick=()=>{r.dataset.v=b.dataset.v;r.classList.add('done');r.querySelectorAll('.b button').forEach(x=>x.classList.toggle('on',x===b));c()}));c();
document.getElementById('dl').onclick=()=>{const t=rs.map(r=>(r.dataset.v||'LATER')+'\\t'+r.dataset.f).join('\\n')+'\\n';const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/plain'}));a.download='held_decisions.txt';a.click()};
</script>''' % (len(rows), '\n'.join(rows))
    open(out, 'w', encoding='utf-8').write(page)
    print(len(rows), 'works ->', out)


if __name__ == '__main__':
    main()
