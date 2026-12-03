#!/usr/bin/env python3
"""check_against_library.py - is every book in a folder already in a library?

Usage: check_against_library.py FOLDER OUT.csv --library LIB [--library LIB ...]
Read-only. Walks FOLDER at any depth, reads author and title from each EPUB
(file name as fallback), and looks for the same author + title among the
library folders. Verdicts: IN LIBRARY, TITLE ONLY (same title, other author),
NOT FOUND.
"""
import argparse, csv, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stage_intake as s

p = argparse.ArgumentParser()
p.add_argument('folder'); p.add_argument('out'); p.add_argument('--library', action='append', required=True)
a = p.parse_args()
for lib in a.library:
    names = [x for x in os.listdir(lib) if not x.startswith('.')]
    if len(names) != len(set(names)):
        sys.exit(f'Refusing: {lib} listing has duplicates. Reconnect the share.')
lib_at, lib_t = s.library_index(a.library)
known = {x for x, _ in lib_at}
rows = []
for root, _, files in os.walk(a.folder):
    for f in sorted(files):
        if f.startswith('.') or os.path.splitext(f)[1].lower() not in s.BOOK_EXT:
            continue
        path = os.path.join(root, f)
        m = s.epub_meta(path) if f.lower().endswith('.epub') else {'title': '', 'authors': []}
        authors = [x for x in m['authors'] if s.norm(x) not in s.JUNK_AUTHORS]
        title = '' if s.junk_title(m['title']) else m['title']
        ft, fa = s.from_filename(f, known)
        title = s.mechanical(s.clean_title(title) or ft)
        if not authors and fa:
            authors = [fa]
        split = [y.strip() for x in authors for y in x.replace(' & ', ', ').split(', ')]
        hit = any((s.norm(x), s.norm(title)) in lib_at for x in authors + split)
        th = lib_t.get(s.norm(title), [])
        verdict = 'IN LIBRARY' if hit else ('TITLE ONLY' if th else 'NOT FOUND')
        rows.append([verdict, os.path.relpath(path, a.folder), ', '.join(authors), title, '; '.join(th)])
rows.sort()
with open(a.out, 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh); w.writerow(['verdict', 'file', 'authors', 'title', 'library_title_match']); w.writerows(rows)
c = Counter(r[0] for r in rows)
print(len(rows), 'files:', dict(c))
