#!/usr/bin/env python3
"""cover_review.py - build a one-page cover review for EPUBs in a staging folder.

Usage: cover_review.py STAGING OUT.html
Read-only on STAGING. Every cover starts as REMOVE; tap a card to KEEP.
"Download keep list" saves keep.txt (one folder name per line) for strip_covers.py.
Sorted most-colourful first, so real artwork rises to the top and
generated text-on-flat covers sink.
"""
import base64, html, io, json, os, re, sys, zipfile, posixpath
from PIL import Image


def find_cover(z):
    opf = next((n for n in z.namelist() if n.lower().endswith('.opf')), None)
    if not opf:
        return None
    s = z.read(opf).decode('utf-8', 'replace')
    base = posixpath.dirname(opf)
    items = {}
    for m in re.finditer(r'<item\b[^>]*>', s):
        tag = m.group(0)
        i = re.search(r'\bid="([^"]+)"', tag); h = re.search(r'\bhref="([^"]+)"', tag)
        if i and h:
            items[i.group(1)] = (h.group(1), tag)
    href = None
    m = re.search(r'<meta[^>]*name="cover"[^>]*content="([^"]+)"', s) or re.search(r'<meta[^>]*content="([^"]+)"[^>]*name="cover"', s)
    if m and m.group(1) in items:
        href = items[m.group(1)][0]
    if not href:
        for h, tag in items.values():
            if 'cover-image' in tag:
                href = h; break
    if not href:
        for h, tag in items.values():
            if 'cover' in h.lower() and re.search(r'image/', tag):
                href = h; break
    if not href:
        return None
    path = posixpath.normpath(posixpath.join(base, href.split('#')[0]))
    from urllib.parse import unquote
    for cand in (path, unquote(path)):
        if cand in z.namelist():
            return cand
    return None


def main():
    staging, out = sys.argv[1], sys.argv[2]
    cards, none = [], []
    for folder in sorted(os.listdir(staging), key=str.lower):
        d = os.path.join(staging, folder)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith('.epub'):
                continue
            try:
                z = zipfile.ZipFile(os.path.join(d, f))
                c = find_cover(z)
                if not c:
                    none.append(folder); continue
                im = Image.open(io.BytesIO(z.read(c))).convert('RGB')
                small = im.resize((48, 48))
                colours = len(set(small.quantize(64).getdata()))
                im.thumbnail((240, 360))
                buf = io.BytesIO(); im.save(buf, 'JPEG', quality=70)
                cards.append(dict(folder=folder, img=base64.b64encode(buf.getvalue()).decode(), score=colours))
            except Exception as e:
                none.append(folder + '  (unreadable: ' + str(e)[:40] + ')')
            break
    cards.sort(key=lambda c: -c['score'])
    tiles = '\n'.join(
        f'<div class="c" data-f="{html.escape(c["folder"])}"><img src="data:image/jpeg;base64,{c["img"]}">'
        f'<div class="t">{html.escape(c["folder"])}</div><div class="b">REMOVE</div></div>' for c in cards)
    page = f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cover review - {html.escape(os.path.basename(out))}</title>
<style>
body{{background:#1c1a18;color:#ece7df;font:14px system-ui;margin:0;padding:16px}}
h1{{font-size:18px;margin:0 0 4px}} p{{color:#b8b0a5;margin:0 0 12px}}
.bar{{position:sticky;top:0;background:#1c1a18;padding:8px 0;z-index:2;display:flex;gap:12px;align-items:center}}
button{{background:#4f8a8b;color:#fff;border:0;border-radius:6px;padding:10px 14px;font-size:14px;cursor:pointer}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}}
.c{{background:#242220;border:3px solid #3a3633;border-radius:8px;padding:6px;cursor:pointer}}
.c img{{width:100%;aspect-ratio:2/3;object-fit:cover;border-radius:4px;opacity:.55}}
.c .t{{font-size:12px;margin-top:4px;word-break:break-word}}
.c .b{{font-size:11px;font-weight:700;color:#c98b7a;margin-top:4px}}
.c.k{{border-color:#4f8a8b}} .c.k img{{opacity:1}} .c.k .b{{color:#7fc1c2}}
ul{{color:#b8b0a5}}
</style>
<h1>Cover review: {len(cards)} covers</h1>
<p>Every cover is removed unless you tap it to KEEP. Most colourful first; generated covers sink to the bottom.</p>
<div class="bar"><button onclick="dl()">Download keep list</button><span id="n">0 kept</span></div>
<div class="g">{tiles}</div>
<h2 style="font-size:15px;margin-top:24px">No embedded cover ({len(none)}): nothing to do</h2>
<ul>{''.join('<li>'+html.escape(x)+'</li>' for x in none)}</ul>
<script>
const n=document.getElementById('n');
document.querySelectorAll('.c').forEach(c=>c.onclick=()=>{{c.classList.toggle('k');c.querySelector('.b').textContent=c.classList.contains('k')?'KEEP':'REMOVE';n.textContent=document.querySelectorAll('.c.k').length+' kept'}});
function dl(){{const t=[...document.querySelectorAll('.c.k')].map(c=>c.dataset.f).join('\\n')+'\\n';const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{{type:'text/plain'}}));a.download='keep.txt';a.click()}}
</script>'''
    open(out, 'w', encoding='utf-8').write(page)
    print(f'{len(cards)} covers, {len(none)} without -> {out}')


if __name__ == '__main__':
    main()
