package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

const maxSourceBytes = 4096

func sha(data []byte) string {
	hash := sha256.Sum256(data)
	return hex.EncodeToString(hash[:])
}

func require(ok bool, message string) {
	if !ok {
		panic(message)
	}
}

func checked[T any](value T, err error) T {
	if err != nil {
		panic(err)
	}
	return value
}

type result struct {
	SourceSHA256 string `json:"source_sha256"`
	Count        int    `json:"count"`
	Sum          int    `json:"sum"`
}

const defaultSource = `{"name":"original public work sample","samples":[4,7,-2,13]}`

func summarizeInput(data []byte) result {
	require(len(data) <= maxSourceBytes, "source exceeds bound")
	decoder := json.NewDecoder(bytes.NewReader(data))
	require(checked(decoder.Token()) == json.Delim('{'), "source must be an object")
	fields := make(map[string]json.RawMessage, 2)
	for decoder.More() {
		key, ok := checked(decoder.Token()).(string)
		require(ok && (key == "name" || key == "samples"), "unknown source field")
		_, exists := fields[key]
		require(!exists, "duplicate source field")
		var raw json.RawMessage
		if err := decoder.Decode(&raw); err != nil {
			panic(err)
		}
		fields[key] = raw
	}
	require(checked(decoder.Token()) == json.Delim('}'), "unterminated source object")
	require(decoder.Decode(new(any)) == io.EOF, "trailing source content")
	require(len(fields) == 2, "missing source field")
	var name string
	if err := json.Unmarshal(fields["name"], &name); err != nil {
		panic(err)
	}
	var samples []*int
	if err := json.Unmarshal(fields["samples"], &samples); err != nil {
		panic(err)
	}
	require(strings.TrimSpace(name) != "" && len(samples) > 0 && len(samples) <= 64, "invalid source")
	output := result{SourceSHA256: sha(data), Count: len(samples)}
	for _, sample := range samples {
		require(sample != nil, "sample must be an integer")
		require(*sample >= -1000 && *sample <= 1000, "sample exceeds bound")
		output.Sum += *sample
	}
	return output
}

func readSource(path string) []byte {
	require(checked(os.Stat(path)).Mode().IsRegular(), "source must be a regular file")
	file := checked(os.Open(path))
	defer file.Close()
	require(checked(file.Stat()).Mode().IsRegular(), "source must be a regular file")
	return checked(io.ReadAll(io.LimitReader(file, maxSourceBytes+1)))
}

func summarize() {
	data := checked(io.ReadAll(io.LimitReader(os.Stdin, maxSourceBytes+1)))
	fmt.Println(string(checked(json.Marshal(summarizeInput(data)))))
}

func startWaitingWorker(executable string) *exec.Cmd {
	command := exec.Command(executable, "worker-wait")
	pipe := checked(command.StdoutPipe())
	if err := command.Start(); err != nil {
		panic(err)
	}
	ready := make(chan bool, 1)
	go func() {
		line, err := bufio.NewReader(pipe).ReadString('\n')
		ready <- err == nil && line == "ready\n"
	}()
	select {
	case ok := <-ready:
		if ok {
			return command
		}
	case <-time.After(5 * time.Second):
	}
	_ = command.Process.Kill()
	_ = command.Wait()
	panic("worker did not report readiness")
}

func killWorker(command *exec.Cmd) {
	if err := command.Process.Kill(); err != nil {
		panic(err)
	}
	require(command.Wait() != nil, "killed worker exited successfully")
}

func run(dir string, input []byte, expected result) {
	executable := checked(os.Executable())
	path := filepath.Join(dir, "journal")
	ledger := checked(tm.OpenLocalLedger(path))
	request := tm.Request{ID: "summary", SourceSHA256: sha(input), Operation: "analyze", Units: 1, Entitled: true, Rights: true, LocalOnly: true}
	candidates := []tm.Candidate{{ID: "local-worker", Tier: tm.StudioFull, Location: "local", Qualified: true, Probed: true, Operations: []string{"analyze"}, CapacityUnits: 1}}
	checked(ledger.Submit(request, candidates, input))
	revision := ledger.Revision()
	checked(ledger.Submit(request, candidates, input))
	require(ledger.Revision() == revision, "duplicate submit changed journal")
	first := checked(ledger.Claim(request.ID, 10, 5))
	killWorker(startWaitingWorker(executable))

	ledger = checked(tm.OpenLocalLedger(path))
	second := checked(ledger.Claim(request.ID, 15, 5))
	require(second.LeaseEpoch > first.LeaseEpoch, "lease epoch did not advance")
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	command := exec.CommandContext(ctx, executable, "worker-summarize")
	command.Stdin = bytes.NewReader(checked(ledger.ReadObject(request.SourceSHA256)))
	output := checked(command.Output())
	var decoded result
	if err := json.Unmarshal(output, &decoded); err != nil {
		panic(err)
	}
	require(decoded == expected, "wrong worker result")
	_, err := ledger.Complete(request.ID, first.LeaseEpoch, 16, output)
	require(err != nil && err.Error() == "STALE_OR_EXPIRED_LEASE", "stale worker was not fenced")
	job := checked(ledger.Complete(request.ID, second.LeaseEpoch, 17, output))

	request.ID = "cancel"
	checked(ledger.Submit(request, candidates, input))
	claimed := checked(ledger.Claim(request.ID, 18, 5))
	worker := startWaitingWorker(executable)
	checked(ledger.Cancel(request.ID))
	killWorker(worker)
	_, err = ledger.Complete(request.ID, claimed.LeaseEpoch, 19, output)
	require(err != nil && err.Error() == "STALE_OR_EXPIRED_LEASE", "cancelled worker completion admitted")
	ledger = checked(tm.OpenLocalLedger(path))
	complete, ok := ledger.Get("summary")
	require(ok && complete.State == tm.JobComplete && complete.OutputSHA256 == sha(output), "completed state lost")
	cancelled, ok := ledger.Get("cancel")
	require(ok && cancelled.State == tm.JobCancelled && cancelled.OutputSHA256 == "", "cancelled state lost")
	require(bytes.Equal(checked(ledger.ReadObject(job.OutputSHA256)), output), "artifact readback mismatch")

	oversized := exec.CommandContext(ctx, executable, "worker-summarize")
	oversized.Stdin = strings.NewReader(strings.Repeat("x", maxSourceBytes+1))
	rejected, err := oversized.Output()
	exitError, exited := err.(*exec.ExitError)
	require(exited && bytes.Contains(exitError.Stderr, []byte("source exceeds bound")) && len(rejected) == 0, "oversize rejection was not observed")

	if err := os.WriteFile(filepath.Join(dir, "result.json"), output, 0600); err != nil {
		panic(err)
	}
	report := map[string]any{
		"schema": "oneirifact.original-subprocess-witness/v1",
		"status": "PASS", "source_sha256": request.SourceSHA256, "output_sha256": job.OutputSHA256,
		"first_epoch": first.LeaseEpoch, "recovered_epoch": second.LeaseEpoch, "journal_revision": ledger.Revision(),
		"idempotent_submit": true, "killed_worker": true, "stale_completion_rejected": true,
		"cancelled_worker_killed": true, "cancelled_completion_rejected": true, "oversize_rejected": true,
		"reopen_and_artifact_readback": true,
	}
	fmt.Println(string(checked(json.MarshalIndent(report, "", "  "))))
}

func main() {
	switch {
	case len(os.Args) == 2 && os.Args[1] == "worker-wait":
		fmt.Println("ready")
		time.Sleep(30 * time.Second)
	case len(os.Args) == 2 && os.Args[1] == "worker-summarize":
		summarize()
	case (len(os.Args) == 3 || len(os.Args) == 4) && os.Args[1] == "run":
		input := []byte(defaultSource)
		if len(os.Args) == 4 {
			input = readSource(os.Args[3])
		}
		expected := summarizeInput(input)
		if err := os.Mkdir(os.Args[2], 0700); err != nil {
			panic(err)
		}
		run(os.Args[2], input, expected)
	default:
		fmt.Fprintln(os.Stderr, "usage: tierworker run NEW_OUTPUT_DIRECTORY [SOURCE_JSON]")
		os.Exit(2)
	}
}
