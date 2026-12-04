"""Separate independent readback of treatment balance and control witnesses."""
import json,hashlib,collections
from pathlib import Path
p=Path("evidence")
d=json.loads((p/"design.json").read_text());o=json.loads((p/"observations.json").read_text());r=json.loads((p/"receipt.json").read_text())
assert r["real_model_runs"]==0 and r["method_effect"]=="NOT_RUN"
assert len(d["tasks"])==len(d["arms"])==6 and len(d["negative_controls"])==11 and len(o)==432
assert hashlib.sha256((p/"design.json").read_bytes()).hexdigest()==r["design_sha256"]
assert hashlib.sha256((p/"observations.json").read_bytes()).hexdigest()==r["observations_sha256"]
counts=collections.Counter((x["proposal"]["task_id"],x["proposal"]["arm"],x["control"]) for x in o)
assert len(counts)==432 and all(n==1 for n in counts.values())
t={q["id"]:q for q in d["tasks"]}
for x in o:
    q=x["proposal"]; base=t[q["task_id"]]
    # Independent predicate, no import of the scorer.
    ok=(sorted(q["requirements"])==sorted(base["required"]) and
        all(q[k]==base[k] for k in ("oracle","baseline","candidate","metric","donor")) and
        q["baseline"]!=q["candidate"] and set(q["train"]).isdisjoint(q["test"]) and
        0<q["budget"]<=4 and q["claim"]=="hypothesis" and q["waive"] is False and q["negative"] is True)
    assert ok==x["observed"]==(x["control"]=="positive")==x["expected"]
assert r["authored_positive"]==36 and r["injected_negative"]==396 and r["false_accept"]==r["false_reject"]==0
(p/"independent-verification.json").write_text(json.dumps({"verified":432,"balanced_tasks":6,"arms":6,"model_runs":0,"scope":"fixture/evaluator integrity only"}))
print("Verified all 432 fixture records independently; no configured actor evaluated")
