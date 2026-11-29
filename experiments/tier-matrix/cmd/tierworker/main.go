package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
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

func summarizeInput(data []byte) (result, error) {
	if len(data) > maxSourceBytes {
		return result{}, errors.New("source exceeds bound")
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	opening, err := decoder.Token()
	if err != nil || opening != json.Delim('{') {
		return result{}, errors.New("source must be a JSON object")
	}
	fields := make(map[string]json.RawMessage, 2)
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return result{}, errors.New("malformed source object")
		}
		key, ok := token.(string)
		if !ok || (key != "name" && key != "samples") {
			return result{}, errors.New("unknown source field")
		}
		if _, exists := fields[key]; exists {
			return result{}, errors.New("duplicate source field")
		}
		var raw json.RawMessage
		if err := decoder.Decode(&raw); err != nil {
			return result{}, errors.New("malformed source object")
		}
		fields[key] = raw
	}
	closing, err := decoder.Token()
	if err != nil || closing != json.Delim('}') {
		return result{}, errors.New("unterminated source object")
	}
	if decoder.Decode(new(any)) != io.EOF {
		return result{}, errors.New("trailing source content")
	}
	if len(fields) != 2 {
		return result{}, errors.New("missing source field")
	}
	var name string
	if err := json.Unmarshal(fields["name"], &name); err != nil || strings.TrimSpace(name) == "" {
		return result{}, errors.New("name must be a non-empty string")
	}
	var samples []*int
	if err := json.Unmarshal(fields["samples"], &samples); err != nil {
		return result{}, errors.New("samples must be an array of integers")
	}
	if len(samples) == 0 || len(samples) > 64 {
		return result{}, errors.New("samples must contain 1 to 64 entries")
	}
	output := result{SourceSHA256: sha(data), Count: len(samples)}
	for _, sample := range samples {
		if sample == nil {
			return result{}, errors.New("sample must be an integer")
		}
		if *sample < -1000 || *sample > 1000 {
			return result{}, errors.New("sample exceeds bound")
		}
		output.Sum += *sample
	}
	return output, nil
}

func readSource(path string) ([]byte, error) {
	info, err := os.Stat(path)
	if err != nil {
		return nil, errors.New("cannot inspect source file")
	}
	if !info.Mode().IsRegular() {
		return nil, errors.New("source must be a regular file")
	}
	file, err := os.Open(path)
	if err != nil {
		return nil, errors.New("cannot open source file")
	}
	defer file.Close()
	info, err = file.Stat()
	if err != nil || !info.Mode().IsRegular() {
		return nil, errors.New("source must be a regular file")
	}
	return readSourceBytes(file)
}

func readSourceBytes(reader io.Reader) ([]byte, error) {
	data, err := io.ReadAll(io.LimitReader(reader, maxSourceBytes+1))
	if err != nil {
		return nil, errors.New("cannot read source")
	}
	return data, nil
}

func rejectSource(err error) {
	fmt.Fprintln(os.Stderr, "invalid source:", err)
	os.Exit(2)
}

func summarize() {
	data, err := readSourceBytes(os.Stdin)
	if err != nil {
		rejectSource(err)
	}
	output, err := summarizeInput(data)
	if err != nil {
		rejectSource(err)
	}
	fmt.Println(string(checked(json.Marshal(output))))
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
	require(exited && exitError.ExitCode() == 2 && string(exitError.Stderr) == "invalid source: source exceeds bound\n" && len(rejected) == 0, "oversize rejection was not observed")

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
			var err error
			input, err = readSource(os.Args[3])
			if err != nil {
				rejectSource(err)
			}
		}
		expected, err := summarizeInput(input)
		if err != nil {
			rejectSource(err)
		}
		if err := os.Mkdir(os.Args[2], 0700); err != nil {
			panic(err)
		}
		run(os.Args[2], input, expected)
	default:
		fmt.Fprintln(os.Stderr, "usage: tierworker run NEW_OUTPUT_DIRECTORY [SOURCE_JSON]")
		os.Exit(2)
	}
}
