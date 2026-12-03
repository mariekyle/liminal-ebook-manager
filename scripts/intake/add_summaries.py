#!/usr/bin/env python3
"""add_summaries.py - fill an empty description in staged EPUBs from the fic's own first pages.

Usage: add_summaries.py STAGING [--apply]
Default is a dry run. Only EPUBs whose dc:description is missing or empty are
touched. The summary is read from the AO3 preface ("Summary" + blockquote), a "Summary" heading or a
FanFicFare title page ("Summary:"). Nothing is fetched from the internet.
"""
import html, os, re, sys, zipfile

AO3 = re.compile(r'Summary\s*</(?:p|h\d|dt)>\s*(?:<dd[^>]*>\s*)?<blockquote[^>]*>(.*?)</blockquote>', re.S | re.I)
HEAD = re.compile(r'<h\d[^>]*>\s*Summary\s*</h\d>(.*?)(?=<h\d|</body|</div)', re.S | re.I)
FFF = re.compile(r'<b>\s*Summary:?\s*</b>:?\s*(.*?)(?:<br\s*/?>\s*<b>|</div>|</p>\s*<p>\s*<b>)', re.S | re.I)


def text(fragment):
    paras = re.split(r'</p>|<br\s*/?>', fragment)
    out = [re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', p))).strip() for p in paras]
    return [p for p in out if p]


def find(z):
    opf = next((n for n in z.namelist() if n.lower().endswith('.opf')), None)
    if not opf:
        return None, None, None
    s = z.read(opf).decode('utf-8', 'replace')
    m = re.search(r'<dc:description[^>]*>(.*?)</dc:description>', s, re.S)
    if m and re.sub(r'<[^>]+>|&lt;[^&]*&gt;|\s', '', m.group(1)):
        return opf, s, None                      # already has one
    pages = [n for n in z.namelist() if n.lower().endswith(('.xhtml', '.html', '.htm'))]
    pages.sort(key=lambda n: (not re.search(r'preface|title|info|intro|split_000|0000', n, re.I), n))
    for n in pages[:6]:
        b = z.read(n).decode('utf-8', 'replace')
        m = AO3.search(b) or HEAD.search(b) or FFF.search(b)
        if m:
            p = text(m.group(1))
            if p and sum(len(x) for x in p) >= 15:
                return opf, s, p
    return opf, s, []


def apply(path, opf, s, paras):
    desc = html.escape(''.join('<p>%s</p>' % html.escape(p, quote=False) for p in paras), quote=False)
    tag = '<dc:description>%s</dc:description>' % desc
    if re.search(r'<dc:description[^>]*>.*?</dc:description>|<dc:description[^>]*/>', s, re.S):
        s = re.sub(r'<dc:description[^>]*>.*?</dc:description>|<dc:description[^>]*/>', lambda m: tag, s, count=1, flags=re.S)
    else:
        s = s.replace('</metadata>', tag + '</metadata>', 1)
    tmp = path + '.tmp'
    zin = zipfile.ZipFile(path); zout = zipfile.ZipFile(tmp, 'w'); names = zin.namelist()
    for n in (['mimetype'] if 'mimetype' in names else []) + [x for x in names if x != 'mimetype']:
        b = s.encode('utf-8') if n == opf else zin.read(n)
        if n == 'mimetype':
            zout.writestr(zipfile.ZipInfo('mimetype'), b, compress_type=zipfile.ZIP_STORED)
        else:
            zout.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    zin.close(); zout.close()
    assert zipfile.ZipFile(tmp).testzip() is None
    os.replace(tmp, path)


def main():
    staging = sys.argv[1]; do = '--apply' in sys.argv
    if not os.path.basename(os.path.normpath(staging)).startswith('____Intake'):
        sys.exit('Refusing: only runs on the ____Intake staging folder.')
    had = added = none = 0
    for folder in sorted(os.listdir(staging), key=str.lower):
        d = os.path.join(staging, folder)
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if not f.lower().endswith('.epub'):
                continue
            p = os.path.join(d, f)
            opf, s, paras = find(zipfile.ZipFile(p))
            if paras is None:
                had += 1
            elif not paras:
                none += 1; print('NO SUMMARY FOUND  ', folder)
            else:
                added += 1; print(('ADDED  ' if do else 'would add  ') + folder + '  | ' + paras[0][:70])
                if do:
                    apply(p, opf, s, paras)
    print(f'{"APPLIED" if do else "DRY RUN"}: {added} summaries added, {had} already had one, {none} none found in the file')


if __name__ == '__main__':
    main()
