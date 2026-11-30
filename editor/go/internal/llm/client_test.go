package llm

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestTruncatedCompletionIsAnError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"choices":[{"message":{"role":"assistant","content":"Половина гайда"},"finish_reason":"length"}]}`))
	}))
	defer server.Close()
	client := New("openrouter", "model", "key", "", "", time.Second)
	client.SetEndpointForTest(server.URL)
	if _, err := client.Complete(context.Background(), []Message{{Role: "user", Content: "Напиши гайд"}}, 0); !errors.Is(err, ErrTruncated) {
		t.Fatalf("truncated answer must not look complete: %v", err)
	}
}

func TestStoppedCompletionIsReturned(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"choices":[{"message":{"role":"assistant","content":" Готово "},"finish_reason":"stop"}]}`))
	}))
	defer server.Close()
	client := New("openrouter", "model", "key", "", "", time.Second)
	client.SetEndpointForTest(server.URL)
	text, err := client.Complete(context.Background(), []Message{{Role: "user", Content: "Правь"}}, 0)
	if err != nil || text != "Готово" {
		t.Fatalf("complete answer: %q %v", text, err)
	}
}

func TestCompletionSendsStageTemperature(t *testing.T) {
	var got []float64
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body struct {
			Temperature float64 `json:"temperature"`
		}
		_ = json.NewDecoder(r.Body).Decode(&body)
		got = append(got, body.Temperature)
		_, _ = w.Write([]byte(`{"choices":[{"message":{"role":"assistant","content":"ок"},"finish_reason":"stop"}]}`))
	}))
	defer server.Close()
	base := New("openrouter", "model", "key", "", "", time.Second)
	base.SetEndpointForTest(server.URL)
	rewrite := base.WithTemperature(0.7)
	msgs := []Message{{Role: "user", Content: "Правь"}}
	for _, client := range []*Client{base, rewrite, base} {
		if _, err := client.Complete(context.Background(), msgs, 0); err != nil {
			t.Fatal(err)
		}
	}
	if len(got) != 3 || got[0] != ReviewTemperature || got[1] != 0.7 || got[2] != ReviewTemperature {
		t.Fatalf("базовый клиент держит температуру проверки, копия — свою: %v", got)
	}
	if ReviewTemperature > 0.2 {
		t.Fatalf("ревью и факт-чек не выше 0.2: %v", ReviewTemperature)
	}
	if rewrite.Model() != base.Model() {
		t.Fatal("копия с другой температурой должна звать ту же модель")
	}
}
