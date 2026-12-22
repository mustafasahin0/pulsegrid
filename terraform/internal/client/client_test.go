package client

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestGetMonitorSendsAPIKeyAndDecodes(t *testing.T) {
	var gotKey string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotKey = r.Header.Get("X-API-Key")
		if r.Header.Get("X-Org-Slug") != "" {
			t.Errorf("client must never send X-Org-Slug, got %q", r.Header.Get("X-Org-Slug"))
		}
		if r.URL.Path != "/api/v1/monitors/7" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"id":7,"name":"api","url":"https://example.com","method":"GET","interval_seconds":60,"timeout_ms":10000,"expected_status":200,"monitor_type":"http","dns_record_type":"A","regions":["us-east"],"failure_threshold":1,"tags":[],"is_active":true,"created_at":"2026-12-22T00:00:00Z"}`)
	}))
	defer srv.Close()

	m, err := New(srv.URL, "pg_test_key").GetMonitor(context.Background(), 7)
	if err != nil {
		t.Fatalf("GetMonitor: %v", err)
	}
	if gotKey != "pg_test_key" {
		t.Errorf("X-API-Key = %q, want pg_test_key", gotKey)
	}
	if m.ID != 7 || m.Name != "api" || m.IntervalSeconds != 60 {
		t.Errorf("decoded monitor = %+v", m)
	}
}

func TestGetMonitorNotFound(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNotFound)
		_, _ = io.WriteString(w, `{"detail":"not found"}`)
	}))
	defer srv.Close()

	if _, err := New(srv.URL, "k").GetMonitor(context.Background(), 42); !errors.Is(err, ErrNotFound) {
		t.Fatalf("err = %v, want ErrNotFound", err)
	}
}

func TestGetWebhookListAndFilterNotFound(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/webhooks" {
			t.Errorf("expected list path, got %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `[{"id":1,"url":"********","secret_hint":"ab***","is_active":true,"max_attempts":5,"created_at":"2026-12-22T00:00:00Z"}]`)
	}))
	defer srv.Close()

	if _, err := New(srv.URL, "k").GetWebhook(context.Background(), 99); !errors.Is(err, ErrNotFound) {
		t.Fatalf("err = %v, want ErrNotFound", err)
	}
}

func TestUpdateMonitorValidationError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPatch {
			t.Errorf("method = %s, want PATCH", r.Method)
		}
		w.WriteHeader(http.StatusUnprocessableEntity)
		_, _ = io.WriteString(w, `{"detail":"interval_seconds must be between 30 and 86400"}`)
	}))
	defer srv.Close()

	_, err := New(srv.URL, "k").UpdateMonitor(context.Background(), 7, map[string]any{"interval_seconds": 1})
	var apiErr *APIError
	if !errors.As(err, &apiErr) || !apiErr.IsValidation() {
		t.Fatalf("err = %v, want 422 APIError", err)
	}
	if apiErr.Detail != "interval_seconds must be between 30 and 86400" {
		t.Errorf("detail = %q", apiErr.Detail)
	}
}

func TestUpdateMonitorEncodesNullForClearableFields(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Fatalf("decode body: %v", err)
		}
		v, present := body["keyword"]
		if !present || v != nil {
			t.Errorf("keyword should be present and null, got %v (present=%v)", v, present)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"id":7,"name":"api","url":"https://example.com","method":"GET","interval_seconds":60,"timeout_ms":10000,"expected_status":200,"monitor_type":"http","dns_record_type":"A","regions":["us-east"],"failure_threshold":1,"tags":[],"is_active":true,"created_at":"2026-12-22T00:00:00Z"}`)
	}))
	defer srv.Close()

	if _, err := New(srv.URL, "k").UpdateMonitor(context.Background(), 7, map[string]any{"keyword": nil}); err != nil {
		t.Fatalf("UpdateMonitor: %v", err)
	}
}

func TestDeleteMonitorTolerates404(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNotFound)
	}))
	defer srv.Close()

	if err := New(srv.URL, "k").DeleteMonitor(context.Background(), 7); err != nil {
		t.Fatalf("DeleteMonitor on missing resource: %v", err)
	}
}

func TestCreateAlertChannelSendsConfigObject(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Fatalf("decode body: %v", err)
		}
		if body["type"] != "webhook" {
			t.Errorf("type = %v", body["type"])
		}
		cfg, ok := body["config"].(map[string]any)
		if !ok || cfg["webhook_url"] != "https://hooks.example.com/x" {
			t.Errorf("config = %v, want webhook_url object", body["config"])
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"id":3,"type":"webhook","config":{"webhook_url":"********"},"is_active":true,"created_at":"2026-12-22T00:00:00Z"}`)
	}))
	defer srv.Close()

	ch, err := New(srv.URL, "k").CreateAlertChannel(context.Background(), map[string]any{
		"type":   "webhook",
		"config": map[string]any{"webhook_url": "https://hooks.example.com/x"},
	})
	if err != nil {
		t.Fatalf("CreateAlertChannel: %v", err)
	}
	if ch.ID != 3 {
		t.Errorf("id = %d", ch.ID)
	}
}

func TestAuthErrorClassification(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusForbidden)
		_, _ = io.WriteString(w, `{"detail":"write scope required"}`)
	}))
	defer srv.Close()

	_, err := New(srv.URL, "k").GetOrg(context.Background())
	var apiErr *APIError
	if !errors.As(err, &apiErr) || !apiErr.IsAuth() {
		t.Fatalf("err = %v, want auth APIError", err)
	}
}
