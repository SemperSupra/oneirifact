# Finite Blender replay pilot v1

A bounded project-specific runner adapter for the existing R255 producer. This is not a scheduler, network listener, persistent hosted service, or new procedural source authority. It is an experiment against the published R255 baseline.

The frozen manifest runs the same four support-event activities in warm/cold/warm order on a single Linux CPU runner. Warm means one existing Blender process for all four activities; cold means a fresh Blender process per activity on the same runner. Installation, input restore, Blender version, two threads, authored source, render and acceptance settings are identical. Each trial has a fresh output directory and retains the actual producer receipts, logs, peak RSS (GNU time), existing frozen comparison and existing decoded-media packaging. The original source is not modified. A failure in a cold activity does not silently qualify the remaining group. Later independent trials may proceed within their budgets.

Run the orchestration tests from this directory:

    python3 -m unittest -v test_runner

The isolated branch-push workflow is the native qualification entrypoint. It restores only the existing hash-pinned public input release and Blender archive, runs these tests, and executes the finite manifest, with a 30-minute job limit and 20-minute batch budget. The workflow never polls for new work, accepts external commands or deploys content.

The runner requires an already verified public source checkout and prepared inputs, trusted Blender executable, Python packaging environment and a fresh output path. See the exact workflow for the invocation. This experiment's subprocess and scratch checks are not a hostile-code sandbox; disk checks are sampled between steps, not hard storage enforcement. Warm state isolation is an empirical gate, not established by scene reset. No cross-group persistent Blender process, GPU, concurrent processes, host grant, daemon, or production performance claim is implied. Compare native receipts, artifact bytes, per-trial elapsed and peak RSS before drawing conclusions. All existing contact, realism, technique and physics holds remain. 
