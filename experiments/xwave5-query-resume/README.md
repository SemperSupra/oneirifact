# Query-batch checkpoint recovery witness

Original public research experiment. Existing local-only ledger is unchanged.
A child computes one query at a time and must receive an ACK before starting
the next query. The parent fsyncs a pinned prefix at 17 (all) or 31 (checked)
queries, kills the child, reopens the journal, and resumes only the suffix under
a larger lease epoch. Independent SQLite closure and frozen result hashes
check all output, prefix and suffix. Actual cancellation stops a second child
after three queries. The trusted parent holds the checkpoint digest; this does
not qualify parent-crash recovery, power loss, hostile custody, distributed
leases, or checkpointing inside one query. No product or MCP implementation.
