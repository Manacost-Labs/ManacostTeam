package editor

import "testing"

// Гейты латиницы и служебного языка — нарушения формы: их исправляет
// переплавка, они не говорят о порче фактов. Лучший вариант с такими
// нарушениями может вернуться после проверки фактов (T4.3).
func TestTextGateKindsAreFormViolations(t *testing.T) {
	for _, kind := range []string{"latin_in_body", "report_leak"} {
		if !formViolation(kind) {
			t.Fatalf("%s must be a form violation", kind)
		}
	}
	for _, kind := range []string{"negation_lost", "number_changed", "patch_changed", "unknown_kind"} {
		if formViolation(kind) {
			t.Fatalf("%s must stay factual", kind)
		}
	}
}
