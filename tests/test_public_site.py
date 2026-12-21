"""Current-first public landing, preserved historical archive and exact review data."""
from html.parser import HTMLParser
from pathlib import Path
import hashlib
import json
import re
import unittest
import copy
import tempfile
import struct
from gallery.human_review_gate import GATES, SCHEMA, RECEIPT_SCHEMA, evaluate, verify_review

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PROFILES = ('pavilion-day','pavilion-night','pavilion-plan','pavilion-tall','bearing-assembled','bearing-exploded')
IDS = ('female75','female25','male25','male75')

class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__();self.tags=[];self.attrs=[];self.text=[]
    def handle_starttag(self, tag, attrs):
        self.tags.append(tag);self.attrs.append((tag,dict(attrs)))
    def handle_data(self,data):self.text.append(data)

def parse(path):
    p=SiteParser();p.feed(path.read_text(encoding='utf-8'));return p
def links(p):return {a['href'] for tag,a in p.attrs if tag=='a' and 'href' in a}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class PublicSiteTests(unittest.TestCase):
    def setUp(self):
        self.home=parse(SITE/'index.html');self.archive=parse(SITE/'archive.html')
    def test_static_showcase_only(self):
        names={p.name for p in SITE.iterdir()}
        self.assertTrue({'anatomy','construction','index.html','motion','review','archive.html'}<=names)
        self.assertTrue(names <= {'anatomy','construction','gallery','index.html','inspect','morph','motion','human','ux-capabilities.json','guide.html','viewer-panel-controls.js','viewer-panel-controls.css','review','archive.html','reconstruction-review','workspace.css'})
        self.assertFalse((SITE/'index.html').is_symlink())
        self.assertIn('Review the newest human models',self.home.text)
        self.assertIn('QA-gated human review',' '.join(self.home.text))
        self.assertIn('No model has yet passed all required fidelity gates.',' '.join(self.home.text))
        self.assertNotIn('Renderer qualification gallery',' '.join(self.home.text))
        self.assertNotIn('Current research review — human models R260',' '.join(self.home.text))
        self.assertTrue({'review/','archive.html','motion/','morph/','anatomy/','construction/','review/quality.json'}<=links(self.home))
        self.assertFalse(any(x.startswith('review/?model=') for x in links(self.home)))
    def test_exact_reconstruction_review(self):
        root=SITE/'reconstruction-review'
        self.assertEqual({p.name for p in root.iterdir()},{'index.html','evidence.json','images'})
        for p in root.iterdir():self.assertFalse(p.is_symlink())
        p=parse(root/'index.html');self.assertEqual(p.tags.count('h1'),1);self.assertEqual(p.tags.count('main'),1)
        self.assertFalse(set(p.tags)&{'script','iframe','object','embed','form','link','video','audio'})
        self.assertIn('Research diagnostics', ' '.join(p.text))
        self.assertIn('not accepted models', ' '.join(p.text))
        m=json.loads((root/'evidence.json').read_text())
        self.assertEqual(m['schema'],'oneirifact.reconstruction-review/v1')
        expected={'mammoth.png','triceratops.png','walking-male.png','walking-female.png','repeat.png','alternating.png','taper.png','bend.png','ray-mammoth.png'}
        self.assertEqual({g['id'] for g in m['groups']},{15704131185,15703393272,15700314287,15699783917,15704092640})
        entries=[i for g in m['groups'] for i in g['items']]
        self.assertEqual(len(entries),9);self.assertEqual({i['file'] for i in entries},expected)
        self.assertEqual({q.name for q in (root/'images').iterdir()},expected)
        for i in entries:
            q=root/'images'/i['file'];self.assertTrue(q.is_file() and not q.is_symlink())
            b=q.read_bytes();self.assertEqual(len(b),i['bytes']);self.assertEqual(hashlib.sha256(b).hexdigest(),i['sha256'])
            self.assertEqual(b[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(b[12:16],b'IHDR')
            self.assertEqual(struct.unpack_from('>II',b,16),(i['width'],i['height']))
        self.assertEqual({a['src'] for tag,a in p.attrs if tag=='img'},{'images/'+n for n in expected})
        for tag,a in p.attrs:
            self.assertFalse(any(k.startswith('on') for k in a))
            if 'src' in a:
                self.assertEqual(tag,'img');self.assertTrue(a.get('alt'));self.assertIn(a['src'],{'images/'+n for n in expected})
            if 'href' in a:
                self.assertEqual(tag,'a');h=a['href']
                # Contract amendment (owner-authorized 2026-12-21, oneirifact-private#27):
                # the shared Workspace nav added '../morph/', '../anatomy/',
                # '../construction/' and '../guide.html' to this page's hrefs, and
                # the shared skip link's target is '#main' (replacing '#group-0'). The
                # allowlist is extended by exactly those five targets; every
                # other assertion in this test stays at full strength.
                self.assertTrue(h in {'../','../review/','../motion/','../morph/','../anatomy/','../construction/','../guide.html','evidence.json','#main'} or h.startswith('#group-') or h in {'images/'+n for n in expected} or h.startswith('https://github.com/SemperSupra/oneirifact/') or h.startswith('https://3d.si.edu/object/3d/'))
        self.assertFalse(any(x.startswith('review/?model=') for x in links(p)))
    def test_historical_archive_is_text_only(self):
        self.assertIn('Historical archive', self.archive.text)
        self.assertFalse(set(self.archive.tags) & {'img', 'video', 'model-viewer'})
        self.assertEqual(links(self.archive), {
            './', 'review/', 'motion/', 'morph/', 'anatomy/', 'construction/', 'guide.html', '#main',
            'https://github.com/SemperSupra/oneirifact/tree/fe3342dc148fc536c61cecca94a9feca1c86bc25/gallery',
        })
    def test_semantic_document(self):
        for p in (self.home,self.archive,parse(SITE/'review/index.html'),parse(SITE/'review/diagnostics.html')):
            self.assertEqual(p.tags.count('h1'),1);self.assertEqual(p.tags.count('main'),1)
            self.assertIn(('html',{'lang':'en'}),p.attrs)
            ids={a['id'] for _,a in p.attrs if 'id' in a}
            for _,attrs in p.attrs:
                if 'aria-labelledby' in attrs:self.assertIn(attrs['aria-labelledby'],ids)
    def test_gallery_generated_files(self):
        if not (SITE/'gallery').exists():self.skipTest('Build pinned gallery for actual assets')
        expected={f'{p}{ext}' for p in PROFILES for ext in ('.png','.blend','.glb','.json')}|{'pavilion.py','specs.json','export_gallery.py','bearing.py'}
        self.assertEqual({p.name for p in (SITE/'gallery').iterdir()},expected)
        for p in (SITE/'gallery').iterdir():self.assertTrue(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
    def test_no_active_external_content(self):
        for p in (self.home,self.archive):
            self.assertFalse(set(p.tags)&{'script','iframe','object','embed','form','link'})
            for tag,a in p.attrs:
                self.assertFalse(any(k.startswith('on') for k in a))
                if 'src' in a:
                    self.assertEqual(tag,'img');self.assertIn(a['src'],{f'gallery/{n}.png' for n in PROFILES});self.assertTrue(a.get('alt'))
                if 'href' in a:
                    self.assertEqual(tag,'a');h=a['href']
                    if h.startswith('https:'):self.assertTrue(h.startswith('https://github.com/SemperSupra/oneirifact'))
                    else:self.assertFalse(h.startswith(('/',':')) or 'javascript:' in h or '..' in h.split('/'))
        self.assertFalse(any(x.startswith(('gallery/','inspect/')) for x in links(self.home)))
        p=parse(SITE/'review/diagnostics.html')
        self.assertFalse(set(p.tags)&{'iframe','object','embed','form'})
        for tag,a in p.attrs:
            self.assertFalse(any(k.startswith('on') for k in a))
            if tag=='script':self.assertEqual(a,{'type':'module','src':'review.js'})
            if tag=='link':self.assertIn(a,({'rel':'stylesheet','href':'review.css'},{'rel':'stylesheet','href':'../workspace.css'}))
    def test_current_catalog(self):
        c=json.loads((SITE/'review/catalog.json').read_text())
        self.assertEqual(c['schema'],'oneirifact.current-human-review/v1')
        self.assertEqual(c['status'],'EXPERIMENTAL_NOT_PRODUCT_ACCEPTED')
        self.assertEqual(c['default'],'female75')
        self.assertEqual(tuple(e['id'] for e in c['entries']),IDS)
        self.assertEqual(c['comparison']['candidate_inside'],0)
        self.assertEqual(c['comparison']['observations_per_model'],102144)
        for e in c['entries']:
            self.assertRegex(e['sha256'],r'^[a-f0-9]{64}$')
            self.assertIn(e['default_clip'],e['clips']);self.assertTrue(0<e['bytes']<32*1024**2)
        data=SITE/'review/data'
        if not data.exists():self.skipTest('Build exact review data to qualify delivered assets')
        receipt=json.loads((data/'build-receipt.json').read_text())
        self.assertEqual(receipt['status'],'EXACT_MODELS_REPRODUCED_RESEARCH_ONLY')
        self.assertEqual(receipt['catalog_sha256'],sha(SITE/'review/catalog.json'))
        self.assertEqual(tuple(r['id'] for r in receipt['models']),IDS)
        self.assertEqual({p.name for p in data.iterdir()},{i+ext for i in IDS for ext in ('.png','.glb')}|{'r294-containment.png','build-receipt.json'})
        for e,r in zip(c['entries'],receipt['models']):
            model=data/(e['id']+'.glb');image=data/(e['id']+'.png')
            self.assertEqual(model.stat().st_size,e['bytes']);self.assertEqual(sha(model),e['sha256']);self.assertEqual(r['glb_sha256'],e['sha256'])
            self.assertEqual(sha(image),r['preview_sha256']);self.assertGreater(r['exterior_triangles'],10000)
        self.assertEqual(sha(data/'r294-containment.png'),receipt['comparison']['sha256'])
        self.assertEqual(receipt['comparison']['candidate_inside'],0)
        self.assertEqual(receipt['comparison']['candidate_unknown'],0)

    def test_current_review_admission(self):
        manifest=json.loads((SITE/'review/quality.json').read_text())
        self.assertEqual(verify_review(SITE),{})
        self.assertEqual(len(manifest['candidates']),4)
        self.assertTrue(all(any(v['status']!='PASS' for v in c['gates'].values()) for c in manifest['candidates']))
        broken=copy.deepcopy(manifest)
        broken['required_gates'].remove('internal_anatomy')
        with self.assertRaises(ValueError):evaluate(SITE/'review',broken)
        broken=copy.deepcopy(manifest)
        broken['candidates'][0]['gates']['internal_anatomy']['status']='UNKNOWN'
        with self.assertRaises(ValueError):evaluate(SITE/'review',broken)
        broken=copy.deepcopy(manifest)
        broken['candidates'].append(copy.deepcopy(broken['candidates'][0]))
        with self.assertRaises(ValueError):evaluate(SITE/'review',broken)
        broken=copy.deepcopy(manifest)
        for g in broken['candidates'][0]['gates'].values():g['status']='PASS'
        with self.assertRaises(ValueError):evaluate(SITE/'review',broken)
    def test_admission_positive_and_negative_controls(self):
        # Synthetic transport/control only. Not a real human or scientific PASS.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'qualified').mkdir()
            (root/'qualification-evidence'/'fixture').mkdir(parents=True)
            doc=json.dumps({'asset':{'version':'2.0'},'nodes':[{}],'meshes':[{}],'skins':[{}],'animations':[{}],'scenes':[{}],'buffers':[{'byteLength':4}]}).encode()
            doc+=b' '*((-len(doc))%4)
            blob=struct.pack('<4sII',b'glTF',2,12+8+len(doc)+8+4)+struct.pack('<I4s',len(doc),b'JSON')+doc+struct.pack('<I4s',4,b'BIN\x00')+b'\x00'*4
            model=root/'qualified/fixture.glb';model.write_bytes(blob)
            digest=sha(model);source='a'*40
            c={'id':'fixture','title':'Fixture only','revision':'R0','source_commit':source,'artifact_sha256':digest,'bytes':len(blob),'asset':'qualified/fixture.glb','gates':{}}
            m={'schema':SCHEMA,'revision':'R0','observed_public_source':source,'required_gates':list(GATES),'candidates':[c]}
            for key in GATES:
                rel='qualification-evidence/fixture/'+key+'.json'
                p=root/rel;p.write_text(json.dumps({'schema':RECEIPT_SCHEMA,'gate':key,'verdict':'PASS','candidate_id':'fixture','artifact_sha256':digest,'source_commit':source,'critic':'independent-test-oracle','producer':'synthetic-control','criteria_revision':'control-v1','execution_receipt':'test-only'}))
                c['gates'][key]={'status':'PASS','reason':'synthetic control','receipt':rel,'receipt_sha256':sha(p)}
            self.assertEqual(evaluate(root,m),{'fixture':'qualified/fixture.glb'})
            c['gates']['motion_reference']['status']='HOLD';self.assertEqual(evaluate(root,m),{})
            c['gates']['motion_reference']['status']='PASS'
            p=root/c['gates']['internal_anatomy']['receipt'];r=json.loads(p.read_text());r['source_commit']='b'*40;p.write_text(json.dumps(r))
            c['gates']['internal_anatomy']['receipt_sha256']=sha(p)
            with self.assertRaises(ValueError):evaluate(root,m)
            r['source_commit']=source;p.write_text(json.dumps(r));c['gates']['internal_anatomy']['receipt_sha256']=sha(p)
            model.write_bytes(blob[:-1]+b'X')
            with self.assertRaises(ValueError):evaluate(root,m)

class WorkspaceChromeTests(unittest.TestCase):
    """UI/UX scrub invariants (oneirifact-private#27): shared workspace nav with
    aria-current, a skip link and one focus/reduced-motion guard per surface."""
    # rel path -> (link prefix, href of the current section inside the shared nav)
    NAV_PAGES = {
        'index.html': ('', './'), 'guide.html': ('', 'guide.html'),
        'archive.html': ('', None), 'anatomy/coverage.html': ('../', '../anatomy/'),
        'construction/index.html': ('../', '../construction/'),
        'motion/help.html': ('../', '../motion/'),
        'motion/contact-stress.html': ('../', '../motion/'),
        'review/index.html': ('../', '../review/'),
        'review/diagnostics.html': ('../', '../review/'),
        'review/human-status.html': ('../', '../review/'),
        'review/volumetric.html': ('../', '../review/'),
        'review/craniofacial.html': ('../', '../review/'),
    }
    # Human-demo surfaces carry the tested human.js shared header nav instead of
    # the static bar (a second static nav broke their browser qualification).
    HUMAN_PAGES = ('anatomy/index.html', 'motion/index.html')
    def test_shared_nav_on_workspace_surfaces(self):
        for rel, (prefix, current) in self.NAV_PAGES.items():
            with self.subTest(page=rel):
                raw = (SITE / rel).read_text(encoding='utf-8')
                p = parse(SITE / rel)
                navs = [a for tag, a in p.attrs if tag == 'nav' and a.get('aria-label') == 'Workspace']
                self.assertEqual(len(navs), 1, 'exactly one shared Workspace nav')
                block = re.search(r'<nav class="workspace-nav"[^>]*>(.*?)</nav>', raw, re.S)
                self.assertIsNotNone(block)
                hrefs = re.findall(r'href="([^"]+)"', block.group(1))
                home = '../' if prefix else './'
                self.assertEqual(hrefs, [home] + [prefix + h for h in
                    ('review/', 'motion/', 'morph/', 'anatomy/', 'construction/', 'guide.html')])
                currents = re.findall(r'href="([^"]+)" aria-current="page"', block.group(1))
                self.assertEqual(currents, [current] if current else [])
                skips = [a for tag, a in p.attrs if tag == 'a'
                         and 'skip' in a.get('class', '') and a.get('href', '').startswith('#')]
                self.assertTrue(skips, 'skip link present')
                self.assertLess(raw.index('skip'), raw.index('workspace-nav'),
                                'skip link must be the first focusable element')
                linked = any(tag == 'link' and a.get('href', '').endswith('workspace.css')
                             for tag, a in p.attrs)
                self.assertTrue(linked or (':focus-visible' in raw and 'prefers-reduced-motion' in raw),
                                'focus + reduced-motion guards linked or inlined')
    def test_human_demo_surfaces_keep_their_shared_header(self):
        for rel in self.HUMAN_PAGES:
            with self.subTest(page=rel):
                raw = (SITE / rel).read_text(encoding='utf-8')
                self.assertIn('id="human-header"', raw)
                self.assertIn('workspace.css', raw)
                self.assertIn('skip', raw)
    def test_inlined_copies_match_shared_stylesheet(self):
        css = (SITE / 'workspace.css').read_text(encoding='utf-8')
        for rel in ('index.html', 'archive.html', 'reconstruction-review/index.html'):
            self.assertIn(css, (SITE / rel).read_text(encoding='utf-8'),
                          f'{rel} must inline workspace.css verbatim (no external resources allowed)')
    def test_reconstruction_review_skip_and_motion_guard(self):
        raw = (SITE / 'reconstruction-review/index.html').read_text(encoding='utf-8')
        self.assertIn('class="skip-link"', raw)
        self.assertIn('prefers-reduced-motion', raw)
    def test_reconstruction_review_shared_nav(self):
        # The shared Workspace nav reached this surface last: its pinned evidence
        # contract forbids <link> and new hrefs, so the chrome is inlined and the
        # href allowlist in test_exact_reconstruction_review was amended in the
        # same change (owner-authorized 2026-12-21, oneirifact-private#27).
        rel = 'reconstruction-review/index.html'
        raw = (SITE / rel).read_text(encoding='utf-8')
        p = parse(SITE / rel)
        navs = [a for tag, a in p.attrs if tag == 'nav' and a.get('aria-label') == 'Workspace']
        self.assertEqual(len(navs), 1, 'exactly one shared Workspace nav')
        block = re.search(r'<nav class="workspace-nav"[^>]*>(.*?)</nav>', raw, re.S)
        self.assertIsNotNone(block)
        hrefs = re.findall(r'href="([^"]+)"', block.group(1))
        self.assertEqual(hrefs, ['../'] + ['../' + h for h in
            ('review/', 'motion/', 'morph/', 'anatomy/', 'construction/', 'guide.html')])
        currents = re.findall(r'href="([^"]+)" aria-current="page"', block.group(1))
        self.assertEqual(currents, ['../review/'])
        self.assertLess(raw.index('skip'), raw.index('workspace-nav'),
                        'skip link must be the first focusable element')
        self.assertNotIn('Project navigation', raw,
                         'the page-local nav is replaced by the shared nav')
    # F8 (oneirifact-private#27): every surface carries at least one data-* hook.
    # The functional panel/help hooks stay on the workbench surfaces; the static
    # surfaces carry the shared identity hook data-surface on <body>.
    DATA_SURFACES = {
        'index.html': 'home', 'guide.html': 'guide', 'archive.html': 'archive',
        'anatomy/coverage.html': 'anatomy/coverage',
        'motion/contact-stress.html': 'motion/contact-stress',
        'motion/help.html': 'motion/help',
        'review/diagnostics.html': 'review/diagnostics',
        'review/craniofacial.html': 'review/craniofacial',
        'reconstruction-review/index.html': 'reconstruction-review',
    }
    def test_every_surface_carries_data_hooks(self):
        for rel, surface in self.DATA_SURFACES.items():
            with self.subTest(page=rel):
                p = parse(SITE / rel)
                bodies = [a for tag, a in p.attrs if tag == 'body']
                self.assertEqual(len(bodies), 1)
                self.assertEqual(bodies[0].get('data-surface'), surface)
        landing = (ROOT / 'site-public' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<body data-surface="landing">', landing)
        # The sweep covers the source surfaces. The gallery/, inspect/ and morph/
        # trees are generated into site/ at build time by their own generators
        # (code viewers, the Body Shape studio) and are not source surfaces, so
        # they are out of scope for this convention.
        generated = {'gallery', 'inspect', 'morph'}
        for path in sorted(SITE.rglob('*.html')):
            rel = path.relative_to(SITE)
            if rel.parts[0] in generated:
                continue
            with self.subTest(page=str(rel)):
                self.assertIn('data-', path.read_text(encoding='utf-8'),
                              'every workspace surface carries at least one data-* hook')
    def test_shared_stylesheet_carries_the_guards(self):
        css = (SITE / 'workspace.css').read_text(encoding='utf-8')
        for needle in ('.skip-link', '.workspace-nav', ':focus-visible', 'prefers-reduced-motion'):
            self.assertIn(needle, css)
    def test_landing_landmarks_and_focus(self):
        raw = (ROOT / 'site-public' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<header>', raw)
        self.assertIn('a:focus-visible', raw)
        self.assertLess(raw.index('</main>'), raw.index('<footer>'),
                        'landing footer must not be nested in <main>')

if __name__=='__main__':unittest.main()
