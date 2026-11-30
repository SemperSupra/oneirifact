# Windows checkpoint capability distinction

Successor to the immutable X-WAVE-6 source-union experiment. The strict
directory-sync default is retained. Windows may explicitly request process-only
recovery, conditional on exact file synchronization, atomic nonclobber hard-link
publication and byte readback; only the observed directory-sync access-denied
case is permitted in that opt-in. No claim of directory or power-loss
durability. Child processes are killed/reaped on every parent error. The
Windows test requires strict rejection with no result, successful scoped
recovery against existing pinned result and independent query oracles, and
executable cleanup; macOS controls require strict success and reject the
Windows-specific opt-in. No core ledger edits, production or release.
