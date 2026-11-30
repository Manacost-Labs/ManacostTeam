package rules

import (
	"encoding/json"
	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
	"reflect"
	"strings"
	"testing"
)

func TestWoWTaskContextSeparatesGenreAndEditorialProfile(t *testing.T) {
	r := &analyzer.Rules{Game: "wow", Profile: "wow-guide", TaskContext: json.RawMessage(`{"profile":{"id":"manacost"}}`)}
	b := Build(r, "GUIDE", "обычная", "ru-RU", nil)
	if b.Genre != "wow-guide" || b.AuthorProfile != "manacost" {
		t.Fatalf("genre and editorial profile confused: %+v", b)
	}
	for _, term := range []string{"Темные дары", "Полях сражений", "названия карт", "deck codes"} {
		if strings.Contains(b.Prompt(), term) {
			t.Fatalf("Hearthstone terminology leaked into WoW: %s", term)
		}
	}
	legacy := Build(&analyzer.Rules{Game: "wow", Profile: "wow-guide"}, "GUIDE", "обычная", "ru-RU", nil)
	if legacy.AuthorProfile != "wow-guide" || !strings.Contains(legacy.Prompt(), "Темные дары") {
		t.Fatal("legacy rules changed without task_context")
	}
}

// Связь с источниками остаётся у проверки фактов (claimfilter.ForFactReview),
// а не в контексте модели-автора.
func TestAdviceConditionsSurvivePromptFilteringWithoutEvidence(t *testing.T) {
	claim := map[string]any{"claim_id": "CLM-1", "meaning": "совет", "action": "сохранить ресурс", "condition": "слабая позиция", "exception": "риск поражения", "reason": "ресурс нужен позже", "evidence_refs": []string{"SRC-1"}, "status": "supported_with_conditions", "source": "private-token"}
	b := Build(nil, "GUIDE", "обычная", "ru-RU", []map[string]any{claim})
	got := b.SourceClaims[0]
	for _, key := range []string{"action", "condition", "exception", "reason"} {
		if !reflect.DeepEqual(got[key], claim[key]) {
			t.Errorf("lost %s: %#v", key, got)
		}
	}
	for _, hidden := range []string{"private-token", "SRC-1", "evidence_refs", "supported_with_conditions"} {
		if strings.Contains(b.Prompt(), hidden) {
			t.Fatalf("backstage %q leaked into prompt", hidden)
		}
	}
}

func TestHouseStyleReachesBundleWithoutTaskContext(t *testing.T) {
	r := &analyzer.Rules{Game: "hearthstone", Profile: "game-guide", StyleRules: []string{"Диапазон через дефис", "Голос редакции"}}
	b := Build(r, "GUIDE", "переплавка", "ru-RU", nil)
	if !reflect.DeepEqual(b.StyleRules, r.StyleRules) || !strings.Contains(b.Prompt(), "Голос редакции") {
		t.Fatal("plain API lost house style", b.StyleRules)
	}
	b.StyleRules[0] = "changed"
	if r.StyleRules[0] != "Диапазон через дефис" {
		t.Fatal("bundle aliases source rules")
	}
}

func TestBuildIsCompactAndKeepsClaimContract(t *testing.T) {
	r := &analyzer.Rules{Game: "hearthstone", Profile: "analytics-article", Keep: []string{"винрейт"}, Replace: []map[string]string{{"from": "дека", "to": "колода"}}}
	b := Build(r, "GUIDE", "обычная", "ru-RU", []map[string]any{{"claim_id": "c1", "meaning": "fact", "source": "secret"}})
	if b.Task == "" || len(b.SourceClaims) != 1 || len(b.ProtectedEntities) == 0 {
		t.Fatalf("неполный bundle: %+v", b)
	}
	prompt := b.Prompt()
	if strings.Contains(prompt, "secret") {
		t.Fatalf("backstage-поле попало в prompt: %s", prompt)
	}
	if !strings.Contains(prompt, "винрейт") || !strings.Contains(prompt, "дека → колода") {
		t.Fatalf("термины потеряны: %s", prompt)
	}
}

func TestApplicableCorrectionsKeepScopeAndReasonInPrompt(t *testing.T) {
	r := &analyzer.Rules{Corrections: []map[string]string{
		{"was": "трекер", "became": "запись партий", "scope": "local", "enforcement": "advisory", "author": "manacost", "game": "hearthstone", "genre": "meta-report", "meaning": "статистика", "context": "не приложение", "reason": "локальное предпочтение"},
		{"was": "терм", "became": "термин", "scope": "language_norm", "enforcement": "required"},
	}}
	b := Build(r, "GUIDE", "обычная", "ru-RU", nil)
	var decoded map[string]any
	raw, err := json.Marshal(b)
	if err != nil || json.Unmarshal(raw, &decoded) != nil {
		t.Fatal("cannot serialize rule bundle")
	}
	items, ok := decoded["corrections"].([]any)
	if !ok || len(items) != 2 {
		t.Fatal("prompt lost the applicable correction policy")
	}
	for key, value := range r.Corrections[0] {
		if items[0].(map[string]any)[key] != value {
			t.Errorf("lost correction context %s", key)
		}
	}
	for _, term := range b.TerminologyRules {
		if strings.Contains(term, "трекер") {
			t.Fatal("advisory correction promoted to a terminology ban")
		}
	}
}
