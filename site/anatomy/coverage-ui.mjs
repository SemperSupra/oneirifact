// Fail-closed presentation state for the anatomy coverage consumer.
// Verified data may populate the page; any failure must leave no stale rows,
// counts, notes, or enabled controls behind.
export function setCoverageControlsEnabled(enabled, doc=document) {
  for (const control of doc.querySelectorAll('#search, input[name="review"]'))
    control.disabled = !enabled;
}

export function clearCoverageUi(doc=document) {
  for (const id of ["coverage-rows", "coverage-notes", "stage-rows"])
    doc.getElementById(id).replaceChildren();
  for (const id of ["male-rows", "female-rows", "open-count", "flagged-count", "unflagged-count"])
    doc.getElementById(id).textContent = "—";
  for (const id of ["row-count", "excluded", "revision", "source-male", "source-female"])
    doc.getElementById(id).textContent = "";
  doc.getElementById("stage-status").textContent = "Age-source coverage unavailable.";
  setCoverageControlsEnabled(false, doc);
}
