import test from "node:test";
import assert from "node:assert/strict";
import {admit,profile} from "./provider.mjs";
const q={profile:profile.id,purpose:profile.kind,consent:true,sourceSha:"a".repeat(40),workflowDigest:"b".repeat(64),operationId:"c".repeat(32),width:320,height:180,samples:8,threads:2,timeoutSeconds:90};
const o={visibility:"public",runner:profile.runner,workloadAdmitted:true,zeroPaidBudget:true,rights:"original-public-safe",sourceSha:q.sourceSha,workflowDigest:q.workflowDigest};
test("exact immutable derived-only plan",()=>{const r=admit(q,o);assert.equal(r.ok,true);assert.equal(r.plan.sourceWrite,false);assert.equal(r.plan.sourceSha,q.sourceSha);assert.equal(Object.isFrozen(r.plan),true)});
for(const [name,change,obs,reason] of [
["private",{}, {visibility:"private"},"provider"],
["paid",{}, {zeroPaidBudget:false},"provider"],
["unadmitted",{}, {workloadAdmitted:false},"provider"],
["protected",{}, {rights:"private"},"rights"],
["consent",{consent:false},{},"rights"],
["changed source",{sourceSha:"d".repeat(40)},{},"source"],
["workflow drift",{workflowDigest:"d".repeat(64)},{},"workflow"],
["unbounded",{samples:800},{},"bounds"],
["general rendering",{purpose:"production-render"},{},"purpose"],
["arbitrary shell",{shell:"true"},{},"unknown-input"],
["invalid operation",{operationId:"x"},{},"operation"]
]) test(name,()=>assert.deepEqual(admit({...q,...change},{...o,...obs}),{ok:false,reason}));
