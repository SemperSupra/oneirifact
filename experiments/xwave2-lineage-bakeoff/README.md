# Synthetic lineage storage bake-off

Original public-safe research, not a projection of private code or a product database.
Two independent jobs on standard public Linux runners exercise SQLite file reopen
and DuckDB-written Parquet readback using generated 128/512/2048-node DAGs.
Compare each query against a Python traversal, exact rows against generated source,
and logical receipts across two clean repetitions. Timings are observations, not
a statistically robust performance claim. Actual database and Parquet bytes are
retained as short-lived job evidence. No model, user input, private source, service,
external endpoint, extension download, schema promotion, or production release.
DuckDB 1.2.2 is a bounded experimental pin, not a production dependency recommendation.
Wheel hash from https://pypi.org/project/duckdb/1.2.2/ (CPython 3.12 manylinux x86_64).
The SQLite and Parquet jobs must have matching logical query hashes for acceptance.
