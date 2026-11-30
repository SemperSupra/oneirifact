"""CC BY 4.0 actual shoulder kinematic source acquisition; bounded inventory only.
No subject-level rows, scans or names in output; no clinical cohort calibration.
"""
import argparse,hashlib,json,pathlib,subprocess,zipfile,collections,io,csv
p=argparse.ArgumentParser();p.add_argument("work",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);p.add_argument("head");a=p.parse_args()
a.work.mkdir(parents=True,exist_ok=True);a.out.mkdir(parents=True,exist_ok=False)
url="https://zenodo.org/records/14889478/files/database_1.1.zip?download=1";f=a.work/"shoulder.zip"
subprocess.run(["curl","--fail","--silent","--show-error","--location","--retry","2","--proto","=https","--proto-redir","=https","--tlsv1.2","--connect-timeout","15","--max-time","240","--max-filesize","260000000","-o",str(f),url],check=True)
def digest(kind):
    h=hashlib.new(kind)
    with f.open("rb") as s:
        for chunk in iter(lambda:s.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
assert digest("md5")=="d00c80c5c1f95dc63c5ef769d2c1e7e9"
ext=collections.Counter();bytes_ext=collections.Counter();headers=collections.Counter()
with zipfile.ZipFile(f) as z:
    info=z.infolist();assert len(info)<100000 and sum(i.file_size for i in info)<3_000_000_000
    for i in info:
        q=pathlib.PurePosixPath(i.filename);assert not q.is_absolute() and ".." not in q.parts and "\\" not in i.filename
        if i.is_dir():continue
        suffix=q.suffix.lower() or "(none)";ext[suffix]+=1;bytes_ext[suffix]+=i.file_size
        # Aggregate file schemas only; never output any per-subject filename or measurements.
        if suffix in (".csv",".tsv") and i.file_size<2_000_000:
            with z.open(i) as s:line=s.readline(4096).decode("utf-8-sig",errors="replace").strip()
            fields=next(csv.reader([line],delimiter="\t" if suffix==".tsv" else ","))
            allowed=tuple(x.strip() for x in fields if x.strip().replace("_","").replace(" ","").isalnum() and len(x.strip())<80)
            if allowed and len(allowed)==len(fields):headers[len(fields)]+=1
    assert z.testzip() is None
report={"schema":"oneirifact.r304.shoulder-reference-intake/v1","source_commit":a.head,"source_url":url,"doi":"10.5281/zenodo.14889478","credit":"Heath B. Henninger; Christopher W. Kolz; Hema J. Sulkar; Klevis Aliaj, University of Utah, shoulder kinematics v1.1","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/","source_bytes":f.stat().st_size,"source_md5":digest("md5"),"source_sha256":digest("sha256"),"archive_crc":"PASS","file_counts_by_extension":dict(ext),"unpacked_bytes_by_extension":dict(bytes_ext),"delimited_table_column_count_histogram":dict(headers),"calibration":"HELD_SCHEMA_AND_HEALTHY_COHORT_REVIEW_REQUIRED","limits":["Only source acquisition, exact publisher MD5, safe archive inventory and aggregate file schema counts. No individual files retained in evidence or republished.","Measured shoulder kinematic data are not yet mapped to Oneirifact coordinate frames; do not infer physiological limits or pool pathology and healthy control observations."]}
(a.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n");print(json.dumps(report,sort_keys=True))
