package claimfilter

import (
	"reflect"
	"testing"
)

func TestFactReviewKeepsEvidenceAndDropsPrivateFields(t *testing.T) {
	context := map[string]any{"example": "пример", "counterevidence": []any{map[string]any{"url": "https://hsguru.com/decks/1"}}}
	claim := map[string]any{"claim_id": "c1", "meaning": "совет", "condition": "против агро", "reason": "держит стол",
		"evidence_refs": []any{"e1"}, "status": "supported", "research_context": context, "source": "private-token"}
	got := ForFactReview([]map[string]any{claim})[0]
	for _, key := range []string{"condition", "reason", "evidence_refs", "status", "research_context"} {
		if !reflect.DeepEqual(got[key], claim[key]) {
			t.Errorf("проверка фактов потеряла %s: %#v", key, got)
		}
	}
	if _, ok := got["source"]; ok {
		t.Fatal("приватное поле вызывающего попало в канал проверки")
	}
	prompt := ForPrompt([]map[string]any{claim})[0]
	for _, key := range []string{"evidence_refs", "status", "research_context", "source"} {
		if _, ok := prompt[key]; ok {
			t.Errorf("%s попало в промпт автора: %#v", key, prompt)
		}
	}
	if prompt["example"] != "пример" || prompt["reason"] != "держит стол" {
		t.Fatalf("автор потерял границы совета: %#v", prompt)
	}
}
