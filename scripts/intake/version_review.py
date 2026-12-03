#!/usr/bin/env python3
"""version_review.py - compare files that match a book already in a library.

Usage: version_review.py REPORT.csv SOURCE_DIR READING_DIR OUT.html
Read-only. For each file whose author+title (or title) matches a library book,
shows the file beside the library copy: chapters, words, last update, size,
and the formats the library folder holds. Choices: REPLACE (this one is newer),
ADD (extra format), DISCARD, LATER. Saves version_decisions.txt.
"""
import csv, html, os, re, sys, zipfile


def info(path):
    d = dict(author='', kb=os.path.getsize(path) // 1024, words='', chapters='', updated='', ao3='')
    if not path.lower().endswith('.epub'):
        return d
    try:
        z = zipfile.ZipFile(path)
        opf = next(n for n in z.namelist() if n.lower().endswith('.opf'))
        s = z.read(opf).decode('utf-8', 'replace')
        d['author'] = ', '.join(html.unescape(x).strip() for x in re.findall(r'<dc:creator[^>]*>(.*?)</dc:creator>', s, re.S))
        w = 0; pages = 0
        for n in z.namelist():
            if n.lower().endswith(('.xhtml', '.html', '.htm')):
                b = z.read(n).decode('utf-8', 'replace'); pages += 1
                t = re.sub(r'<[^>]+>', ' ', re.sub(r'(?is)<(head|style|script)\b.*?</\1>', '', b))
                w += len(t.split())
                if not d['chapters']:
                    m = re.search(r'Chapters:\s*</?[^>]*>?\s*(\d+\s*/\s*[\d?]+)', b) or re.search(r'Chapters:\s*(\d+\s*/\s*[\d?]+)', t)
                    if m: d['chapters'] = m.group(1).replace(' ', '')
                if not d['updated']:
                    m = re.search(r'(?:Updated|Completed):\s*(\d{4}-\d\d-\d\d)', t)
                    if m: d['updated'] = m.group(1)
                if not d['ao3']:
                    m = re.search(r'archiveofourown\.org/works/(\d+)', b)
                    if m: d['ao3'] = m.group(1)
        d['words'] = f'{w:,}'; d['pages'] = pages
    except Exception as e:
        d['words'] = '(unreadable: %s)' % str(e)[:50]
    return d


def card(label, name, i, extra=''):
    e = html.escape
    rows = ''.join(f'<tr><td>{k}</td><td>{e(str(v)) or "-"}</td></tr>' for k, v in
                   [('Author', i['author']), ('Chapters', i['chapters']), ('Words (approx)', i['words']),
                    ('Updated', i['updated']), ('AO3 work', i['ao3']), ('Size', f"{i['kb']:,} KB")])
    return f'<div class="s"><div class="l">{label}</div><div class="n">{e(name)}</div><table>{rows}</table>{extra}</div>'


def main():
    report, src, reading, out = sys.argv[1:5]
    rows = []
    for r in sorted(csv.DictReader(open(report, encoding='utf-8')), key=lambda r: r['file'].lower()):
        if not r['library_title_match'] or r['verdict'] == 'stage':
            continue
        left = card('THIS FILE', r['file'], info(os.path.join(src, r['file'])))
        right = ''
        for m in r['library_title_match'].split('; '):
            d = os.path.join(reading, m)
            files = sorted(f for f in os.listdir(d) if not f.startswith('.')) if os.path.isdir(d) else []
            ep = next((f for f in files if f.lower().endswith('.epub')), None)
            i = info(os.path.join(d, ep)) if ep else dict(author='', kb=0, words='(no EPUB in folder)', chapters='', updated='', ao3='')
            fl = '<div class="f">Formats in folder: ' + html.escape(', '.join(sorted({os.path.splitext(f)[1][1:].lower() for f in files})) or 'none') + '</div>'
            right += card('IN LIBRARY', m, i, fl)
        rows.append(f'<div class="r" data-f="{html.escape(r["file"])}"><div class="p">{left}{right}</div>'
                    '<div class="b"><button data-v="REPLACE">Replace library copy with this</button>'
                    '<button data-v="ADD">Add as extra format</button><button data-v="DISCARD">Discard</button>'
                    '<button data-v="LATER">Later</button></div></div>')
    page = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Version review</title><style>
body{background:#1c1a18;color:#ece7df;font:14px system-ui;margin:0;padding:16px;max-width:1100px}
h1{font-size:18px;margin:0 0 4px} p{color:#b8b0a5;margin:0 0 12px}
.bar{position:sticky;top:0;background:#1c1a18;padding:8px 0;z-index:2;display:flex;gap:12px;align-items:center}
.r{background:#242220;border:2px solid #3a3633;border-radius:8px;padding:12px;margin-bottom:14px}
.p{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}
.s{background:#1c1a18;border-radius:6px;padding:10px}
.l{font-size:11px;font-weight:700;color:#7fc1c2;letter-spacing:.05em}
.n{font-weight:600;margin:2px 0 6px;word-break:break-word}
td{padding:2px 12px 2px 0;font-size:13px} td:first-child{color:#b8b0a5}
.f{font-size:12px;color:#b8b0a5;margin-top:6px}
.b{margin-top:10px;display:flex;gap:8px;flex-wrap:wrap}
button{background:#4a4541;color:#ece7df;border:0;border-radius:6px;padding:10px 14px;font-size:14px;cursor:pointer}
button.on{background:#4f8a8b;color:#fff}.r.done{border-color:#4f8a8b}#dl{background:#4f8a8b;color:#fff}
</style><h1>Version review: %d files</h1>
<p>Each file matches a book already in your library. Compare, pick one per row, then download.</p>
<div class="bar"><button id="dl">Download decisions</button><span id="n"></span></div>%s
<script>
const rs=[...document.querySelectorAll('.r')],n=document.getElementById('n');
function c(){n.textContent=rs.filter(r=>r.dataset.v).length+' of '+rs.length+' decided'}
rs.forEach(r=>r.querySelectorAll('.b button').forEach(b=>b.onclick=()=>{r.dataset.v=b.dataset.v;r.classList.add('done');r.querySelectorAll('.b button').forEach(x=>x.classList.toggle('on',x===b));c()}));c();
document.getElementById('dl').onclick=()=>{const t=rs.map(r=>(r.dataset.v||'LATER')+'\\t'+r.dataset.f).join('\\n')+'\\n';const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/plain'}));a.download='version_decisions.txt';a.click()};
</script>''' % (len(rows), '\n'.join(rows))
    open(out, 'w', encoding='utf-8').write(page)
    print(len(rows), 'files ->', out)


if __name__ == '__main__':
    main()
