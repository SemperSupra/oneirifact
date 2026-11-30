package main

import (
	"os"
	"syscall"
)

func syncDirectory(path string) error {
	name, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return &os.PathError{Op: "encode directory path", Path: path, Err: err}
	}
	// FlushFileBuffers requires GENERIC_WRITE. BACKUP_SEMANTICS permits opening
	// the directory itself while normal filesystem access checks still apply.
	handle, err := syscall.CreateFile(name, syscall.GENERIC_WRITE,
		syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE|syscall.FILE_SHARE_DELETE,
		nil, syscall.OPEN_EXISTING, syscall.FILE_FLAG_BACKUP_SEMANTICS, 0)
	if err != nil {
		return &os.PathError{Op: "open directory for flush", Path: path, Err: err}
	}
	flushErr := syscall.FlushFileBuffers(handle)
	closeErr := syscall.CloseHandle(handle)
	if flushErr != nil {
		return &os.PathError{Op: "flush directory", Path: path, Err: flushErr}
	}
	return closeErr
}
