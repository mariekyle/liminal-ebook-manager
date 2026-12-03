#!/usr/bin/env python3
"""strip_covers.py - remove the embedded cover from staged EPUBs (FanFiction only).

Usage: strip_covers.py STAGING KEEP.txt [--apply]
Default is a dry run. Folders named in KEEP.txt are left alone.
Removes: the cover image file and its manifest item, the cover <meta>,
the cover-image property, the guide "cover" reference, and takes a cover
page (xhtml whose only content is the cover image) out of the spine and
blanks it, so any table-of-contents link to it still resolves.
In-story images are never touched. Each changed EPUB is re-checked.
Refuses to run on anything that is not a staging folder.
"""
import os, re, sys, zipfile, posixpath
from urllib.parse import unquote
from xml.dom import minidom
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cover_review import find_cover

BLANK = ('<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml">'
         '<head><title></title></head><body></body></html>\n')


def plan(z):
    cover = find_cover(z)
    if not cover:
        return None
    opf = next(n for n in z.namelist() if n.lower().endswith('.opf'))
    base = posixpath.dirname(opf)
    rel = lambda p: posixpath.relpath(p, base) if base else p
    s = z.read(opf).decode('utf-8')
    items = {}
    for m in re.finditer(r'<item\b[^>]*>', s):
        tag = m.group(0)
        i = re.search(r'\bid="([^"]+)"', tag); h = re.search(r'\bhref="([^"]+)"', tag)
        if i and h:
            full = posixpath.normpath(posixpath.join(base, unquote(h.group(1).split('#')[0])))
            items[i.group(1)] = (full, tag)
    img_id = next((i for i, (p, _) in items.items() if p == cover), None)
    # cover pages: xhtml in the manifest that shows the cover image and has no text
    pages = []
    for i, (p, tag) in items.items():
        if 'xhtml' in tag or p.lower().endswith(('.xhtml', '.html', '.htm')):
            try:
                body = z.read(p).decode('utf-8', 'replace')
            except KeyError:
                continue
            if posixpath.basename(cover) in body:
                text = re.sub(r'<[^>]+>', ' ', re.sub(r'(?is)<(head|style|script)\b.*?</\1>', '', body))
                if len(text.split()) <= 3:
                    pages.append((i, p))
    return dict(opf=opf, s=s, cover=cover, img_id=img_id, pages=pages)


def apply(path, pl):
    s = pl['s']
    if pl['img_id']:
        s = re.sub(r'<item\b[^>]*\bid="%s"[^>]*/?>' % re.escape(pl['img_id']), '', s)
        s = re.sub(r'<meta\b[^>]*name="cover"[^>]*/?>', '', s)
    for pid, _ in pl['pages']:
        s = re.sub(r'<itemref\b[^>]*\bidref="%s"[^>]*/?>' % re.escape(pid), '', s)
    s = re.sub(r'<reference\b[^>]*type="cover"[^>]*/?>', '', s)
    s = re.sub(r'\sproperties="cover-image"', '', s)
    s = re.sub(r'properties="([^"]*)"', lambda m: 'properties="%s"' % ' '.join(w for w in m.group(1).split() if w != 'cover-image'), s)
    s = s.replace(' properties=""', '')
    minidom.parseString(s.encode('utf-8'))          # OPF must still be valid XML
    blank = {p for _, p in pl['pages']}
    tmp = path + '.tmp'
    zin = zipfile.ZipFile(path); zout = zipfile.ZipFile(tmp, 'w')
    names = zin.namelist()
    for n in (['mimetype'] if 'mimetype' in names else []) + [x for x in names if x != 'mimetype']:
        if n == pl['cover']:
            continue
        b = s.encode('utf-8') if n == pl['opf'] else (BLANK.encode() if n in blank else zin.read(n))
        if n == 'mimetype':
            zout.writestr(zipfile.ZipInfo('mimetype'), b, compress_type=zipfile.ZIP_STORED)
        else:
            zout.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    zin.close(); zout.close()
    z = zipfile.ZipFile(tmp)
    assert z.testzip() is None
    os.replace(tmp, path)


def strip(path):
    """Strip until no cover is left (some EPUBs carry two). Returns passes."""
    for n in range(1, 4):
        pl = plan(zipfile.ZipFile(path))
        if not pl:
            return n - 1
        apply(path, pl)
    if plan(zipfile.ZipFile(path)):
        raise RuntimeError(f'cover still present after 3 passes: {path}')
    return 3


def main():
    staging, keepf = sys.argv[1], sys.argv[2]
    do = '--apply' in sys.argv
    if not os.path.basename(os.path.normpath(staging)).startswith('____Intake'):
        sys.exit('Refusing: only runs on the ____Intake staging folder.')
    keep = {l.strip() for l in open(keepf, encoding='utf-8') if l.strip()}
    folders = [f for f in os.listdir(staging) if os.path.isdir(os.path.join(staging, f))]
    unknown = keep - set(folders)
    if unknown:
        sys.exit(f'Keep list names folders not in staging: {sorted(unknown)}')
    n_strip = n_keep = n_none = 0
    for folder in sorted(folders, key=str.lower):
        for f in os.listdir(os.path.join(staging, folder)):
            if not f.lower().endswith('.epub'):
                continue
            p = os.path.join(staging, folder, f)
            pl = plan(zipfile.ZipFile(p))
            if not pl:
                n_none += 1; continue
            if folder in keep:
                n_keep += 1; continue
            n_strip += 1
            print(('STRIP ' if do else 'would strip ') + folder + f'  [cover page{"s" if len(pl["pages"]) != 1 else ""}: {len(pl["pages"])}]')
            if do:
                strip(p)
    print(f'{"APPLIED" if do else "DRY RUN"}: {n_strip} stripped, {n_keep} kept, {n_none} had no cover')


if __name__ == '__main__':
    main()
