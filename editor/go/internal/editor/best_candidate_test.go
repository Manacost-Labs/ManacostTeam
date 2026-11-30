package editor

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
)

// recordingLLM отдаёт ответы по очереди и запоминает тела запросов.
func recordingLLM(t *testing.T, replies ...string) (*httptest.Server, func() []string) {
	t.Helper()
	var mu sync.Mutex
	bodies := []string{}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		mu.Lock()
		reply := replies[min(len(bodies), len(replies)-1)]
		bodies = append(bodies, string(body))
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"choices":[{"message":{"role":"assistant","content":` + mustJSON(reply) + `}}]}`))
	}))
	return srv, func() []string {
		mu.Lock()
		defer mu.Unlock()
		return append([]string(nil), bodies...)
	}
}

func violations(kinds ...string) []analyzer.Violation {
	out := make([]analyzer.Violation, 0, len(kinds))
	for _, kind := range kinds {
		out = append(out, analyzer.Violation{Kind: kind, Message: "нарушение " + kind})
	}
	return out
}

const rewriteSource = "Против агро не оставляйте Глиняного голема. Сборок две."

func TestRewriteWorseSecondAttemptReturnsFirst(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{
		{Accepted: false, Violations: violations("structure_missing")},
		{Accepted: false, Violations: violations("structure_missing", "form_tables", "term_replace")},
	}}
	anSrv := an.server(t)
	defer anSrv.Close()
	lm, _ := recordingLLM(t, outlineJSON, "## Сборки\nПервая проза.", "## Сборки\nВторая проза.")
	defer lm.Close()

	service := newService(t, anSrv.URL, lm.URL, 2)
	reviewer := &factualModel{review: goodFactualReview}
	service.Reviewer = reviewer
	res, err := service.Edit(context.Background(), Request{Text: rewriteSource, Game: "hearthstone",
		Profile: "constructed-guide", Mode: DepthRewrite})
	if err != nil {
		t.Fatal(err)
	}
	if res.Accepted {
		t.Fatal("нерешённые замечания не превращаются в принятую переплавку")
	}
	if res.Text != "## Сборки\nПервая проза." {
		t.Fatalf("вторая попытка хуже первой — вернуть первую, получено %q", res.Text)
	}
	if res.BestEffort == nil || res.BestEffort.Attempt != 1 || len(res.BestEffort.Unresolved) != 1 ||
		res.BestEffort.Unresolved[0].Kind != "structure_missing" {
		t.Fatalf("ответ должен назвать попытку и нерешённые нарушения: %+v", res.BestEffort)
	}
	if reviewer.reviews == 0 {
		t.Fatalf("лучший вариант без источников проходит независимую проверку фактов перед выдачей: %d", reviewer.reviews)
	}
	caveats := strings.Join(res.Caveats, " ")
	if !strings.Contains(caveats, "лучший вариант") || !strings.Contains(caveats, "нарушение structure_missing") {
		t.Fatalf("человеку нужно сказать, что вернули и что не решено: %v", res.Caveats)
	}
	if !strings.Contains(res.SaveStatus, "лучший вариант") {
		t.Fatalf("статус сохранения не должен говорить об исходнике: %q", res.SaveStatus)
	}
}

func TestRewriteFactualViolationReturnsSource(t *testing.T) {
	for name, verdicts := range map[string][]analyzer.Verdict{
		"отрицание": {
			{Accepted: false, Violations: violations("voice_below_norm", "FACTUAL_SEMANTIC_DRIFT")},
			{Accepted: false, Violations: violations("FACTUAL_SEMANTIC_DRIFT", "CERTAINTY_DRIFT", "structure_missing")},
		},
		"патч":        {{Accepted: false, Violations: violations("STALE_EVIDENCE")}},
		"числа":       {{Accepted: false, Violations: violations("protected_lost", "form_tables")}},
		"утверждения": {{Accepted: false, Violations: violations("CLAIM_COVERAGE_LOST")}},
		"неизвестное": {{Accepted: false, Violations: violations("owner_new_check")}},
	} {
		t.Run(name, func(t *testing.T) {
			an := &capturedAnalyzer{outlineOK: true, verdicts: verdicts}
			anSrv := an.server(t)
			defer anSrv.Close()
			lm, _ := recordingLLM(t, outlineJSON, "## Сборки\nОставляйте Глиняного голема.")
			defer lm.Close()

			res, err := newService(t, anSrv.URL, lm.URL, len(verdicts)).Edit(context.Background(), Request{
				Text: rewriteSource, Game: "hearthstone", Profile: "constructed-guide", Mode: DepthRewrite})
			if err != nil {
				t.Fatal(err)
			}
			if res.Accepted || res.Text != rewriteSource || res.BestEffort != nil {
				t.Fatalf("фактическое нарушение — вернуть исходник: %+v", res)
			}
			if !strings.Contains(res.SaveStatus, "возвращён исходный текст") {
				t.Fatalf("статус должен назвать возврат исходника: %q", res.SaveStatus)
			}
		})
	}
}

func TestRewriteBestCandidateFailingFactReviewReturnsSource(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{
		{Accepted: false, Violations: violations("structure_missing")},
	}}
	anSrv := an.server(t)
	defer anSrv.Close()
	lm, _ := recordingLLM(t, outlineJSON, "## Сборки\nОставляйте Глиняного голема.")
	defer lm.Close()

	service := newService(t, anSrv.URL, lm.URL, 1)
	reviewer := &factualModel{review: strings.Replace(goodFactualReview, `"no_new_facts":true`, `"no_new_facts":false`, 1)}
	service.Reviewer = reviewer
	res, err := service.Edit(context.Background(), Request{Text: rewriteSource, Game: "hearthstone",
		Profile: "constructed-guide", Mode: DepthRewrite})
	if err != nil {
		t.Fatal(err)
	}
	if reviewer.reviews == 0 || res.Accepted || res.Text != rewriteSource || res.BestEffort != nil {
		t.Fatalf("лучший вариант, не прошедший проверку фактов, не выдаётся: reviews=%d %+v", reviewer.reviews, res)
	}
}

func TestRewriteRetryRepairsBestCandidateNotTheLatest(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{
		{Accepted: false, Violations: violations("structure_missing")},
		{Accepted: false, Violations: violations("structure_missing", "form_tables", "term_replace")},
		{Accepted: true},
	}}
	anSrv := an.server(t)
	defer anSrv.Close()
	lm, bodies := recordingLLM(t, outlineJSON, "## Сборки\nПервая проза.", "## Сборки\nВторая проза.", "## Сборки\nТретья проза.")
	defer lm.Close()

	res, err := newService(t, anSrv.URL, lm.URL, 3).Edit(context.Background(), Request{Text: rewriteSource,
		Game: "hearthstone", Profile: "constructed-guide", Mode: DepthRewrite})
	if err != nil {
		t.Fatal(err)
	}
	if !res.Accepted || res.Text != "## Сборки\nТретья проза." {
		t.Fatalf("третья попытка проходит затвор: %+v", res)
	}
	got := bodies()
	if len(got) != 4 {
		t.Fatalf("план и три попытки прозы: %d запросов", len(got))
	}
	third := got[3]
	if !strings.Contains(third, "Первая проза.") || strings.Contains(third, "Вторая проза.") {
		t.Fatalf("повтор чинит лучший вариант, а не копит неудачные попытки: %s", third)
	}
	if strings.Contains(third, "нарушение form_tables") {
		t.Fatalf("повтор называет нарушения лучшего варианта, а не худшего: %s", third)
	}
}
