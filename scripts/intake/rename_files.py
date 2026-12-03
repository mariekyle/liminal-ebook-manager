#!/usr/bin/env python3
"""rename_files.py - name each staged book file "Author - Title.ext" (amends D-036 for new intake).

Usage: rename_files.py STAGING [--apply]
Default is a dry run. The name is the folder name without its [Series NN] part.
Skips a folder holding two files of one format (they would collide).
"""
import os, re, sys
from collections import Counter


def main():
    staging = sys.argv[1]; do = '--apply' in sys.argv
    if not os.path.basename(os.path.normpath(staging)).startswith('____Intake'):
        sys.exit('Refusing: only runs on the ____Intake staging folder.')
    n = same = skip = 0
    for folder in sorted(os.listdir(staging), key=str.lower):
        d = os.path.join(staging, folder)
        if not os.path.isdir(d):
            continue
        files = [f for f in os.listdir(d) if not f.startswith('.')]
        exts = Counter(os.path.splitext(f)[1].lower() for f in files)
        if any(c > 1 for c in exts.values()):
            skip += 1; print('SKIPPED (two files of one format)  ', folder); continue
        base = re.sub(r' - \[[^\]]*\] ', ' - ', folder, count=1)
        for f in files:
            new = base + os.path.splitext(f)[1].lower()
            if new == f:
                same += 1; continue
            n += 1
            if do:
                os.rename(os.path.join(d, f), os.path.join(d, new))
    print(f'{"APPLIED" if do else "DRY RUN"}: {n} files renamed, {same} already named, {skip} folders skipped')


if __name__ == '__main__':
    main()
