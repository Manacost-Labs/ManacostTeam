package pipeline

import (
	"context"
	"strings"
	"testing"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzers"
)

// autofixAnalyzer ведёт себя как Python-сайдкар: /validate заменяет
// «Battlecry» на «Боевой клич» и проверяет уже заменённый текст. stale
// имитирует автозамену, полученную для другого текста.
type autofixAnalyzer struct{ stale bool }

func (a *autofixAnalyzer) Name() string                 { return "python" }
func (a *autofixAnalyzer) Health(context.Context) error { return nil }
func (a *autofixAnalyzer) Analyze(_ context.Context, in analyzers.Input) (analyzers.Result, error) {
	result := analyzers.Result{Analyzer: "python"}
	if in.After == "" || !strings.Contains(in.After, "Battlecry") {
		return result, nil
	}
	checked := in.After
	if a.stale {
		checked = in.After + " (до последней правки)"
	}
	result.TextAutofix = &analyzer.TextAutofix{
		Text:         strings.ReplaceAll(in.After, "Battlecry", "Боевой клич"),
		Replacements: []analyzer.AutofixReplacement{{From: "Battlecry", To: "Боевой клич", Kind: "mechanic", Count: strings.Count(in.After, "Battlecry"), Lines: []int{1}}},
		Checked:      checked,
	}
	return result, nil
}

const (
	autofixSource    = "Battlecry разыгрывайте рано, это важно."
	autofixCandidate = "Разыграйте Battlecry рано."
	autofixFixed     = "Разыграйте Боевой клич рано."
)

func TestPipelinePublishesTextAfterGateAutofix(t *testing.T) {
	lm := &fakeLLM{replies: []string{analysisJSON, autofixCandidate, criticJSON("accept")}}
	result := run(t, lm, autofixSource, "edit", &autofixAnalyzer{})
	if !result.Accepted {
		t.Fatalf("правка должна быть принята: %+v", result.RejectionReasons)
	}
	if result.Text != autofixFixed {
		t.Fatalf("опубликован не проверенный затвором текст: %q", result.Text)
	}
	if result.TextAutofix == nil || !result.TextAutofix.Applied || len(result.TextAutofix.Replacements) != 1 {
		t.Fatalf("в ответе нужен лог замен: %+v", result.TextAutofix)
	}
	if len(result.Changes) == 0 || !strings.Contains(result.Changes[0].After, "Боевой клич") {
		t.Fatalf("diff должен описывать опубликованный текст: %+v", result.Changes)
	}
}

func TestPipelineSkipsAutofixForTextChangedAfterCheck(t *testing.T) {
	lm := &fakeLLM{replies: []string{analysisJSON, autofixCandidate, criticJSON("accept")}}
	result := run(t, lm, autofixSource, "edit", &autofixAnalyzer{stale: true})
	if result.Text != autofixCandidate {
		t.Fatalf("замена для другого текста не применяется: %q", result.Text)
	}
	if result.TextAutofix == nil || result.TextAutofix.Applied || result.TextAutofix.Skipped == "" {
		t.Fatalf("пропуск должен сопровождаться предупреждением: %+v", result.TextAutofix)
	}
}

func TestPipelineRejectedEditReturnsSourceWithoutAutofix(t *testing.T) {
	lm := &fakeLLM{replies: []string{analysisJSON, autofixCandidate, criticJSON("reject")}}
	result := run(t, lm, autofixSource, "edit", &autofixAnalyzer{})
	if result.Accepted || result.Text != autofixSource || result.TextAutofix != nil {
		t.Fatalf("отклонённая правка возвращает исходник без автозамены: %q %+v", result.Text, result.TextAutofix)
	}
}

// Запасной путь ревизии сверяет, что повторная проверка вернула ровно
// переданный черновик; автозамена английских названий не должна его ломать.
func TestRevisionFallbackKeepsPreviousDraftAfterAutofix(t *testing.T) {
	source := "Участие в турнире осуществляется бесплатно. Battlecry разыгрывайте рано."
	previous := "Участие в турнире бесплатное.\n\nBattlecry разыгрывайте рано."
	bad := previous + " Battlecry разыгрывайте рано."
	negative := criticJSON("repair", warning("repeat.local", "Убери повтор последнего предложения, сохрани две мысли и границу абзаца."))
	lm := &fakeLLM{replies: []string{analysisJSON, bad, negative, bad, negative, bad, negative, criticJSON("accept")}}
	r, err := New(lm, nil, "fake", &autofixAnalyzer{}).Run(context.Background(), autoRevisionRequest(t, source, previous, "edit"))
	if err != nil {
		t.Fatal(err)
	}
	if r.RevisionFallback == nil || !r.RevisionFallback.KeptPrevious {
		t.Fatalf("прежний черновик потерян из-за автозамены: %+v", r.RevisionFallback)
	}
	if want := strings.ReplaceAll(previous, "Battlecry", "Боевой клич"); r.Text != want || r.TextAutofix == nil || !r.TextAutofix.Applied {
		t.Fatalf("сохранённый черновик публикуется после автозамены: %q %+v", r.Text, r.TextAutofix)
	}
}
