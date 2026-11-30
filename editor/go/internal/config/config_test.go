package config

import (
	"strings"
	"testing"
)

func TestLoadAllowsOnlyRepositoryPromptVariants(t *testing.T) {
	for _, variant := range []string{"baseline", "candidate"} {
		t.Run(variant, func(t *testing.T) {
			t.Setenv("EDITOR_PROVIDER", "none")
			t.Setenv("EDITOR_PROMPT_VARIANT", variant)
			cfg, err := Load()
			if err != nil || cfg.PromptVariant != variant {
				t.Fatalf("variant=%q cfg=%+v err=%v", variant, cfg, err)
			}
		})
	}

	t.Setenv("EDITOR_PROVIDER", "none")
	t.Setenv("EDITOR_PROMPT_VARIANT", "ignore-rules")
	if _, err := Load(); err == nil {
		t.Fatal("arbitrary prompt variant must be rejected")
	}
}

func TestLoadStageTemperatures(t *testing.T) {
	t.Setenv("EDITOR_PROVIDER", "none")
	t.Setenv("EDITOR_TEMPERATURE_EDIT", "")
	t.Setenv("EDITOR_TEMPERATURE_REWRITE", "")
	cfg, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if cfg.TemperatureEdit != 0.2 || cfg.TemperatureRewrite != 0.7 {
		t.Fatalf("правка по умолчанию 0.2, переплавка 0.7: edit=%v rewrite=%v", cfg.TemperatureEdit, cfg.TemperatureRewrite)
	}
	redacted := cfg.Redacted()
	if redacted["temperature_edit"] != 0.2 || redacted["temperature_rewrite"] != 0.7 {
		t.Fatalf("/health должен показать температуры этапов: %v", redacted)
	}

	t.Setenv("EDITOR_TEMPERATURE_EDIT", "0")
	t.Setenv("EDITOR_TEMPERATURE_REWRITE", "0.9")
	cfg, err = Load()
	if err != nil || cfg.TemperatureEdit != 0 || cfg.TemperatureRewrite != 0.9 {
		t.Fatalf("явные значения из окружения: cfg=%+v err=%v", cfg, err)
	}

	for _, bad := range []string{"abc", "-0.1", "2.5", "NaN"} {
		t.Run(bad, func(t *testing.T) {
			t.Setenv("EDITOR_TEMPERATURE_REWRITE", bad)
			if _, err := Load(); err == nil || !strings.Contains(err.Error(), "EDITOR_TEMPERATURE_REWRITE") {
				t.Fatalf("неверная температура %q должна останавливать старт с понятной ошибкой: %v", bad, err)
			}
		})
	}
}
