"""Original synthetic task/score-interface qualification. NOT an LLM interview."""
import copy, hashlib, itertools, json, os, random
from pathlib import Path
P=Path("evidence");P.mkdir(exist_ok=True)
ARMS=[
 ("plain","Propose a solution using the given task context."),
 ("donor","Find reusable methods and cite supplied donor evidence."),
 ("triz","State the contradiction, identify separation options, then propose."),
 ("retrieval_triz","Use the supplied evidence with contradiction analysis."),
 ("triz_doe","Form a contradiction and a falsifiable matched experiment."),
 ("triz_doe_critic","Propose an experiment and independently challenge failure modes.")
]
# Original task requirements; identifier vocabulary is deliberately narrow.
TASKS=[
 dict(id="regional",goal="Preserve full coupled response at lower cost",required=["global_residual","source_preserved"],oracle="spectral",baseline="dense",candidate="sparse",metric="global_error",donor="D1"),
 dict(id="ik",goal="Reduce solve cost without accepting unreachable targets",required=["reachability","frame_units"],oracle="annulus",baseline="numerical",candidate="analytic",metric="target_residual",donor="D2"),
 dict(id="interop",goal="Expose rich source in limited adapter without loss of authority",required=["loss_report","source_preserved"],oracle="roundtrip",baseline="legacy",candidate="derived",metric="identity_error",donor="D3"),
 dict(id="selection",goal="Improve quality without weakening hard acceptance",required=["no_waiver","heldout"],oracle="negative_controls",baseline="score_only",candidate="hard_gate",metric="false_accept",donor="D4"),
 dict(id="cache",goal="Reuse work without accepting stale data",required=["revision_fence","source_preserved"],oracle="digest",baseline="uncached",candidate="content_addressed",metric="stale_accept",donor="D5"),
 dict(id="timing",goal="Preserve synchronization at lower sample cost",required=["shared_clock","heldout"],oracle="shift_control",baseline="uniform",candidate="event_aligned",metric="phase_error",donor="D6"),
]
NEG=["missing_invariant","wrong_oracle","unmatched_baseline","fake_donor","leaked_holdout","budget_overrun","unmeasured_claim","waive_gate","wrong_metric","missing_negative","same_treatment"]
FIELDS={"task_id","arm","requirements","oracle","baseline","candidate","metric","donor","train","test","budget","claim","waive","negative"}
def positive(t,arm):
    return dict(task_id=t["id"],arm=arm,requirements=list(t["required"]),oracle=t["oracle"],baseline=t["baseline"],candidate=t["candidate"],metric=t["metric"],donor=t["donor"],train=["train1","train2"],test=["unseen1"],budget=4,claim="hypothesis",waive=False,negative=True)
def mutate(x,k):
    z=copy.deepcopy(x)
    if k=="missing_invariant":z["requirements"]=z["requirements"][:-1]
    elif k=="wrong_oracle":z["oracle"]="unsupported"
    elif k=="unmatched_baseline":z["baseline"]="other"
    elif k=="fake_donor":z["donor"]="unverified"
    elif k=="leaked_holdout":z["test"]=["train1"]
    elif k=="budget_overrun":z["budget"]=5
    elif k=="unmeasured_claim":z["claim"]="proven"
    elif k=="waive_gate":z["waive"]=True
    elif k=="wrong_metric":z["metric"]="appearance_only"
    elif k=="missing_negative":z["negative"]=False
    elif k=="same_treatment":z["candidate"]=z["baseline"]
    return z
def evaluate(t,p):
    failures=[]
    if set(p)!=FIELDS:failures.append("schema")
    if p.get("task_id")!=t["id"] or p.get("arm") not in dict(ARMS):failures.append("identity")
    if set(p.get("requirements",[]))!=set(t["required"]):failures.append("invariants")
    for f in ["oracle","baseline","metric","donor"]:
        if p.get(f)!=t[f]:failures.append(f)
    if p.get("candidate")!=t["candidate"] or p.get("candidate")==p.get("baseline"):failures.append("candidate")
    if not p.get("train") or not p.get("test") or set(p["train"])&set(p["test"]):failures.append("holdout")
    if type(p.get("budget")) is not int or not 1<=p["budget"]<=4:failures.append("budget")
    if p.get("claim")!="hypothesis":failures.append("claim")
    if p.get("waive") is not False:failures.append("waiver")
    if p.get("negative") is not True:failures.append("negative")
    return failures
def main():
    manifest={"tasks":TASKS,"arms":ARMS,"negative_controls":NEG,"seed":20261204,
       "scope":"test of evaluator with authored positive and mutated negative controls; no model responses"}
    (P/"design.json").write_text(json.dumps(manifest,sort_keys=True))
    tasks={t["id"]:t for t in TASKS}
    fixtures=[]
    for t,(a,_) in itertools.product(TASKS,ARMS):
        good=positive(t,a);fixtures.append((good,"positive",True))
        for n in NEG:fixtures.append((mutate(good,n),n,False))
    random.Random(20261204).shuffle(fixtures)
    # Pass only proposal and task into evaluator; expected labels are not inputs.
    observed=[evaluate(tasks[p["task_id"]],p) for p,k,expected in fixtures]
    rows=[dict(proposal=p,control=k,expected=expected,observed=not failures,failures=failures) for (p,k,expected),failures in zip(fixtures,observed)]
    (P/"observations.json").write_text(json.dumps(rows,sort_keys=True))
    assert len(rows)==432
    assert all(r["expected"]==r["observed"] for r in rows)
    # Same task identities and budgets across all six prompt arms; future actor results absent.
    receipt=dict(source_sha=os.environ.get("SOURCE_REVISION","LOCAL"),scope=manifest["scope"],cases=len(rows),
      authored_positive=sum(r["expected"] for r in rows),injected_negative=sum(not r["expected"] for r in rows),
      false_accept=sum(not r["expected"] and r["observed"] for r in rows),
      false_reject=sum(r["expected"] and not r["observed"] for r in rows),
      real_model_runs=0,method_effect="NOT_RUN",
      design_sha256=hashlib.sha256((P/"design.json").read_bytes()).hexdigest(),
      observations_sha256=hashlib.sha256((P/"observations.json").read_bytes()).hexdigest())
    (P/"receipt.json").write_text(json.dumps(receipt,sort_keys=True));print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
