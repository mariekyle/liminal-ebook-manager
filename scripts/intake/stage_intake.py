#!/usr/bin/env python3
"""stage_intake.py - build D-037 folders for new books OUTSIDE the library.

Default is a dry run: reads files, writes a report, touches nothing.
With --apply it COPIES each work's files into one folder per work in the
staging dir. It never moves, renames or deletes source files, and never
writes inside a library.

Folder pattern (D-037):
  Author - Title
  Author - [Series NN] Title
  up to 3 authors comma-separated, else "First et al."

Mechanical title clean-up (applied to the staged EPUB copy and the folder name):
  emoji and symbols removed, trailing "?" "_" removed, spaces collapsed.
Judgment clean-ups are only flagged in the report (column "flag").

Not staged, listed for fixing first: no author, swapped author/title,
already in a library, same title in a library under another author,
two works resolving to one folder name.
"""
import argparse, csv, html, os, re, shutil, sys, zipfile, unicodedata
from collections import defaultdict, Counter

BOOK_EXT = {'.epub', '.pdf', '.mobi', '.azw3', '.html', '.htm', '.txt', '.m4b', '.mp3'}
ILLEGAL = re.compile(r'[\\/:*?"<>|]')
TAGALONG = re.compile(r'(\s-\s*d\.?\s*m\.?\s*x\s*h\.?\s*g\.?|dramione (mini|one[- ]shot|story)|\[rated|\(traducci|\bpart \d+\b|\bbook \d+\b|\bvol(ume)?\.? \d+\b)', re.I)


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').lower()
    return re.sub(r'[^a-z0-9]', '', s)


def clean_title(t):
    t = re.sub(r'\s*\(\d{4,}\)\s*$', '', t)            # trailing AO3 id
    t = re.sub(r'\s*\[(rated|complete)[^\]]*\]', '', t, flags=re.I)
    t = re.sub(r'\s*\[Rated\w*\]', '', t, flags=re.I)
    return t.strip()


def mechanical(t):
    """Emoji/symbols out, trailing ? and _ out, spaces collapsed."""
    t = unicodedata.normalize('NFC', t)
    t = ''.join(c for c in t if unicodedata.category(c) not in ('So', 'Sk', 'Cs', 'Co')
                and c not in '‍️')
    t = re.sub(r'[\s?_]+$', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def epub_meta(path):
    meta = {'title': '', 'authors': [], 'series': '', 'index': ''}
    try:
        z = zipfile.ZipFile(path)
        opf = next((n for n in z.namelist() if n.lower().endswith('.opf')), None)
        if not opf:
            return meta
        s = z.read(opf).decode('utf-8', 'replace')
        m = re.search(r'<dc:title[^>]*>(.*?)</dc:title>', s, re.S)
        if m: meta['title'] = html.unescape(re.sub('<[^>]+>', '', m.group(1))).strip()
        meta['authors'] = [html.unescape(a).strip() for a in re.findall(r'<dc:creator[^>]*>(.*?)</dc:creator>', s, re.S) if a.strip()]
        m = re.search(r'name="calibre:series"\s+content="([^"]+)"', s) or re.search(r'content="([^"]+)"\s+name="calibre:series"', s)
        if m: meta['series'] = html.unescape(m.group(1)).strip()
        m = re.search(r'name="calibre:series_index"\s+content="([^"]+)"', s) or re.search(r'content="([^"]+)"\s+name="calibre:series_index"', s)
        if m: meta['index'] = m.group(1).strip()
        if not meta['series']:
            m = re.search(r'<meta[^>]*property="belongs-to-collection"[^>]*>(.*?)</meta>', s, re.S)
            if m:
                meta['series'] = html.unescape(m.group(1)).strip()
                m2 = re.search(r'property="group-position"[^>]*>(.*?)</meta>', s, re.S)
                if m2: meta['index'] = m2.group(1).strip()
    except Exception as e:
        meta['error'] = str(e)
    return meta


def set_epub_title(path, new_title):
    """Rewrite dc:title inside an EPUB in place (mimetype stays first, stored)."""
    tmp = path + '.tmp'
    zin = zipfile.ZipFile(path)
    zout = zipfile.ZipFile(tmp, 'w')
    names = zin.namelist()
    order = (['mimetype'] if 'mimetype' in names else []) + [n for n in names if n != 'mimetype']
    done = False
    for n in order:
        b = zin.read(n)
        if n.lower().endswith('.opf') and not done:
            s = b.decode('utf-8')
            s, c = re.subn(r'(<dc:title[^>]*>).*?(</dc:title>)',
                           lambda m: m.group(1) + html.escape(new_title, quote=False) + m.group(2),
                           s, count=1, flags=re.S)
            done = c == 1
            b = s.encode('utf-8')
        if n == 'mimetype':
            zout.writestr(zipfile.ZipInfo('mimetype'), b, compress_type=zipfile.ZIP_STORED)
        else:
            zout.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    zin.close(); zout.close()
    if not done:
        os.remove(tmp)
        raise RuntimeError(f'no dc:title in {path}')
    os.replace(tmp, path)
    zipfile.ZipFile(path).testzip()


JUNK_AUTHORS = {'unknown', 'unknownauthor', 'author', 'admin', 'user'}


def junk_title(t):
    """A title that is really an id, hash or slug, not a title."""
    t = (t or '').strip()
    return (not t) or (' ' not in t and (len(t) >= 16 or re.fullmatch(r'[0-9a-f-]{8,}', t, re.I) is not None))


def from_filename(fname, known_authors):
    """Guess (title, author) from a file name. Returns author '' if unsure."""
    stem = os.path.splitext(fname)[0]
    stem = re.sub(r'\s*\(\d{4,}\)\s*$', '', stem)
    m = re.match(r'^(.*?)\s+by\s+(.+)$', stem)
    if m: return clean_title(m.group(1)), m.group(2).strip()
    if ' - ' in stem:
        a, b = stem.split(' - ', 1)
        if re.search(r'\[Rated', a, re.I): return clean_title(a), b.strip()
        if re.search(r'\[Rated', b, re.I): return clean_title(b), a.strip()
        if norm(a) in known_authors: return clean_title(b), a.strip()
        if norm(b) in known_authors: return clean_title(a), b.strip()
        return clean_title(a), b.strip()      # most dumps use "Title - Author"
    return clean_title(stem), ''


def fmt_index(i):
    try:
        f = float(i)
    except ValueError:
        return i
    if f.is_integer(): return f'{int(f):02d}'
    w, d = str(f).split('.')
    return f'{int(w):02d}.{d}'


def folder_name(authors, title, series, index):
    if not authors:
        return None
    a = ', '.join(authors) if len(authors) <= 3 else f'{authors[0]} et al.'
    s = f'[{series} {fmt_index(index)}] ' if series and index else (f'[{series}] ' if series else '')
    name = f'{a} - {s}{title}'
    return ILLEGAL.sub('_', name).rstrip('. ')


def library_index(lib_dirs):
    at, t = set(), defaultdict(list)
    for lib in lib_dirs:
        for f in os.listdir(lib):
            if ' - ' not in f: continue
            a, rest = f.split(' - ', 1)
            rest = re.sub(r'^\[[^\]]*\]\s*', '', rest)
            for one in a.replace(' et al.', '').split(', '):
                at.add((norm(one), norm(rest)))
            t[norm(rest)].append(os.path.join(os.path.basename(lib), f))
    return at, t


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source', help='folder of new book files (flat)')
    p.add_argument('staging', help='staging folder, outside every library')
    p.add_argument('--library', action='append', required=True, help='library folder to check duplicates against (repeatable)')
    p.add_argument('--only', help='text file listing the file names to include (one per line)')
    p.add_argument('--report', default='intake_report.csv')
    p.add_argument('--expect', action='append', default=[], metavar='LIB=N',
                   help='book count BookOrbit shows for a library, e.g. FanFiction=2510; refuses to run if the folder listing disagrees')
    p.add_argument('--approve', help='text file of folder names reviewed by hand; their CHECK verdict becomes stage')
    p.add_argument('--ledger', help='text file of source files already staged; they are skipped, and --apply appends to it')
    p.add_argument('--apply', action='store_true', help='copy files into staging (default: dry run)')
    a = p.parse_args()

    for lib in a.library:
        if os.path.abspath(a.staging).startswith(os.path.abspath(lib)):
            sys.exit('Refusing: staging is inside a library.')

    files = sorted(f for f in os.listdir(a.source) if not f.startswith('.') and os.path.splitext(f)[1].lower() in BOOK_EXT)
    if a.only:
        wanted = {l.strip() for l in open(a.only, encoding='utf-8') if l.strip()}
        missing = wanted - set(files)
        if missing: sys.exit(f'Not found in source: {sorted(missing)}')
        files = [f for f in files if f in wanted]

    done_before = set()
    if a.ledger and os.path.exists(a.ledger):
        done_before = {l.strip() for l in open(a.ledger, encoding='utf-8') if l.strip()}
    skipped = [f for f in files if f in done_before]
    files = [f for f in files if f not in done_before]

    expect = dict(e.split('=', 1) for e in a.expect)
    for lib in a.library:
        names = [x for x in os.listdir(lib) if not x.startswith('.')]
        if len(names) != len(set(names)):
            sys.exit(f'Refusing: {lib} listing has duplicate entries ({len(names)} entries, {len(set(names))} distinct). Reconnect the share.')
        want = expect.get(os.path.basename(os.path.normpath(lib)))
        if want is None:
            sys.exit(f'Refusing: pass --expect {os.path.basename(os.path.normpath(lib))}=N (the count BookOrbit shows).')
        if len(names) != int(want):
            sys.exit(f'Refusing: {lib} lists {len(names)} folders, BookOrbit shows {want}.')

    lib_at, lib_t = library_index(a.library)
    known = {x for x, _ in lib_at}
    for f in files:
        if f.lower().endswith('.epub'):
            for x in epub_meta(os.path.join(a.source, f))['authors']: known.add(norm(x))

    items = []
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        m = epub_meta(os.path.join(a.source, f)) if ext == '.epub' else {'title': '', 'authors': [], 'series': '', 'index': ''}
        ft, fa = from_filename(f, known)
        m['authors'] = [x for x in m['authors'] if norm(x) not in JUNK_AUTHORS]
        if junk_title(m['title']):
            m['title'] = ''
        raw = clean_title(m['title']) or ft
        title = mechanical(raw)
        authors = m['authors'] or ([fa] if fa else [])
        src = 'file metadata' if m['title'] and m['authors'] else ('mixed' if m['title'] or m['authors'] else 'file name')
        items.append(dict(file=f, ext=ext, raw=m['title'], title=title, authors=authors,
                          series=m['series'], index=m['index'], source=src))
        for x in authors: known.add(norm(x))

    # group by title + first author; a file with no author (e.g. a bare PDF) joins
    # a same-title group only when exactly one authored work has that title
    groups = defaultdict(list)
    orphans = []
    for it in items:
        if it['authors']:
            groups[(norm(it['title']), norm(it['authors'][0]))].append(it)
        else:
            orphans.append(it)
    for it in orphans:
        hits = [k for k in groups if k[0] == norm(it['title'])]
        groups[hits[0] if len(hits) == 1 else (norm(it['title']), '')].append(it)

    approved = set()
    if a.approve:
        approved = {l.strip() for l in open(a.approve, encoding='utf-8') if l.strip()}
    rows, plan = [], []
    for key, its in sorted(groups.items()):
        best = max(its, key=lambda i: (i['ext'] == '.epub', len(i['authors']), bool(i['series'])))
        authors = best['authors'] or next((i['authors'] for i in its if i['authors']), [])
        title, series, index = best['title'], best['series'], best['index']
        name = folder_name(authors, title, series, index)
        dup = any((norm(x), norm(title)) in lib_at for x in authors)
        title_hit = lib_t.get(norm(title), [])
        if not authors:
            verdict = 'FIX AUTHOR FIRST - not staged'
        elif any(re.search(r'\[|\brated\b', x, re.I) for x in authors) or (norm(title) in known and norm(title) not in {norm(x) for x in authors}):
            verdict = 'FIX METADATA - author and title look swapped; not staged'
        elif dup:
            verdict = 'ALREADY IN LIBRARY - not staged'
        elif title_hit:
            verdict = 'CHECK - title exists in library under another author; not staged'
        else:
            verdict = 'stage'
        if verdict.startswith('CHECK') and name in approved:
            verdict = 'stage'
        flags = []
        if TAGALONG.search(title): flags.append('title tag-along?')
        if any(i['source'] != 'file metadata' for i in its): flags.append('read from file name - check author/title')
        if not series and re.search(r'\b(part|book|vol(ume)?\.?) \d+\b', title, re.I): flags.append('series missing?')
        for i in its:
            cleaned = 'title cleaned' if i['ext'] == '.epub' and i['raw'] and mechanical(clean_title(i['raw'])) != clean_title(i['raw']) else ''
            rows.append([i['file'], name or '', verdict, ', '.join(authors), title, series, index,
                         i['source'], cleaned, '; '.join(flags), '; '.join(title_hit)])
        if name and verdict == 'stage':
            plan.append((name, title, its))

    seen = Counter(n for n, _, _ in plan)
    for r in rows:
        if r[1] and seen.get(r[1], 0) > 1:
            r[2] = 'CONFLICT - two works resolve to one folder name; not staged'
    plan = [p_ for p_ in plan if seen[p_[0]] == 1]

    with open(a.report, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['file', 'folder', 'verdict', 'authors', 'title', 'series', 'index',
                    'read_from', 'cleaned', 'flag', 'library_title_match'])
        w.writerows(rows)

    print(f'{"APPLY" if a.apply else "DRY RUN"}: {len(files)} files -> {len(plan)} folders to stage ({len(skipped)} skipped: already staged per ledger)')
    for v, c in Counter(r[2] for r in rows).most_common(): print(f'  {c:5d} files  {v}')
    print(f'  {sum(1 for r in rows if r[8]):5d} titles cleaned (emoji/symbols, trailing ? or _)')
    print(f'  {sum(1 for r in rows if r[9]):5d} files flagged for a look (see "flag" column)')

    if a.apply:
        os.makedirs(a.staging, exist_ok=True)
        for name, title, its in plan:
            d = os.path.join(a.staging, name)
            if os.path.exists(d): sys.exit(f'Refusing: {d} already exists in staging.')
        for name, title, its in plan:
            d = os.path.join(a.staging, name)
            os.makedirs(d)
            for i in its:
                dst = os.path.join(d, i['file'])
                shutil.copy2(os.path.join(a.source, i['file']), dst)
                if i['ext'] == '.epub' and i['raw'] and clean_title(i['raw']) != title:
                    set_epub_title(dst, title)
        if a.ledger:
            with open(a.ledger, 'a', encoding='utf-8') as fh:
                for name, title, its in plan:
                    for i in its: fh.write(i['file'] + '\n')
        print(f'Copied into {a.staging}. Sources untouched.')
    print(f'Report: {a.report}')


if __name__ == '__main__':
    main()
