package analyzer

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

// Ответ /validate сайдкара: затвор заменил английское название и проверял
// уже заменённый текст (editorteam.text_gates, server.validate).
const validateWithAutofix = `{"accepted":true,"violations":[],"metrics":{},
"text_autofix":{"text":"Разыграйте Боевой клич.","replacements":[
{"from":"Battlecry","to":"Боевой клич","kind":"mechanic","count":1,"lines":[1]}]}}`

func TestValidateReadsTextAutofixAndRemembersCheckedText(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = w.Write([]byte(validateWithAutofix))
	}))
	defer srv.Close()

	v, err := New(srv.URL, time.Second).Validate(context.Background(), "Исходник.", "Разыграйте Battlecry.", "hearthstone", "constructed-guide")
	if err != nil {
		t.Fatal(err)
	}
	fix := v.TextAutofix
	if fix == nil || fix.Text != "Разыграйте Боевой клич." || len(fix.Replacements) != 1 {
		t.Fatalf("text_autofix не прочитан: %+v", fix)
	}
	if r := fix.Replacements[0]; r.From != "Battlecry" || r.To != "Боевой клич" || r.Count != 1 || len(r.Lines) != 1 {
		t.Fatalf("лог замен: %+v", r)
	}
	if fix.Checked != "Разыграйте Battlecry." {
		t.Fatalf("клиент должен запомнить текст, отправленный на проверку: %q", fix.Checked)
	}
	raw, _ := json.Marshal(fix)
	if strings.Contains(string(raw), "Разыграйте Battlecry.") {
		t.Fatalf("проверенный исходник не уходит в JSON ответа: %s", raw)
	}
}

func autofixFor(checked string) *TextAutofix {
	return &TextAutofix{
		Text:         "Разыграйте Боевой клич.",
		Replacements: []AutofixReplacement{{From: "Battlecry", To: "Боевой клич", Kind: "mechanic", Count: 1, Lines: []int{1}}},
		Checked:      checked,
	}
}

func TestApplyAutofixPublishesTheCheckedReplacement(t *testing.T) {
	text, report := ApplyAutofix("Разыграйте Battlecry.", autofixFor("Разыграйте Battlecry."))
	if text != "Разыграйте Боевой клич." {
		t.Fatalf("опубликован текст без замены: %q", text)
	}
	if report == nil || !report.Applied || report.Skipped != "" || len(report.Replacements) != 1 {
		t.Fatalf("лог замен для ответа: %+v", report)
	}
}

func TestApplyAutofixSkipsWhenTextChangedAfterCheck(t *testing.T) {
	for name, fix := range map[string]*TextAutofix{
		"другой текст":        autofixFor("Разыграйте Battlecry сразу."),
		"проверка неизвестна": autofixFor(""),
	} {
		text, report := ApplyAutofix("Разыграйте Battlecry.", fix)
		if text != "Разыграйте Battlecry." {
			t.Fatalf("%s: замена применена к непроверенному тексту: %q", name, text)
		}
		if report == nil || report.Applied || !strings.Contains(report.Skipped, "не применена") || len(report.Replacements) != 1 {
			t.Fatalf("%s: пропуск должен сопровождаться предупреждением и логом: %+v", name, report)
		}
	}
}

func TestApplyAutofixWithoutReplacementsKeepsText(t *testing.T) {
	for _, fix := range []*TextAutofix{nil, {Text: "x", Checked: "Текст."}} {
		text, report := ApplyAutofix("Текст.", fix)
		if text != "Текст." || report != nil {
			t.Fatalf("без замен нечего применять и не о чем сообщать: %q %+v", text, report)
		}
	}
}
