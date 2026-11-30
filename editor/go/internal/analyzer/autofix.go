package analyzer

// TextAutofix — автозамена затвора /validate (editorteam.text_gates):
// однозначные английские названия карт, ключевые слова и типы существ
// заменены на русские до проверки, и затвор проверял уже заменённый текст.
// Шорткоды, ссылки, URL, код и коды колод сайдкар не трогает.
type TextAutofix struct {
	Text         string               `json:"text"`
	Replacements []AutofixReplacement `json:"replacements"`
	// Checked — текст, который шлюз отправил на проверку как after. Его
	// заполняет клиент; в JSON он не уходит.
	Checked string `json:"-"`
}

type AutofixReplacement struct {
	From  string `json:"from"`
	To    string `json:"to"`
	Kind  string `json:"kind,omitempty"`
	Count int    `json:"count"`
	Lines []int  `json:"lines,omitempty"`
}

// AutofixReport — что шлюз сделал с автозаменой затвора; уходит в ответ.
type AutofixReport struct {
	Applied      bool                 `json:"applied"`
	Replacements []AutofixReplacement `json:"replacements"`
	Skipped      string               `json:"skipped,omitempty"`
}

// AutofixSkipped — предупреждение, когда публикуемый текст не тот, что проверял затвор.
const AutofixSkipped = "автозамена английских названий не применена: публикуемый текст не совпадает с проверенным затвором"

// ApplyAutofix возвращает текст для публикации. Замена применяется, только
// если публикуется ровно тот текст, который затвор проверял: иначе текст
// остаётся как есть, а отчёт объясняет пропуск. Без замен отчёта нет.
func ApplyAutofix(published string, fix *TextAutofix) (string, *AutofixReport) {
	if fix == nil || len(fix.Replacements) == 0 || fix.Text == "" {
		return published, nil
	}
	report := &AutofixReport{Replacements: fix.Replacements}
	if fix.Checked == "" || fix.Checked != published {
		report.Skipped = AutofixSkipped
		return published, report
	}
	report.Applied = true
	return fix.Text, report
}
