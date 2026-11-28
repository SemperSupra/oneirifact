"""Apply the source-owned human-demo shell after exact asset restoration.

The published morphology input remains hash-checked and unchanged in its release.
Only its delivered HTML is overlaid; geometry, code, saved design semantics and
licenses remain byte-identical. The receipt distinguishes input and output HTML.
"""
import argparse
import hashlib
import json
from pathlib import Path

HOOK = '<link rel="stylesheet" href="../human/human.css"><script defer src="../human/human.js"></script><script type="module" src="../human/morph-motion.js"></script>'


def apply_morph_shell(dest):
    dest = Path(dest)
    page = dest / 'index.html'
    raw = page.read_bytes()
    text = raw.decode('utf-8')
    if 'src="../human/human.js"' in text:
        raise ValueError('human shell is already applied')
    if text.count('</head>') != 1 or '<main>' not in text:
        raise ValueError('unexpected restored morphology HTML')
    result = text.replace('</head>', HOOK + '</head>')
    result = result.replace('<title>Oneirifact — Shared adult design</title>', '<title>Body Shape Studio · Oneirifact</title>')
    result = result.replace('<h1>Shared adult morphology</h1>', '<h1>Body Shape Studio</h1>')
    page.write_text(result, encoding='utf-8')
    receipt = {
        'schema': 'oneirifact.human-shell-overlay/v1',
        'input_html_sha256': hashlib.sha256(raw).hexdigest(),
        'output_html_sha256': hashlib.sha256(page.read_bytes()).hexdigest(),
        'changes': ['shared navigation', 'shared theme and control styling', 'page title', 'validated design transfer to Motion Studio'],
        'unchanged': ['geometry', 'morphology evaluator', 'rig', 'saved design format', 'source licenses']
    }
    (dest / 'human-shell-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    print(json.dumps(apply_morph_shell(parser.parse_args().destination), sort_keys=True))
