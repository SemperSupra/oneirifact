"""Independent generated media and real-browser checks of research gallery only."""
import functools,hashlib,http.server,json,pathlib,shutil,subprocess,sys,tempfile,threading
from html.parser import HTMLParser
from PIL import Image
class Parser(HTMLParser):
    def __init__(self):super().__init__();self.images=[];self.movies=[];self.links=[];self.tags=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);self.tags.append(tag)
        assert not any(k.startswith('on') for k in a)
        if tag=='img':assert a.get('alt');self.images.append(a['src'])
        if tag=='source':self.movies.append(a['src'])
        if tag=='a':self.links.append(a.get('href'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
def main():
    site,out=map(pathlib.Path,sys.argv[1:3]);site=site.resolve();out.mkdir(parents=True,exist_ok=True)
    root=site/'review/craniofacial';receipt=json.loads((root/'receipt.json').read_text())
    assert receipt['scope']=='RESEARCH_DIAGNOSTIC_NOT_QUALIFIED_MODEL'
    products=receipt['render']['products']
    stills=[x for x in products if x['file'].endswith('.png')];movies=[x for x in products if x['file'].endswith('.mp4')]
    assert len(stills)==12 and len(movies)==1
    assert len(receipt['oral']['geometry_parts'])==33 and len(receipt['surfaces'])==2
    assert len(receipt['atlas'])>3
    for p in products:
        f=root/p['file'];assert sha(f)==p['sha256'] and f.stat().st_size==p['bytes']
        assert f.stat().st_size>10000
        if f.suffix=='.png':
            with Image.open(f) as im:
                im.load();assert im.size==(1080,620) and im.mode=='RGB'
                assert len(im.getcolors(100000) or [])>32
    # Ensure rendered motion and poses really differ, not just filenames.
    for a,b in [('jaw-0.png','jaw-20.png'),('male-neutral.png','male-smile.png'),('female-neutral.png','female-surprise.png')]:
        with Image.open(root/a) as x,Image.open(root/b) as y:
            from PIL import ImageChops
            diff=ImageChops.difference(x.crop((40,125,1040,565)),y.crop((40,125,1040,565)))
            assert diff.getbbox() is not None
            assert sum(v!=0 for v in diff.convert('L').getdata())>50
    movie=movies[0];assert movie['frames']==49
    ff=shutil.which('ffmpeg');assert ff
    subprocess.run([ff,'-v','error','-i',str(root/movie['file']),'-f','null','-'],check=True,timeout=45)
    parser=Parser();page=(site/'review/craniofacial.html').read_text();parser.feed(page)
    assert 'not admitted as a qualified human model' in page
    assert set(parser.images)=={'craniofacial/'+x['file'] for x in stills}
    assert parser.movies==['craniofacial/jaw-motion.mp4']
    assert not set(parser.tags)&{'iframe','object','embed','script','form'}
    assert 'review/craniofacial.html' in (site/'index.html').read_text()
    assert 'craniofacial.html' in (site/'review/index.html').read_text()
    quality=json.loads((site/'review/quality.json').read_text())
    assert all(any(v['status']!='PASS' for v in c['gates'].values()) for c in quality['candidates'])
    browser=next((x for n in ('google-chrome','chromium','chromium-browser') if (x:=shutil.which(n))),None);assert browser
    handler=functools.partial(Quiet,directory=str(site))
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),handler) as server,tempfile.TemporaryDirectory() as td:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f'http://127.0.0.1:{server.server_port}/review/craniofacial.html'
        try:
            for width,height,name in [(1440,1000,'desktop'),(390,844,'phone')]:
                args=[browser,'--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run',f'--user-data-dir={td}/{name}',f'--window-size={width},{height}','--virtual-time-budget=2500']
                dom=subprocess.run(args+['--dump-dom',base],capture_output=True,text=True,check=True,timeout=45).stdout
                assert 'Craniofacial mechanics' in dom and 'jaw-motion.mp4' in dom
                subprocess.run(args+[f'--screenshot={out.resolve() / (name+".png")}',base],capture_output=True,check=True,timeout=45)
                with Image.open(out/(name+'.png')) as im:assert im.width>300 and im.height>300
        finally:server.shutdown();t.join(timeout=5)
    result={'status':'PASS_ACTUAL_SOURCE_MEDIA_AND_BROWSER_NAVIGATION','stills':len(stills),'video_frames':49,'video_sha256':movie['sha256'],'browser_screenshots':['desktop.png','phone.png'],'limits':['Browser page navigation, screenshot and media hash/decode check; no realism, anatomy or clinical acceptance.']}
    (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print('CRANIOFACIAL_REVIEW_MEDIA_BROWSER_PASS',json.dumps(result))
if __name__=='__main__':main()
