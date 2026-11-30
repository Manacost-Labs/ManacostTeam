package editor

import (
	"context"
	"strings"
	"testing"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
)

// Шлюз не извлекает утверждения из кандидата. Раньше он отдавал затвору
// claims_after = claims_before, и проверка дрейфа контракта сравнивала список
// сам с собой: кандидат, выбросивший условие, считался прошедшим её.
func assertClaimContractNotClaimed(t *testing.T, an *capturedAnalyzer, res *Result) {
	t.Helper()
	if len(an.validates) == 0 {
		t.Fatal("затвор не вызывался")
	}
	for _, payload := range an.validates {
		if before, _ := payload["claims_before"].([]any); len(before) != 1 {
			t.Fatalf("утверждения исходника должны дойти до затвора: %v", payload["claims_before"])
		}
		if after := payload["claims_after"]; after != nil {
			t.Fatalf("claims_before нельзя выдавать за снимок утверждений кандидата: %v", after)
		}
	}
	if res.ClaimContract != ClaimContractNotPerformed {
		t.Fatalf("ответ шлюза должен назвать контрактную проверку невыполненной: %q", res.ClaimContract)
	}
	if !strings.Contains(strings.Join(res.Caveats, " "), "контракт утверждений после правки не сверялся") {
		t.Fatalf("человеку нужно сказать, что условия утверждений не сверены: %v", res.Caveats)
	}
}

func TestEditCandidateDroppingConditionIsNotReportedAsContractChecked(t *testing.T) {
	an := &capturedAnalyzer{verdicts: []analyzer.Verdict{{Accepted: true}}}
	srv := an.server(t)
	defer srv.Close()
	// Кандидат выбросил условие «против агро».
	lm := fakeLLM(t, "Глиняного голема оставляйте в стартовой руке.")
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 3).Edit(context.Background(), Request{
		Text: "Против агро Глиняного голема оставляйте в стартовой руке.", Game: "hearthstone",
		Profile: "constructed-guide", Claims: []map[string]any{handoffClaim()},
	})
	if err != nil {
		t.Fatal(err)
	}
	assertClaimContractNotClaimed(t, an, res)
}

func TestRewriteCandidateDroppingConditionIsNotReportedAsContractChecked(t *testing.T) {
	an := &capturedAnalyzer{outlineOK: true, verdicts: []analyzer.Verdict{{Accepted: true}}}
	srv := an.server(t)
	defer srv.Close()
	lm, _ := countingLLM(t, outlineJSON, "## Муллиган\nГлиняного голема оставляйте в стартовой руке.")
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 3).Edit(context.Background(), Request{
		Text: "Против агро Глиняного голема оставляйте в стартовой руке.", Game: "hearthstone",
		Profile: "constructed-guide", Mode: DepthRewrite, Claims: []map[string]any{handoffClaim()},
	})
	if err != nil {
		t.Fatal(err)
	}
	assertClaimContractNotClaimed(t, an, res)
}

func TestNoClaimsMeansNoClaimContractCaveat(t *testing.T) {
	an := &capturedAnalyzer{verdicts: []analyzer.Verdict{{Accepted: true}}}
	srv := an.server(t)
	defer srv.Close()
	lm := fakeLLM(t, "Поправленный текст.")
	defer lm.Close()

	res, err := newService(t, srv.URL, lm.URL, 3).Edit(context.Background(),
		Request{Text: "Исходный текст.", Game: "hearthstone", Profile: "constructed-guide"})
	if err != nil {
		t.Fatal(err)
	}
	if res.ClaimContract != "" || strings.Contains(strings.Join(res.Caveats, " "), "контракт утверждений") {
		t.Fatalf("без утверждений нечего сверять и не о чем предупреждать: %q %v", res.ClaimContract, res.Caveats)
	}
}
