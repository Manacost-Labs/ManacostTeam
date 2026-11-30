//go:build livebaseline

// Рендер промптов живого baseline (editor/evals/live-baseline-2026-11).
//
// Файл не лежит в пакете editor: live_baseline.py подключает его через
// `go test -overlay` к пакету internal/editor того worktree, код которого
// измеряется («до» или «после»). Используется только публичный путь шлюза:
// editor.New → Service.Edit с настоящим анализатором (Python-сайдкар того же
// worktree). Модель заменена файлом: каждый вызов модели пишет
// NN-<этап>.prompt.md и останавливает прогон, пока агент-модель не положит
// рядом NN-<этап>.answer.md. Следующий запуск проигрывает те же шаги заново
// (код и анализатор детерминированы), подставляет готовые ответы и рендерит
// следующий промпт. Расхождение уже записанного промпта — ошибка, а не
// перезапись.
//
// Независимая проверка фактов (Reviewer) в baseline не запускается: на ней
// прогон останавливается, а вердикт затвора /validate записан из настоящего
// ответа анализатора.
package editor

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
	"github.com/Manacost-Labs/EditorTeam/go/internal/llm"
)

const (
	lbEnvRunDir      = "LIVE_BASELINE_RUN_DIR"
	lbEnvAnalyzer    = "LIVE_BASELINE_ANALYZER_URL"
	lbEnvModel       = "LIVE_BASELINE_MODEL"
	lbEnvItems       = "LIVE_BASELINE_ITEMS"
	lbEnvMaxAttempts = "LIVE_BASELINE_MAX_ATTEMPTS"

	lbSystemMarker    = "<<<SYSTEM>>>"
	lbUserMarker      = "<<<USER>>>"
	lbAssistantMarker = "<<<ASSISTANT>>>"
)

// lbStop прерывает Service.Edit на вызове модели без готового ответа или на
// независимой проверке фактов, которую baseline не выполняет.
type lbStop struct {
	reason string
	stage  string
	err    error
}

type lbCall struct {
	N            int    `json:"n"`
	Stage        string `json:"stage"`
	Messages     int    `json:"messages"`
	PromptSHA256 string `json:"prompt_sha256"`
	AnswerSHA256 string `json:"answer_sha256,omitempty"`
	AnswerMTime  string `json:"answer_mtime,omitempty"`
}

type lbExchange struct {
	N        int             `json:"n"`
	Path     string          `json:"path"`
	Status   int             `json:"status"`
	Request  json.RawMessage `json:"request"`
	Response json.RawMessage `json:"response"`
}

type lbStatus struct {
	Schema       int             `json:"schema"`
	ID           string          `json:"id"`
	State        string          `json:"state"` // pending | complete | error
	PendingStage string          `json:"pending_stage,omitempty"`
	Stop         string          `json:"stop,omitempty"`
	Error        string          `json:"error,omitempty"`
	Model        string          `json:"model"`
	MaxAttempts  int             `json:"max_attempts"`
	RenderedAt   string          `json:"rendered_at"`
	Calls        []lbCall        `json:"calls"`
	Gateway      []string        `json:"gateway"`
	Result       json.RawMessage `json:"result,omitempty"`
}

type lbCompleter struct {
	dir   string
	model string
	calls []lbCall
}

func (c *lbCompleter) Model() string { return c.model }

func lbStageKind(msgs []llm.Message) string {
	system := ""
	if len(msgs) > 0 && msgs[0].Role == "system" {
		system = msgs[0].Content
	}
	kind := "call"
	switch {
	case strings.HasPrefix(system, "Ты готовишь план переплавки"):
		kind = "outline"
	case strings.HasPrefix(system, "Ты переплавляешь"):
		kind = "rewrite"
	case strings.HasPrefix(system, "Ты редактируешь"):
		kind = "edit"
	}
	if len(msgs) > 2 {
		kind += "-retry"
	}
	return kind
}

func lbRenderPrompt(header string, msgs []llm.Message) string {
	var b strings.Builder
	b.WriteString("<!-- " + header + " -->\n")
	for _, m := range msgs {
		switch m.Role {
		case "system":
			b.WriteString(lbSystemMarker + "\n")
		case "assistant":
			b.WriteString(lbAssistantMarker + "\n")
		default:
			b.WriteString(lbUserMarker + "\n")
		}
		b.WriteString(m.Content)
		if !strings.HasSuffix(m.Content, "\n") {
			b.WriteString("\n")
		}
	}
	return b.String()
}

func lbHash(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func (c *lbCompleter) Complete(_ context.Context, msgs []llm.Message, _ int) (string, error) {
	n := len(c.calls) + 1
	stage := fmt.Sprintf("%02d-%s", n, lbStageKind(msgs))
	raw, err := json.MarshalIndent(msgs, "", "  ")
	if err != nil {
		panic(lbStop{reason: "error", stage: stage, err: err})
	}
	digest := lbHash(raw)
	call := lbCall{N: n, Stage: stage, Messages: len(msgs), PromptSHA256: digest}
	prompt := lbRenderPrompt(fmt.Sprintf("live-baseline id=%s stage=%s messages=%d sha256=%s",
		filepath.Base(c.dir), stage, len(msgs), digest), msgs)
	promptPath := filepath.Join(c.dir, stage+".prompt.md")
	if old, err := os.ReadFile(promptPath); err == nil {
		if string(old) != prompt {
			panic(lbStop{reason: "error", stage: stage,
				err: fmt.Errorf("промпт %s уже записан и отличается от нового рендера: код, анализатор или ответ "+
					"предыдущего шага изменились; начните новый run", filepath.Base(promptPath))})
		}
	} else if errors.Is(err, os.ErrNotExist) {
		if err := os.WriteFile(promptPath, []byte(prompt), 0o644); err != nil {
			panic(lbStop{reason: "error", stage: stage, err: err})
		}
		if err := os.WriteFile(filepath.Join(c.dir, stage+".messages.json"), append(raw, '\n'), 0o644); err != nil {
			panic(lbStop{reason: "error", stage: stage, err: err})
		}
	} else {
		panic(lbStop{reason: "error", stage: stage, err: err})
	}
	answerPath := filepath.Join(c.dir, stage+".answer.md")
	answer, err := os.ReadFile(answerPath)
	if errors.Is(err, os.ErrNotExist) {
		c.calls = append(c.calls, call)
		panic(lbStop{reason: "pending", stage: stage})
	}
	if err != nil {
		panic(lbStop{reason: "error", stage: stage, err: err})
	}
	if info, err := os.Stat(answerPath); err == nil {
		call.AnswerMTime = info.ModTime().UTC().Format(time.RFC3339)
	}
	call.AnswerSHA256 = lbHash(answer)
	c.calls = append(c.calls, call)
	text := string(bytes.TrimPrefix(answer, []byte{0xEF, 0xBB, 0xBF}))
	return strings.ReplaceAll(text, "\r\n", "\n"), nil
}

// lbReviewer — точка остановки: текстовые этапы закончены, проверка фактов
// моделью в baseline не выполняется.
type lbReviewer struct{}

func (lbReviewer) Model() string { return "not-run" }

func (lbReviewer) Complete(context.Context, []llm.Message, int) (string, error) {
	panic(lbStop{reason: "reviewer_not_run"})
}

// lbProxy пересылает вызовы анализатора и записывает каждый обмен: вердикт
// затвора берётся из настоящего ответа /validate, а не пересчитывается.
type lbProxy struct {
	upstream string
	dir      string
	mu       sync.Mutex
	n        int
	files    []string
	err      error
}

func (p *lbProxy) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	body, err := io.ReadAll(r.Body)
	if err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}
	req, err := http.NewRequestWithContext(r.Context(), r.Method, p.upstream+r.URL.Path, bytes.NewReader(body))
	if err != nil {
		http.Error(w, err.Error(), http.StatusBadGateway)
		return
	}
	req.Header.Set("Content-Type", r.Header.Get("Content-Type"))
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		http.Error(w, err.Error(), http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()
	out, err := io.ReadAll(resp.Body)
	if err != nil {
		http.Error(w, err.Error(), http.StatusBadGateway)
		return
	}
	p.record(r.URL.Path, resp.StatusCode, body, out)
	for key, values := range resp.Header {
		for _, value := range values {
			w.Header().Add(key, value)
		}
	}
	w.WriteHeader(resp.StatusCode)
	_, _ = w.Write(out)
}

func lbRaw(data []byte) json.RawMessage {
	if json.Valid(data) {
		return json.RawMessage(data)
	}
	quoted, _ := json.Marshal(string(data))
	return json.RawMessage(quoted)
}

func (p *lbProxy) record(path string, status int, request, response []byte) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.n++
	name := fmt.Sprintf("%02d-%s.json", p.n, strings.ReplaceAll(strings.Trim(path, "/"), "/", "-"))
	raw, err := json.MarshalIndent(lbExchange{N: p.n, Path: path, Status: status,
		Request: lbRaw(request), Response: lbRaw(response)}, "", "  ")
	if err == nil {
		err = os.WriteFile(filepath.Join(p.dir, name), append(raw, '\n'), 0o644)
	}
	if err != nil && p.err == nil {
		p.err = err
	}
	p.files = append(p.files, "gateway/"+name)
}

func lbItems(runDir string) ([]string, error) {
	entries, err := os.ReadDir(runDir)
	if err != nil {
		return nil, err
	}
	only := map[string]bool{}
	for _, id := range strings.Split(os.Getenv(lbEnvItems), ",") {
		if id = strings.TrimSpace(id); id != "" {
			only[id] = true
		}
	}
	ids := []string{}
	for _, entry := range entries {
		if !entry.IsDir() || (len(only) > 0 && !only[entry.Name()]) {
			continue
		}
		if _, err := os.Stat(filepath.Join(runDir, entry.Name(), "request.json")); err == nil {
			ids = append(ids, entry.Name())
		}
	}
	sort.Strings(ids)
	return ids, nil
}

func TestLiveBaselineRender(t *testing.T) {
	runDir, upstream := os.Getenv(lbEnvRunDir), os.Getenv(lbEnvAnalyzer)
	if runDir == "" || upstream == "" {
		t.Skip("live baseline: нужны " + lbEnvRunDir + " и " + lbEnvAnalyzer)
	}
	model := os.Getenv(lbEnvModel)
	if model == "" {
		t.Fatal(lbEnvModel + " пустой: модель агента записывается в метаданные")
	}
	maxAttempts := 1
	if raw := os.Getenv(lbEnvMaxAttempts); raw != "" {
		value, err := strconv.Atoi(raw)
		if err != nil || value < 1 {
			t.Fatalf("%s=%q", lbEnvMaxAttempts, raw)
		}
		maxAttempts = value
	}
	ids, err := lbItems(runDir)
	if err != nil {
		t.Fatal(err)
	}
	if len(ids) == 0 {
		t.Fatalf("в %s нет каталогов с request.json", runDir)
	}
	for _, id := range ids {
		status := lbRenderItem(filepath.Join(runDir, id), id, upstream, model, maxAttempts)
		raw, _ := json.MarshalIndent(status, "", "  ")
		if err := os.WriteFile(filepath.Join(runDir, id, "status.json"), append(raw, '\n'), 0o644); err != nil {
			t.Fatal(err)
		}
		line := fmt.Sprintf("LIVE-BASELINE %s %s", id, status.State)
		if status.PendingStage != "" {
			line += " " + status.PendingStage
		}
		if status.Error != "" {
			line += " " + status.Error
			t.Error(line)
		}
		t.Log(line)
	}
}

func lbRenderItem(dir, id, upstream, model string, maxAttempts int) (status lbStatus) {
	status = lbStatus{Schema: 1, ID: id, Model: model, MaxAttempts: maxAttempts,
		RenderedAt: time.Now().UTC().Format(time.RFC3339), Calls: []lbCall{}, Gateway: []string{}}
	raw, err := os.ReadFile(filepath.Join(dir, "request.json"))
	if err != nil {
		status.State, status.Error = "error", err.Error()
		return status
	}
	var req Request
	if err := json.Unmarshal(raw, &req); err != nil {
		status.State, status.Error = "error", "request.json: "+err.Error()
		return status
	}
	gatewayDir := filepath.Join(dir, "gateway")
	if err := os.RemoveAll(gatewayDir); err == nil {
		err = os.MkdirAll(gatewayDir, 0o755)
	}
	if err != nil {
		status.State, status.Error = "error", err.Error()
		return status
	}
	proxy := &lbProxy{upstream: strings.TrimRight(upstream, "/"), dir: gatewayDir}
	server := httptest.NewServer(proxy)
	defer server.Close()

	completer := &lbCompleter{dir: dir, model: model}
	svc := New(completer, analyzer.New(server.URL, 15*time.Minute), maxAttempts)
	svc.Reviewer = lbReviewer{}

	defer func() {
		status.Calls = completer.calls
		status.Gateway = append(status.Gateway, proxy.files...)
		if proxy.err != nil && status.Error == "" {
			status.State, status.Error = "error", "запись обмена с анализатором: "+proxy.err.Error()
		}
	}()
	var (
		res     *Result
		editErr error
		stop    *lbStop
	)
	func() {
		defer func() {
			if r := recover(); r != nil {
				s, ok := r.(lbStop)
				if !ok {
					panic(r)
				}
				stop = &s
			}
		}()
		res, editErr = svc.Edit(context.Background(), req)
	}()
	switch {
	case stop != nil && stop.reason == "pending":
		status.State, status.PendingStage = "pending", stop.stage
	case stop != nil && stop.reason == "reviewer_not_run":
		status.State, status.Stop = "complete", "reviewer_not_run"
	case stop != nil:
		status.State, status.Error = "error", fmt.Sprintf("%s: %v", stop.stage, stop.err)
	case editErr != nil:
		status.State, status.Error = "error", editErr.Error()
	default:
		status.State, status.Stop = "complete", "edit_returned"
		if encoded, err := json.Marshal(res); err == nil {
			status.Result = encoded
		}
	}
	return status
}
