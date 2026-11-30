package pipeline

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/Manacost-Labs/EditorTeam/go/internal/llm"
)

// stageTemperatures поднимает OpenAI-совместимый провайдер поверх сценария
// fakeLLM и записывает каждый вызов как «этап@температура».
func stageTemperatures(t *testing.T, script *fakeLLM) (*httptest.Server, func() []string) {
	t.Helper()
	var mu sync.Mutex
	var calls []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Messages    []llm.Message `json:"messages"`
			Temperature float64       `json:"temperature"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("запрос к модели: %v", err)
		}
		mu.Lock()
		reply, _ := script.Complete(r.Context(), body.Messages, 0)
		calls = append(calls, fmt.Sprintf("%s@%.1f", stageOf(body.Messages[0].Content), body.Temperature))
		mu.Unlock()
		raw, _ := json.Marshal(reply)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"choices":[{"message":{"role":"assistant","content":` + string(raw) + `}}]}`))
	}))
	return srv, func() []string {
		mu.Lock()
		defer mu.Unlock()
		return append([]string(nil), calls...)
	}
}

// Клиенты собраны как в cmd/editorteam: одна модель, правка 0.4, переплавка
// 0.9, проверка — базовый клиент с llm.ReviewTemperature.
func temperatureService(url string) *Service {
	base := llm.New("openrouter", "test-model", "k", "", "", 5*time.Second)
	base.SetEndpointForTest(url)
	service := New(base.WithTemperature(0.4), nil, "test")
	service.Rewriter = base.WithTemperature(0.9)
	service.Reviewer = base
	return service
}

func TestV2RewriteDraftUsesRewriteTemperatureAndReviewStaysLow(t *testing.T) {
	cases := map[string][]string{
		"rewrite": {"analysis@0.4", "rewrite@0.9", "critic@0.2", "repair@0.4", "critic@0.2"},
		"edit":    {"analysis@0.4", "rewrite@0.4", "critic@0.2", "repair@0.4", "critic@0.2"},
	}
	for mode, want := range cases {
		script := &fakeLLM{replies: []string{
			analysisJSON, "Черновик.",
			criticJSON("repair", warning("critic.clarity", "уточнить")),
			"Исправлено.", criticJSON("accept"),
		}}
		srv, calls := stageTemperatures(t, script)
		result, err := temperatureService(srv.URL).Run(context.Background(), Request{
			Text: "Исходник.", Mode: mode, Game: "hearthstone", Profile: "constructed-guide",
		})
		srv.Close()
		if err != nil {
			t.Fatal(err)
		}
		if got := calls(); strings.Join(got, ",") != strings.Join(want, ",") {
			t.Fatalf("%s: этапы и температуры %v, ожидалось %v (%+v)", mode, got, want, result.RejectionReasons)
		}
	}
}
