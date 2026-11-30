package pipeline

import (
	"context"
	"strings"
	"testing"
)

// Форма утверждения из research/deep-research/scripts/editorial_handoff.py:
// meaning строкой, условия отдельными полями, закулисье в research_context.
func handoffShapedClaim() map[string]any {
	return map[string]any{
		"claim_id":      "c1",
		"meaning":       "Против агро Глиняного голема оставляют в стартовой руке",
		"action":        "оставлять Глиняного голема в стартовой руке",
		"condition":     "против агро-колод",
		"exception":     "если в руке уже два существа за 2 маны",
		"reason":        "голем держит стол до розыгрыша основных карт",
		"confidence":    "MEDIUM",
		"patch":         "36.4",
		"status":        "supported",
		"evidence_refs": []any{"e1", "e2"},
		"claim_kind":    "strategy",
		"research_context": map[string]any{
			"example":        "на втором ходу голем встречает первую атаку агро",
			"counterexample": []any{"против контроля голем лежит в руке до шестого хода", "Data Reaper: 1200 replays"},
			"tradeoff":       "ранний голем замедляет добор",
			"situation":      "стартовая рука против агро",
			"observation_scope": map[string]any{
				"sample_size": 184, "unit": "replays", "slice": "Diamond 4-1",
			},
			"challenging_evidence_ids": []any{"e3"},
			"counterevidence": []any{map[string]any{
				"evidence_id": "e3", "url": "https://hsguru.com/decks/123",
				"quote": "keep rate 41%", "source_context": map[string]any{"name": "HSGuru"},
			}},
			"replays": 184, "source": "HSReplay выборка",
		},
	}
}

// Основной путь /v1/editor/edit идёт через /v2/edit. Модель-автор (анализ,
// черновик, ремонт) видит смысловой контракт и границы совета, но не ссылки,
// площадки и размеры выборок. Проверка фактов (critic) сохраняет отдельный
// канал с evidence_refs и research_context: ей нужно сверять источники.
func TestV2DraftPromptCarriesConditionsWithoutSources(t *testing.T) {
	text := "Против агро Глиняного голема оставляйте в стартовой руке."
	lm := &fakeLLM{replies: []string{analysisJSON, "Глиняного голема против агро оставляйте в стартовой руке.", criticJSON("accept")}}
	_, err := New(lm, nil, "test", &scriptedAnalyzer{name: "python"}).Run(context.Background(), Request{
		Text: text, Mode: "edit", Game: "hearthstone", Profile: "constructed-guide",
		Claims: []map[string]any{handoffShapedClaim()},
	})
	if err != nil {
		t.Fatal(err)
	}
	authored, criticSeen := 0, false
	for i, messages := range lm.messages {
		system := messages[0].Content
		if lm.stages[i] == "critic" {
			criticSeen = true
			payload := messages[1].Content
			for _, want := range []string{"evidence_refs", "https://hsguru.com/decks/123", "research_context"} {
				if !strings.Contains(payload, want) {
					t.Fatalf("проверка фактов потеряла канал источников %q:\n%s", want, payload)
				}
			}
		}
		if lm.stages[i] == "rewrite" {
			authored++
			for _, want := range []string{
				"против агро-колод", "два существа за 2 маны", "голем держит стол",
				"на втором ходу голем встречает", "против контроля голем лежит", "ранний голем замедляет добор",
			} {
				if !strings.Contains(system, want) {
					t.Fatalf("в промпте черновика нет %q:\n%s", want, system)
				}
			}
		}
		for _, hidden := range []string{
			"hsguru.com", "HSGuru", "HSReplay", "Data Reaper", "1200 replays", "sample_size",
			"Diamond 4-1", "keep rate 41%", "counterevidence", "challenging_evidence_ids", "выборка", "evidence_refs",
		} {
			if strings.Contains(system, hidden) {
				t.Fatalf("закулисье %q попало в системный промпт этапа %s:\n%s", hidden, lm.stages[i], system)
			}
		}
	}
	if authored == 0 || !criticSeen {
		t.Fatalf("нет этапа черновика или проверки: %v", lm.stages)
	}
}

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
