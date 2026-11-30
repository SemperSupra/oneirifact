# Published construction worker continuity

This workflow consumes the existing public construction release, rebuilds the exact
X-WAVE-3 graph, and runs the existing X-WAVE-4 worker in independent all/checked
matrix jobs. Each run uses pinned source checkouts and verifies the immutable
release and graph bytes. A changed release must fail before a graph is written.

The source release and pinned graph builder are the recovery inputs. This workflow
does not require any prior Actions artifact, an Actions artifact token, or a
long-lived service. Its artifact is an execution receipt, not input for the next run.
This is read-only qualification against published product artifacts. Site publication
and production worker deployment remain under their existing release authorities.
