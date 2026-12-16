"""Apply the source-owned human-demo shell after exact asset restoration.

The restored release remains byte-identical except for its delivered HTML.
That HTML selects the source-owned controller; the original app and evaluator
are retained intact. The receipt distinguishes input and output HTML and records
the source-owned life-stage and clothing extensions separately.
"""
import argparse
import hashlib
import json
from pathlib import Path

HOOK = '<link rel="stylesheet" href="../human/appearance.css"><script src="../human/appearance.js"></script><link rel="stylesheet" href="../human/human.css"><script defer src="../human/human.js"></script><script type="module" src="../human/morph-motion.js"></script>'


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
    # Keep restored app.mjs immutable. Only the delivered entry point changes.
    # Minimal shell fixtures have no app; real restored pages have exactly one.
    old_app = '<script type="module" src="app.mjs"></script>'
    new_app = '<script type="module" src="../human/body-shape-studio.js"></script>'
    if text.count(old_app) > 1:
        raise ValueError('unexpected duplicate restored morphology app')
    result = result.replace(old_app, new_app)
    # The pinned model-viewer module initializes its embedded Meshopt WASM
    # decoder. Permit that compiler without enabling JavaScript string eval.
    result = result.replace("script-src 'self';", "script-src 'self' 'wasm-unsafe-eval';")
    result = result.replace('<title>Oneirifact — Shared adult design</title>', '<title>Body Shape Studio · Oneirifact</title>')
    result = result.replace('<h1>Shared adult morphology</h1>', '<h1>Body Shape Studio</h1>')
    result = result.replace('Exterior design experiment. The anatomical reference choice is explicit metadata, not generated internal anatomy. Adult-only shape controls are not clinical measurements.',
                            'Design body proportions across the available life stages, inspect the body with clothing shown or hidden, then use the same design in Motion. Choose the anatomical configuration independently of gender and appearance. Shape controls are design parameters, not clinical measurements.')
    result = result.replace('alt="Neutral adult design model"', 'alt="Human exterior design model with optional clothing"')
    page.write_text(result, encoding='utf-8')
    receipt = {
        'schema': 'oneirifact.human-shell-overlay/v1',
        'input_html_sha256': hashlib.sha256(raw).hexdigest(),
        'output_html_sha256': hashlib.sha256(page.read_bytes()).hexdigest(),
        'changes': ['shared navigation', 'shared theme and control styling', 'page title and connected-design description', 'source-owned Body Shape Studio controller', 'separate toggleable clothing layer', 'source life-stage design extension with independent age annotations', 'validated design transfer to Motion Studio', 'WebAssembly-specific CSP allowance for pinned viewer'],
        'unchanged': ['restored geometry and basis files', 'original app.mjs and core.mjs files', 'original rig', 'legacy v1 saved design semantics', 'source licenses'],
        'controller': '../human/body-shape-studio.js' if old_app in text else None
    }
    (dest / 'human-shell-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    print(json.dumps(apply_morph_shell(parser.parse_args().destination), sort_keys=True))
