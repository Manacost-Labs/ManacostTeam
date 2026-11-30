// Package claimfilter решает, какие поля утверждений research видит модель.
//
// Два канала. Модель-автор (анализ, черновик, ремонт в шлюзе /v1 и в /v2)
// получает ForPrompt: смысловой контракт и границы совета без закулисья
// исследования. Проверка фактов (critic /v2) получает ForFactReview: ей нужны
// evidence_refs и research_context, чтобы сверять утверждения с источниками.
package claimfilter

import (
	"regexp"
	"strings"
)

// noReason — заглушка research для утверждения без причины
// (claim_semantics.NO_REASON); причиной для модели она не является.
const noReason = "в источниках не найдено"

// Закулисье исследования: ссылки, площадки и размеры выборок. Текстовое поле,
// где оно встречается, модели не передаётся целиком — обрывок фразы без
// источника исказил бы утверждение сильнее, чем его отсутствие.
var backstagePattern = regexp.MustCompile(`(?i)https?://|www\.|\b[a-z0-9-]+\.(?:com|net|org|gg|io|tv|ru|cn|kr|jp)\b|` +
	`hsguru|hsreplay|hearthpwn|top ?decks|d0nkey|firestone|vicious ?syndicate|data ?reaper|tempo ?storm|metastats|` +
	`reddit|youtube|twitch|twitter|bilibili|\bnga\b|реддит|ютуб|твич|` +
	`replays?|репле[йяюеи]|выборк|sample`)

func safeText(value any) (string, bool) {
	text, ok := value.(string)
	text = strings.TrimSpace(text)
	if !ok || text == "" || backstagePattern.MatchString(text) {
		return "", false
	}
	return text, true
}

// safeTexts принимает строку или список строк и оставляет только
// пункты без закулисья исследования.
func safeTexts(value any) (any, bool) {
	if text, ok := safeText(value); ok {
		return text, true
	}
	items, ok := value.([]any)
	if !ok {
		return nil, false
	}
	out := []any{}
	for _, item := range items {
		if text, ok := safeText(item); ok {
			out = append(out, text)
		}
	}
	return out, len(out) > 0
}

// ForPrompt не передаёт модели-автору backstage sources и replay analytics.
// Она видит неизменяемый смысловой контракт (meaning строкой или объектом,
// действие, условие, исключение, причину) и из research_context — только
// пример, контрпример и цену решения.
func ForPrompt(claims []map[string]any) []map[string]any {
	out := make([]map[string]any, 0, len(claims))
	for _, claim := range claims {
		clean := map[string]any{}
		for _, key := range []string{"claim_id", "meaning", "confidence", "patch", "meta_epoch"} {
			if value, ok := claim[key]; ok {
				clean[key] = value
			}
		}
		for _, key := range []string{"action", "condition", "exception", "reason"} {
			if text, ok := safeText(claim[key]); ok && text != noReason {
				clean[key] = text
			}
		}
		if context, ok := claim["research_context"].(map[string]any); ok {
			for _, key := range []string{"example", "counterexample", "tradeoff"} {
				if value, ok := safeTexts(context[key]); ok {
					clean[key] = value
				}
			}
		}
		out = append(out, clean)
	}
	return out
}

// ForFactReview — канал проверки фактов: связь с источниками
// (evidence_refs, status, research_context) и всё, что видит автор, чтобы
// подтвердить его причины и примеры. Прочие поля вызывающего не передаются.
func ForFactReview(claims []map[string]any) []map[string]any {
	out := make([]map[string]any, 0, len(claims))
	for _, claim := range claims {
		clean := map[string]any{}
		for _, key := range []string{"claim_id", "meaning", "action", "condition", "exception", "reason", "confidence", "patch", "meta_epoch", "evidence_refs", "status", "research_context"} {
			if value, ok := claim[key]; ok {
				clean[key] = value
			}
		}
		out = append(out, clean)
	}
	return out
}
