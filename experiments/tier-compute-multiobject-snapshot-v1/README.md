# Original bounded multi-object snapshot witness

Synthetic Linux-only read-only experiment. Two complete bounded descriptor-relative snapshots compare membership, inode, link count, size, ctime, mtime and digest. The anchor must be trusted by the caller. Hooks exercise actual filesystem changes in temporary directories, not arbitrary concurrent writers. Does not authorize recovery, deletion, product promotion or remote source custody. Go 1.23.2, offline vet and race test twice.
