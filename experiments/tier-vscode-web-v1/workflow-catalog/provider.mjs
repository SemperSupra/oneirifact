// Original browser-compatible admission prototype; no network, credentials or side effects.
export const profile = Object.freeze({id:"oneirifact.cycles.regression.v1",kind:"software-qualification",runner:"standard-public-ubuntu",width:320,height:180,samples:8,threads:2,timeoutSeconds:90});
export function admit(request, observed) {
  const fail = reason => ({ok:false,reason});
  if (!request || !observed) return fail("missing");
  if (request.profile !== profile.id || request.purpose !== profile.kind) return fail("purpose");
  if (observed.visibility !== "public" || observed.runner !== profile.runner || observed.workloadAdmitted !== true || observed.zeroPaidBudget !== true) return fail("provider");
  if (observed.rights !== "original-public-safe" || request.consent !== true) return fail("rights");
  if (!/^[a-f0-9]{40}$/.test(request.sourceSha ?? "") || request.sourceSha !== observed.sourceSha) return fail("source");
  if (!/^[a-f0-9]{64}$/.test(request.workflowDigest ?? "") || request.workflowDigest !== observed.workflowDigest) return fail("workflow");
  if (!/^[a-f0-9]{32}$/.test(request.operationId ?? "")) return fail("operation");
  if (request.width !== profile.width || request.height !== profile.height || request.samples !== profile.samples || request.threads !== profile.threads || request.timeoutSeconds !== profile.timeoutSeconds) return fail("bounds");
  const allowed = ["profile","purpose","consent","sourceSha","workflowDigest","operationId","width","height","samples","threads","timeoutSeconds"];
  if (Object.keys(request).some(k=>!allowed.includes(k))) return fail("unknown-input");
  return {ok:true,plan:Object.freeze({...profile,sourceSha:request.sourceSha,workflowDigest:request.workflowDigest,operationId:request.operationId,sourceWrite:false})};
}
