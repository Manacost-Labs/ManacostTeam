package pipeline

import (
	"context"
	"testing"
)

// /v2/edit не извлекает утверждения из кандидата. Раньше постпроверка
// получала ClaimsAfter = ClaimsBefore, и дрейф контракта сравнивал список сам
// с собой: кандидат, выбросивший условие, считался прошедшим проверку.
func TestPipelineDoesNotPassSourceClaimsAsCandidateClaims(t *testing.T) {
	claims := []map[string]any{{
		"claim_id": "m1", "condition": "против агро",
		"meaning": map[string]any{"action": "KEEP", "card": "Глиняный голем", "context": "VS_AGGRO"},
	}}
	lm := &fakeLLM{replies: []string{analysisJSON, "Глиняного голема оставляйте в стартовой руке.", criticJSON("accept")}}
	check := &scriptedAnalyzer{name: "python"}
	result, err := New(lm, nil, "test", check).Run(context.Background(), Request{
		Text: "Против агро Глиняного голема оставляйте в стартовой руке.", Mode: "edit",
		Game: "hearthstone", Profile: "constructed-guide", Claims: claims,
	})
	if err != nil {
		t.Fatal(err)
	}
	post := 0
	for _, in := range check.inputs {
		if in.After == "" {
			continue
		}
		post++
		if len(in.ClaimsBefore) != 1 {
			t.Fatalf("утверждения исходника должны дойти до затвора: %v", in.ClaimsBefore)
		}
		if in.ClaimsAfter != nil {
			t.Fatalf("claims_before нельзя выдавать за снимок утверждений кандидата: %v", in.ClaimsAfter)
		}
	}
	if post == 0 {
		t.Fatal("постпроверка кандидата не вызывалась")
	}
	if result.ClaimContract != ClaimContractNotPerformed {
		t.Fatalf("ответ /v2/edit должен назвать контрактную проверку невыполненной: %q", result.ClaimContract)
	}
}

func TestPipelineWithoutClaimsHasNoClaimContract(t *testing.T) {
	lm := &fakeLLM{replies: []string{analysisJSON, "Поправленный текст.", criticJSON("accept")}}
	result := run(t, lm, "Исходный текст.", "edit", &scriptedAnalyzer{name: "python"})
	if result.ClaimContract != "" {
		t.Fatalf("без утверждений нечего сверять: %q", result.ClaimContract)
	}
}
