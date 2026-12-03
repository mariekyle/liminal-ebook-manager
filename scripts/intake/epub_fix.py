#!/usr/bin/env python3
"""epub_fix.py - set the title and/or author inside one EPUB.

Usage: epub_fix.py FILE.epub [--title "T"] [--author "A"]
Rewrites dc:title / the first dc:creator (extra creators are removed when
--author is given). mimetype stays first and stored; the file is re-checked.
"""
import argparse, html, os, re, zipfile


def fix(path, title=None, author=None):
    tmp = path + '.tmp'
    zin = zipfile.ZipFile(path); zout = zipfile.ZipFile(tmp, 'w')
    names = zin.namelist(); done = False
    for n in (['mimetype'] if 'mimetype' in names else []) + [x for x in names if x != 'mimetype']:
        b = zin.read(n)
        if n.lower().endswith('.opf') and not done:
            s = b.decode('utf-8')
            if title is not None:
                s, c = re.subn(r'(<dc:title[^>]*>).*?(</dc:title>)', lambda m: m.group(1) + html.escape(title, quote=False) + m.group(2), s, count=1, flags=re.S)
                assert c == 1, 'no dc:title'
            if author is not None:
                a = html.escape(author, quote=False)
                first = [True]
                def rep(m):
                    if first[0]:
                        first[0] = False
                        return m.group(1) + a + m.group(3)
                    return ''
                s, c = re.subn(r'(<dc:creator[^>]*>)(.*?)(</dc:creator>)', rep, s, flags=re.S)
                if c == 0:
                    s = s.replace('</metadata>', '<dc:creator>%s</dc:creator></metadata>' % a, 1)
                s = re.sub(r'(opf:file-as=")[^"]*(")', lambda m: m.group(1) + html.escape(author) + m.group(2), s)
            b = s.encode('utf-8'); done = True
        if n == 'mimetype':
            zout.writestr(zipfile.ZipInfo('mimetype'), b, compress_type=zipfile.ZIP_STORED)
        else:
            zout.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    zin.close(); zout.close()
    assert done and zipfile.ZipFile(tmp).testzip() is None
    os.replace(tmp, path)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('file'); p.add_argument('--title'); p.add_argument('--author')
    a = p.parse_args()
    fix(a.file, a.title, a.author)
    print('fixed', a.file)
