package editor

import (
	"context"
	"testing"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
)

// Затвор /validate заменяет однозначные английские названия до проверки и
// проверяет уже заменённый текст. Шлюз раньше публиковал кандидата модели с
// английскими названиями, то есть не тот текст, который прошёл проверку.
const (
	latinCandidate = "## Муллиган\nРазыграйте Battlecry на втором ходу."
	latinFixed     = "## Муллиган\nРазыграйте Боевой клич на втором ходу."
)

func latinAutofix() *analyzer.TextAutofix {
	return &analyzer.TextAutofix{Text: latinFixed, Replacements: []analyzer.AutofixReplacement{
		{From: "Battlecry", To: "Боевой клич", Kind: "mechanic", Count: 1, Lines: []int{2}},
	}}
}

func assertAutofixPublished(t *testing.T, res *Result) {
	t.Helper()
	if res.Text != latinFixed {
		t.Fatalf("опубликован не проверенный затвором текст: %q", res.Text)
	}
	if res.TextAutofix == nil || !res.TextAutofix.Applied || len(res.TextAutofix.Replacements) != 1 ||
		res.TextAutofix.Replacements[0].From != "Battlecry" {
		t.Fatalf("в ответе нужен лог замен: %+v", res.TextAutofix)
	}
	if res.Verdict != nil && res.Verdict.TextAutofix != nil {
		t.Fatalf("текст после замены уже в text; копия в verdict лишняя: %+v", res.Verdict.TextAutofix)
	}
}

func TestEditPublishesTextAfterGateAutofix(t *testing.T) {
	an := &capturedAnalyzer{verdicts: []analyzer.Verdict{{Accepted: true, TextAutofix: latinAutofix()}}}
	srv := an.server(t)
	defer srv.Close()
	lm := fakeLLM(t, latinCandidate)
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 3).Edit(context.Background(), Request{
		Text: "## Муллиган\nРазыграйте Battlecry на 2 ходу.", Game: "hearthstone", Profile: "constructed-guide",
	})
	if err != nil {
		t.Fatal(err)
	}
	if !res.Accepted {
		t.Fatalf("правка должна быть принята: %+v", res)
	}
	assertAutofixPublished(t, res)
}

func TestRewritePublishesTextAfterGateAutofix(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{{Accepted: true, TextAutofix: latinAutofix()}}}
	srv := an.server(t)
	defer srv.Close()
	lm, _ := countingLLM(t, outlineJSON, latinCandidate)
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 3).Edit(context.Background(), Request{
		Text: rewriteSource, Game: "hearthstone", Profile: "constructed-guide", Mode: DepthRewrite,
	})
	if err != nil {
		t.Fatal(err)
	}
	if !res.Accepted {
		t.Fatalf("переплавка должна быть принята: %+v", res)
	}
	assertAutofixPublished(t, res)
}

func TestRewriteBestEffortPublishesTextAfterGateAutofix(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{
		{Accepted: false, Violations: violations("structure_missing"), TextAutofix: latinAutofix()},
	}}
	srv := an.server(t)
	defer srv.Close()
	lm, _ := countingLLM(t, outlineJSON, latinCandidate)
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 1).Edit(context.Background(), Request{
		Text: rewriteSource, Game: "hearthstone", Profile: "constructed-guide", Mode: DepthRewrite,
	})
	if err != nil {
		t.Fatal(err)
	}
	if res.BestEffort == nil {
		t.Fatalf("ожидался лучший вариант: %+v", res)
	}
	assertAutofixPublished(t, res)
}

func TestRejectedEditReturnsSourceWithoutAutofix(t *testing.T) {
	an := &capturedAnalyzer{verdicts: []analyzer.Verdict{
		{Accepted: false, Violations: violations("FACTUAL_SEMANTIC_DRIFT"), TextAutofix: latinAutofix()},
	}}
	srv := an.server(t)
	defer srv.Close()
	lm := fakeLLM(t, latinCandidate)
	defer lm.Close()

	source := "## Муллиган\nРазыграйте Battlecry на 2 ходу."
	res, err := newService(t, srv.URL, lm.URL, 1).Edit(context.Background(), Request{
		Text: source, Game: "hearthstone", Profile: "constructed-guide",
	})
	if err != nil {
		t.Fatal(err)
	}
	// Отклонённая правка возвращает исходник без изменений: замена
	// относилась к кандидату, а не к нему.
	if res.Text != source || res.TextAutofix != nil {
		t.Fatalf("исходник должен вернуться без автозамены: %q %+v", res.Text, res.TextAutofix)
	}
}
