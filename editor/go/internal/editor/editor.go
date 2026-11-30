// Package editor — цикл правки с затвором.
//
// Модель правит текст, анализаторы проверяют результат. Правка принимается,
// только если сохранила смысл и защищённые элементы. Ритм, сокращение и
// локальные сигналы голоса внутри рабочего диапазона требуют просмотра, но
// не подменяют редакторское решение. Не прошла — модель получает конкретную
// причину и пробует снова.
//
// Это и есть смысл сервиса. Без затвора он был бы прокси к провайдеру.
package editor

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"regexp"
	"strings"

	"github.com/Manacost-Labs/EditorTeam/go/internal/analyzer"
	"github.com/Manacost-Labs/EditorTeam/go/internal/editorialreview"
	"github.com/Manacost-Labs/EditorTeam/go/internal/llm"
	"github.com/Manacost-Labs/EditorTeam/go/internal/pipeline"
)

// Глубина правки. Первые три — правка авторского текста с исходником как
// образцом; «переплавка» — пересборка плохого текста, где исходник только
// источник фактов, а образец голоса — корпус автора.
var Depths = []string{"лёгкая", "обычная", "глубокая", "переплавка"}

const (
	DepthDefault = "обычная"
	DepthRewrite = "переплавка"
)

// ClaimContractNotPerformed — затвор не получил снимок утверждений кандидата
// и дрейф контракта (claim_contract_drift) не проверял.
const ClaimContractNotPerformed = "not_performed"

// NormalizeDepth принимает «Переплавка», «легкая:» или «ЛЁГКАЯ» и возвращает
// каноническое слово. Второе значение false — глубина неизвестна.
func NormalizeDepth(value string) (string, bool) {
	raw := strings.ToLower(strings.Trim(strings.TrimSpace(value), " \t:.—–-"))
	folded := strings.ReplaceAll(raw, "ё", "е")
	for _, depth := range Depths {
		if folded == strings.ReplaceAll(depth, "ё", "е") {
			return depth, true
		}
	}
	return "", false
}

type Request struct {
	Text              string                           `json:"text"`
	Game              string                           `json:"game"`
	Profile           string                           `json:"profile"`
	Mode              string                           `json:"mode"`           // лёгкая | обычная | глубокая | переплавка
	EditorialMode     string                           `json:"editorial_mode"` // GUIDE | ANALYSIS | REPORT
	EvidenceRequested bool                             `json:"evidence_requested"`
	Claims            []map[string]any                 `json:"claims,omitempty"`
	SourceSnapshots   []editorialreview.SourceSnapshot `json:"source_snapshots,omitempty"`
	CurrentPatch      string                           `json:"current_patch,omitempty"`
	CurrentMetaEpoch  string                           `json:"current_meta_epoch,omitempty"`
	DeclaredMissing   []string                         `json:"declared_missing,omitempty"` // разделы без материала в исходнике
	LLMContext        llm.RequestContext               `json:"-"`
}

type Attempt struct {
	N          int                  `json:"n"`
	Accepted   bool                 `json:"accepted"`
	Violations []analyzer.Violation `json:"violations,omitempty"`
	Warnings   []analyzer.Violation `json:"warnings,omitempty"`
}

type Change struct {
	Kind   string `json:"kind"` // changed | added | removed | moved | omitted
	Line   int    `json:"line"`
	Before string `json:"before,omitempty"`
	After  string `json:"after,omitempty"`
}

type Result struct {
	Text               string               `json:"text"`
	Accepted           bool                 `json:"accepted"`
	Attempts           []Attempt            `json:"attempts"`
	Changes            []Change             `json:"changes"`
	Preserved          []string             `json:"preserved"`
	Saved              bool                 `json:"saved"`
	SaveStatus         string               `json:"save_status"`
	Verdict            *analyzer.Verdict    `json:"verdict"`
	Report             *analyzer.Report     `json:"report"`
	Model              string               `json:"model"`
	Caveats            []string             `json:"caveats,omitempty"`
	SourceText         string               `json:"-"`
	GoogleDocumentID   string               `json:"-"`
	ReviewPath         string               `json:"review_path,omitempty"`
	ReviewScope        string               `json:"review_scope"`
	SourceVerification string               `json:"source_verification"`
	EditorialReview    *pipeline.EditReview `json:"editorial_review,omitempty"`
	// Сверка контракта утверждений (действие, условие, исключение) после
	// правки. Шлюз не извлекает утверждения из кандидата, поэтому при
	// переданных claims здесь честное not_performed, а не «пройдено».
	ClaimContract string `json:"claim_contract,omitempty"`
	// Автозамена английских названий затвором: text — уже заменённый
	// проверенный текст, здесь лог замен или причина пропуска.
	TextAutofix *analyzer.AutofixReport `json:"text_autofix,omitempty"`
	// Безопасная корректура из последней отклонённой попытки; Text остаётся исходником.
	ProofreadSalvage *pipeline.ProofreadSalvage `json:"proofread_salvage,omitempty"`

	// Переплавка: глубина, план и разделы, для которых в исходнике не было
	// материала, — они честно не написаны, а не выдуманы.
	Depth           string            `json:"depth,omitempty"`
	Outline         *analyzer.Outline `json:"outline,omitempty"`
	MissingSections []string          `json:"missing_sections,omitempty"`
	MissingTitles   []string          `json:"missing_titles,omitempty"`
	// Переплавка не прошла затвор, но лучший вариант не нарушил ни одной
	// фактической проверки: он возвращён вместо исходника с перечнем
	// нерешённых замечаний. Accepted при этом остаётся false.
	BestEffort *BestEffort `json:"best_effort,omitempty"`
}

type BestEffort struct {
	Attempt    int                  `json:"attempt"`
	Unresolved []analyzer.Violation `json:"unresolved"`
}

type Service struct {
	llm         llm.Completer
	an          *analyzer.Client
	maxAttempts int
	Reviewer    llm.Completer // Optional separate model; defaults to llm in a fresh context.
	// Rewriter пишет прозу переплавки (своя температура генерации); план и
	// чтение исходника остаются на llm. Не задан — переплавку пишет llm.
	Rewriter llm.Completer
}

func New(l llm.Completer, a *analyzer.Client, maxAttempts int) *Service {
	if maxAttempts < 1 {
		maxAttempts = 1
	}
	return &Service{llm: l, an: a, maxAttempts: maxAttempts}
}

// Edit прогоняет текст через цикл «правка → проверка → повтор».
func (s *Service) Edit(ctx context.Context, req Request) (*Result, error) {
	if err := editorialreview.ValidateSources(req.SourceSnapshots); err != nil {
		return nil, &pipeline.RequestError{Message: err.Error()}
	}
	if req.EditorialMode == "" {
		req.EditorialMode = "GUIDE"
	}
	if req.Mode == "" {
		req.Mode = DepthDefault
	}
	if canon, ok := NormalizeDepth(req.Mode); ok {
		req.Mode = canon
	}
	rulesText := ""
	if req.Mode == DepthRewrite && !isGoogleDocumentURL(req.Text) {
		rulesText = req.Text // для подбора образцов манеры по темам исходника
	}
	rules, err := s.an.RulesWithContext(ctx, req.Game, req.Profile,
		analyzer.RulesContext{Mode: req.EditorialMode, Depth: req.Mode, Text: rulesText})
	if err != nil {
		return nil, fmt.Errorf("правила: %w", err)
	}

	res := &Result{
		Model:              s.llm.Model(),
		Changes:            []Change{},
		Preserved:          []string{},
		Depth:              req.Mode,
		ReviewScope:        "not_performed",
		SourceVerification: "not_performed",
	}
	if prov, ok := rules.Norms["provisional"].(bool); ok && prov {
		res.Caveats = append(res.Caveats,
			"нормы для этой игры заимствованы: оценки голоса и ритма — ориентир, не эталон")
	}

	claims := safeClaims(req.Claims)
	if len(claims) > 0 {
		// Снимка утверждений кандидата нет: claims_after не передаётся, и
		// затвор не выдаёт сравнение claims_before с самим собой за проверку.
		res.ClaimContract = ClaimContractNotPerformed
		res.Caveats = append(res.Caveats,
			"контракт утверждений после правки не сверялся: шлюз не извлекает утверждения из текста модели — "+
				"действие, условие и исключение каждого утверждения проверьте вручную")
	}
	if req.Mode == DepthRewrite {
		return s.rewrite(ctx, req, rules, claims, res)
	}
	system := buildSystemPromptContext(rules, req.Mode, claims) + pipeline.SourceEditingInstruction
	if isGoogleDocumentURL(req.Text) && hasGoogleDocumentReadTool(req.LLMContext.Tools) {
		system += "\nИСТОЧНИК GOOGLE DOCS\n"
		system += "Ссылка в сообщении — это адрес исходного документа, а не текст для правки. "
		system += "Сначала вызови read_google_document по ID из ссылки. Затем верни весь текст документа целиком, "
		system += "без URL, служебного заголовка, каталога вкладок и пояснений. Не пересказывай и не сокращай документ.\n"
	}
	messages := []llm.Message{
		{Role: "system", Content: system},
		{Role: "user", Content: pipeline.EditSourcePayload(req.Text, req.SourceSnapshots)},
	}

	validationText := req.Text
	sourceLoaded := false
	googleURL := isGoogleDocumentURL(req.Text)
	for attempt := 1; attempt <= s.maxAttempts; attempt++ {
		out, err := s.complete(ctx, messages, req.LLMContext)
		if err != nil {
			return nil, fmt.Errorf("попытка %d: %w", attempt, err)
		}
		if out.SourceText != "" && !sourceLoaded && googleURL {
			validationText = out.SourceText
			sourceLoaded = true
			// Retries should repair the document prose, not ask the model to
			// fetch the URL again and risk another summary.
			messages[1].Content = pipeline.EditSourcePayload(validationText, req.SourceSnapshots)
		}
		if googleURL && !sourceLoaded {
			if attempt == s.maxAttempts {
				return nil, fmt.Errorf("не удалось получить содержимое Google Docs через выданный read-only grant")
			}
			messages = append(messages,
				llm.Message{Role: "assistant", Content: out.Text},
				llm.Message{Role: "user", Content: "Ссылка ведёт на Google Docs. Сначала обязательно вызови read_google_document, затем верни полный текст документа без служебной оболочки."},
			)
			continue
		}
		candidate := stripFence(out.Text)

		verdict, err := s.an.ValidateWithContext(ctx, validationText, candidate, req.Game, req.Profile,
			analyzer.ValidationContext{
				Mode: req.EditorialMode, EvidenceRequested: req.EvidenceRequested,
				ClaimsBefore: claims,
				CurrentPatch: req.CurrentPatch, CurrentMetaEpoch: req.CurrentMetaEpoch,
			})
		if err != nil {
			return nil, fmt.Errorf("проверка попытки %d: %w", attempt, err)
		}
		s.reviewFacts(ctx, validationText, candidate, claims, req, verdict, res)

		res.Attempts = append(res.Attempts, Attempt{
			N: attempt, Accepted: verdict.Accepted, Violations: verdict.Violations,
			Warnings: verdict.Warnings,
		})

		if verdict.Accepted {
			res.Text, res.Accepted, res.Verdict = publishChecked(res, candidate, verdict), true, verdict
			for _, warning := range verdict.Warnings {
				res.Caveats = append(res.Caveats, "нужна редакторская проверка: "+warning.Message)
			}
			break
		}

		if attempt == s.maxAttempts {
			// Отдаём исходник, а не последнюю неудачную правку: испорченный
			// текст хуже неправленого, и решать должен человек.
			res.Text, res.Accepted, res.Verdict = validationText, false, verdict
			res.Caveats = append(res.Caveats,
				"правка не прошла проверку за "+plural(s.maxAttempts)+
					" — возвращён исходный текст")
			if req.Mode != DepthRewrite {
				res.ProofreadSalvage = pipeline.SalvageProofreading(validationText, candidate, rules.Typography)
			}
			break
		}

		messages = append(messages,
			llm.Message{Role: "assistant", Content: candidate},
			llm.Message{Role: "user", Content: retryPrompt(verdict.Violations)},
		)
	}

	report, err := s.an.AnalyzeWithMode(ctx, res.Text, req.Game, req.Profile,
		req.EditorialMode, req.EvidenceRequested)
	if err == nil {
		res.Report = report
	}
	res.Changes = summarizeChanges(validationText, res.Text)
	if res.Accepted {
		res.Preserved = preservedSummary(rules)
		if googleURL && sourceLoaded {
			res.SaveStatus = "результат возвращён в чат; сохранение в Google Docs ещё не подтверждено"
			res.SourceText = validationText
			res.GoogleDocumentID, _ = GoogleDocumentID(req.Text)
		} else {
			res.SaveStatus = "результат возвращён в чат; исходный текст не перезаписывался"
		}
	} else {
		res.Preserved = []string{"исходный текст возвращён без изменений"}
		res.SaveStatus = "правка не сохранена: проверка не пройдена, возвращён исходный текст"
	}
	return res, nil
}

// publishChecked возвращает текст для публикации: кандидат с автозаменой
// затвора, если затвор проверял именно его (analyzer.ApplyAutofix). Лог замен
// уходит в res.TextAutofix, пропуск — ещё и в caveats; из verdict автозамена
// убирается, чтобы текст не дублировался в ответе.
func publishChecked(res *Result, candidate string, verdict *analyzer.Verdict) string {
	text, report := analyzer.ApplyAutofix(candidate, verdict.TextAutofix)
	verdict.TextAutofix = nil
	res.TextAutofix = report
	if report != nil && !report.Applied {
		res.Caveats = append(res.Caveats, report.Skipped)
	}
	return text
}

// reviewFacts запускает независимую проверку фактов для принятого затвором
// кандидата или при переданных источниках. Возвращает, была ли проверка.
func (s *Service) reviewFacts(ctx context.Context, source, candidate string, claims []map[string]any, req Request, verdict *analyzer.Verdict, res *Result) bool {
	if !verdict.Accepted && len(req.SourceSnapshots) == 0 {
		return false
	}
	s.runFactReview(ctx, source, candidate, claims, req, verdict, res)
	return true
}

func (s *Service) runFactReview(ctx context.Context, source, candidate string, claims []map[string]any, req Request, verdict *analyzer.Verdict, res *Result) {
	model := s.Reviewer
	if model == nil {
		model = s.llm
	}
	report, err := pipeline.ReviewEdit(ctx, model, source, candidate, claims, req.SourceSnapshots)
	res.EditorialReview = report
	if report != nil {
		res.ReviewScope, res.SourceVerification = report.ReviewScope, report.SourceVerification
	}
	if err == nil && report.PreservationSource(source) != source {
		var corrected *analyzer.Verdict
		corrected, err = s.an.ValidateWithContext(ctx, report.PreservationSource(source), candidate, req.Game, req.Profile,
			analyzer.ValidationContext{Mode: req.EditorialMode, Depth: res.Depth, DeclaredMissing: res.MissingSections,
				EvidenceRequested: req.EvidenceRequested, ClaimsBefore: claims,
				CurrentPatch: req.CurrentPatch, CurrentMetaEpoch: req.CurrentMetaEpoch})
		if err == nil {
			*verdict = *corrected
		}
	}
	if err != nil {
		verdict.Accepted = false
		verdict.Violations = append(verdict.Violations, analyzer.Violation{Kind: "factual_review_failed", Message: err.Error()})
	}
}

type completionResult struct {
	Text       string
	SourceText string
}

func (s *Service) complete(ctx context.Context, messages []llm.Message, request llm.RequestContext) (completionResult, error) {
	return completeWith(ctx, s.llm, messages, request)
}

func completeWith(ctx context.Context, model llm.Completer, messages []llm.Message, request llm.RequestContext) (completionResult, error) {
	if contextual, ok := model.(llm.ContextCompleter); ok {
		result, err := contextual.CompleteWithContext(ctx, messages, 0, request)
		return completionResult{Text: result.Text, SourceText: result.SourceText}, err
	}
	text, err := model.Complete(ctx, messages, 0)
	return completionResult{Text: text}, err
}

var googleDocumentURLPattern = regexp.MustCompile(`^/document/d/[A-Za-z0-9_-]+/edit/?$`)

func isGoogleDocumentURL(value string) bool {
	parsed, err := url.Parse(strings.TrimSpace(value))
	return err == nil && parsed.Scheme == "https" && parsed.Host == "docs.google.com" && googleDocumentURLPattern.MatchString(parsed.Path)
}

// GoogleDocumentURL reports whether a value is a canonical Google Docs
// editor URL. Query parameters are ignored for detection; the document id is
// still extracted by the connector, never fetched by this service.
func GoogleDocumentURL(value string) bool {
	return isGoogleDocumentURL(value)
}

// GoogleDocumentID extracts an id only from the same strict canonical URL accepted by the editor.
func GoogleDocumentID(value string) (string, bool) {
	parsed, err := url.Parse(strings.TrimSpace(value))
	if err != nil || parsed.Scheme != "https" || parsed.Host != "docs.google.com" || !googleDocumentURLPattern.MatchString(parsed.Path) {
		return "", false
	}
	parts := strings.Split(strings.Trim(parsed.Path, "/"), "/")
	if len(parts) != 4 || parts[0] != "document" || parts[1] != "d" || parts[3] != "edit" || parts[2] == "" {
		return "", false
	}
	return parts[2], true
}

func hasGoogleDocumentReadTool(tools []llm.Tool) bool {
	for _, tool := range tools {
		if tool.Name == "mcp__google-drive__read_google_document" {
			return true
		}
	}
	return false
}

func buildSystemPrompt(r *analyzer.Rules, mode string) string {
	return buildSystemPromptContext(r, mode, nil)
}

func buildSystemPromptContext(r *analyzer.Rules, mode string, claims []map[string]any) string {
	var b strings.Builder
	b.WriteString("Ты редактируешь русскоязычный текст по игре ")
	b.WriteString(r.Game)
	b.WriteString(". Верни ТОЛЬКО отредактированный текст, без пояснений и без разметки кода.\n\n")

	b.WriteString("ГЛАВНОЕ ПРАВИЛО\n")
	b.WriteString("Правка — не улучшение по умолчанию. Меняй только то, что нужно менять:\n")
	b.WriteString("ошибки, согласование, двусмысленность, слышимый повтор, тяжёлую конструкцию,\n")
	b.WriteString("слова из списка замен, абзац-полотно, сломанную логическую связку,\n")
	b.WriteString("пустую шаблонную рамку и разнобой одного термина.\n")
	b.WriteString("Всё остальное оставь как есть — в том числе то, что написал бы иначе.\n\n")

	b.WriteString("КАК ВЫБИРАТЬ ПРАВКУ\n")
	b.WriteString("Начинай с исходника: оставить → починить локально → пересобрать.\n")
	b.WriteString("Пересобирай только тогда, когда локальный ремонт не решает точную проблему читателя.\n")
	b.WriteString("Кандидат остаётся, если устраняет эту проблему, сохраняет смысл, конкретику и голос,\n")
	b.WriteString("не создаёт нового дефекта и тот же результат нельзя получить меньшим изменением.\n")
	b.WriteString("Если новая формулировка просто другая, верни исходную. Метрики — сигнал для проверки, не цель.\n\n")

	switch mode {
	case "лёгкая":
		b.WriteString("РЕЖИМ: лёгкая. Только ошибки. Ни одного стилистического изменения.\n\n")
	case "глубокая":
		b.WriteString("РЕЖИМ: глубокая. Можно менять порядок абзацев и заголовки.\n\n")
	default:
		b.WriteString("РЕЖИМ: обычная. Ошибки, тяжёлые конструкции, словарь, абзацы.\n\n")
	}

	writeProtected(&b, r, true)
	writeEditorialMode(&b, r)
	writeClaimContract(&b, claims)
	writeReplaceKeep(&b, r)
	writeCorrections(&b, r)
	writeTypography(&b, r)
	writeForbiddenPhrases(&b)
	b.WriteString(editorialreview.Prompt())
	b.WriteString("Сокращение больше 5% требует аудита каждого удаления, но не запрещает удалить точный повтор или пустую рамку.\n")
	b.WriteString("ФИНАЛЬНЫЙ ФОРМАТ: верни только готовый текст правки без JSON, отчёта, пояснений или служебных меток.\n")
	return b.String()
}

// writeCorrections — журнал правок автора: за что его редактора уже поправили.
// Это самый точный источник манеры: не норма корпуса, а прямое «так не пишу».
func writeCorrections(b *strings.Builder, r *analyzer.Rules) {
	if len(r.Corrections) == 0 {
		return
	}
	b.WriteString("ПРАВКИ АВТОРА (было → стало; так автор поправлял редактора раньше)\n")
	for _, c := range r.Corrections {
		line := "- " + c["was"] + " → " + c["became"]
		if why := c["reason"]; why != "" {
			line += " (" + why + ")"
		}
		b.WriteString(line + "\n")
	}
	b.WriteString("\n")
}

// Общие блоки промпта: их читают и правка, и переплавка, поэтому текст живёт
// в одном месте.

func writeProtected(b *strings.Builder, r *analyzer.Rules, authorVoice bool) {
	b.WriteString("НЕ ТРОГАЙ НИКОГДА\n")
	b.WriteString("- названия из игры, числа, проценты, характеристики, коды\n")
	b.WriteString("- факты, выводы и позицию автора\n")
	if authorVoice {
		b.WriteString("- разговорные вставки, шутки, обращения к читателю, скобки\n")
		b.WriteString("- «Но» и «Однако» в начале предложения — не склеивай с предыдущим\n")
		b.WriteString("- императив читателю («оставляйте», «держите») — не обезличивай\n")
		b.WriteString("- «хотя» и «зато» — это авторская оговорка, а не лишнее слово\n")
		b.WriteString("- неровный ритм: короткая фраза рядом с длинной остаётся как есть\n")
	}
	if len(r.Protected) > 0 {
		b.WriteString("- слова: " + strings.Join(r.Protected, ", ") + "\n")
	}
	b.WriteString("\n")
}

func writeEditorialMode(b *strings.Builder, r *analyzer.Rules) {
	editorialMode, _ := r.Editorial["mode"].(string)
	if editorialMode == "" {
		editorialMode = "GUIDE"
	}
	b.WriteString("РЕДАКЦИОННЫЙ РЕЖИМ: " + editorialMode + "\n")
	if editorialMode == "GUIDE" {
		b.WriteString("Evidence определяет ЧТО сказать, но в финальном гайде остаётся за кулисами.\n")
		b.WriteString("Не добавляй ссылки на реплеи, выборки, HSGuru, Reddit, сообщество или «анализ показывает».\n")
		b.WriteString("Давай читателю прямой игровой совет; полезные авторские числа не удаляй.\n")
	}
	b.WriteString("Style memory нужна только для голоса, ритма, терминов и структуры; старые советы не являются game knowledge.\n\n")
}

// Неизменяемые поля контракта в порядке, в котором их называет промпт.
var claimContractTerms = []struct{ key, label string }{
	{"meaning", "смысл (meaning; у объекта — каждое его поле)"},
	{"action", "действие (action)"},
	{"condition", "условие (condition)"},
	{"exception", "исключение (exception)"},
	{"reason", "причину (reason)"},
	{"confidence", "уверенность (confidence)"},
	{"patch", "патч (patch)"},
	{"meta_epoch", "период меты (meta_epoch)"},
}

// Материал исследования, который поясняет границы утверждения.
var claimContextTerms = []struct{ key, label string }{
	{"example", "пример (example)"},
	{"counterexample", "контрпример (counterexample)"},
	{"tradeoff", "цена решения (tradeoff)"},
}

func writeClaimContract(b *strings.Builder, claims []map[string]any) {
	if len(claims) == 0 {
		return
	}
	present := func(key string) bool {
		for _, claim := range claims {
			if _, ok := claim[key]; ok {
				return true
			}
		}
		return false
	}
	raw, _ := json.Marshal(claims)
	b.WriteString("GUIDE CLAIM CONTRACT (скрытая метаинформация, не цитировать):\n")
	b.Write(raw)
	fixed := []string{}
	for _, term := range claimContractTerms {
		if present(term.key) {
			fixed = append(fixed, term.label)
		}
	}
	b.WriteString("\nМожно менять форму, порядок слов и ритм.")
	if len(fixed) > 0 {
		b.WriteString(" Нельзя менять " + strings.Join(fixed, ", ") + ".")
	}
	if present("condition") || present("exception") {
		b.WriteString(" Условие и исключение не выбрасывай и не обобщай: без них совет становится неверным.")
	}
	notes := []string{}
	for _, term := range claimContextTerms {
		if present(term.key) {
			notes = append(notes, term.label)
		}
	}
	if len(notes) > 0 {
		b.WriteString("\nГраницы утверждения: " + strings.Join(notes, ", ") +
			". Они показывают, где совет верен и где нет; опирайся на них, чтобы не размыть совет, " +
			"но не переноси из них в текст карты и числа, которых нет в исходнике.")
	}
	b.WriteString("\n\n")
}

func writeReplaceKeep(b *strings.Builder, r *analyzer.Rules) {
	if len(r.Replace) > 0 {
		b.WriteString("ЗАМЕНЯЙ\n")
		for _, p := range r.Replace {
			b.WriteString("- " + p["from"] + " → " + p["to"] + "\n")
		}
		b.WriteString("\n")
	}
	if len(r.Keep) > 0 {
		b.WriteString("НЕ ЗАМЕНЯЙ, это авторские слова: ")
		b.WriteString(strings.Join(r.Keep, ", ") + "\n\n")
	}
}

func writeTypography(b *strings.Builder, r *analyzer.Rules) {
	b.WriteString("ОФОРМЛЕНИЕ\n")
	if yo, ok := r.Typography["yo"].(map[string]any); ok {
		if yo["decision"] == "remove" {
			b.WriteString("- букву ё не ставить: «ее», «еще», «все же». Исключение — официальные названия\n")
		}
	}
	if q, ok := r.Typography["quotes"].(map[string]any); ok {
		if q["decision"] == "straight" {
			b.WriteString("- кавычки прямые\n")
		}
	}
	b.WriteString("- названия в кавычки не берутся\n")
	b.WriteString("- архетипы и билды без дефиса, оба слова с заглавной\n\n")
}

func writeForbiddenPhrases(b *strings.Builder) {
	b.WriteString("ПРОВЕРЯЙ КОНТЕКСТНЫЕ РИСКИ\n")
	b.WriteString("Шаблонное вступление, рекламная рамка, повтор вывода или связка без новой информации требуют локальной проверки читательской пользы; отдельное слово или конструкция сами по себе не запрещены. Новые факты, числа и выводы без источника добавлять нельзя.\n")
}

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

func safeClaimText(value any) (string, bool) {
	text, ok := value.(string)
	text = strings.TrimSpace(text)
	if !ok || text == "" || backstagePattern.MatchString(text) {
		return "", false
	}
	return text, true
}

// safeClaimTexts принимает строку или список строк и оставляет только
// пункты без закулисья исследования.
func safeClaimTexts(value any) (any, bool) {
	if text, ok := safeClaimText(value); ok {
		return text, true
	}
	items, ok := value.([]any)
	if !ok {
		return nil, false
	}
	out := []any{}
	for _, item := range items {
		if text, ok := safeClaimText(item); ok {
			out = append(out, text)
		}
	}
	return out, len(out) > 0
}

// safeClaims не передаёт модели backstage sources и replay analytics.
// Она видит неизменяемый смысловой контракт (meaning строкой или объектом,
// действие, условие, исключение, причину) и из research_context — только
// пример, контрпример и цену решения.
func safeClaims(claims []map[string]any) []map[string]any {
	out := make([]map[string]any, 0, len(claims))
	for _, claim := range claims {
		clean := map[string]any{}
		for _, key := range []string{"claim_id", "meaning", "confidence", "patch", "meta_epoch"} {
			if value, ok := claim[key]; ok {
				clean[key] = value
			}
		}
		for _, key := range []string{"action", "condition", "exception", "reason"} {
			if text, ok := safeClaimText(claim[key]); ok && text != noReason {
				clean[key] = text
			}
		}
		if context, ok := claim["research_context"].(map[string]any); ok {
			for _, key := range []string{"example", "counterexample", "tradeoff"} {
				if value, ok := safeClaimTexts(context[key]); ok {
					clean[key] = value
				}
			}
		}
		out = append(out, clean)
	}
	return out
}

func retryPrompt(vs []analyzer.Violation) string {
	var b strings.Builder
	b.WriteString("Правка не принята. Проверка нашла:\n\n")
	for _, v := range vs {
		b.WriteString("- " + v.Message + "\n")
	}
	b.WriteString("\nВерни текст заново. Сохрани всё, что перечислено выше: ")
	b.WriteString("верни на место живые обороты и защищённые элементы, ")
	b.WriteString("не выравнивай длину предложений. ")
	b.WriteString("Исправь только настоящие ошибки. Только текст, без пояснений.")
	return b.String()
}

// plural склоняет «попытка» — сообщение читает человек.
func plural(n int) string {
	word := "попыток"
	switch {
	case n%10 == 1 && n%100 != 11:
		word = "попытку"
	case n%10 >= 2 && n%10 <= 4 && (n%100 < 12 || n%100 > 14):
		word = "попытки"
	}
	return fmt.Sprintf("%d %s", n, word)
}

// stripFence снимает обрамление ```…```, если модель его добавила.
func stripFence(s string) string {
	s = strings.TrimSpace(s)
	if !strings.HasPrefix(s, "```") {
		return s
	}
	if i := strings.Index(s, "\n"); i >= 0 {
		s = s[i+1:]
	}
	if i := strings.LastIndex(s, "```"); i >= 0 {
		s = s[:i]
	}
	return strings.TrimSpace(s)
}
