package main

// Run with: go test
// A test is a function named TestXxx that takes *testing.T. t.Errorf reports a failure.

import (
	"os"
	"strings"
	"testing"
)

func TestReaders(t *testing.T) {
	nuclei, err := readNuclei("testdata/nuclei-sample.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	if len(nuclei) != 4 { // 5 lines, but the broken one is skipped
		t.Errorf("nuclei findings = %d, want 4", len(nuclei))
	}
	if nuclei[2].CWEs[0] != "cwe-295" { // "CWE-295" in the file, lower-cased by the reader
		t.Errorf("CWE = %q, want cwe-295", nuclei[2].CWEs[0])
	}

	zap, err := readZAP("testdata/zap-sample.json")
	if err != nil {
		t.Fatal(err)
	}
	if len(zap) != 6 {
		t.Errorf("zap findings = %d, want 6", len(zap))
	}
	if zap[0].Severity != "medium" || zap[0].CWEs[0] != "cwe-1021" {
		t.Errorf("first ZAP finding = %+v, want medium with cwe-1021", zap[0])
	}
	if len(zap[3].CWEs) != 0 { // cweid "-1" means no CWE
		t.Errorf("cweid -1 should give no CWE, got %v", zap[3].CWEs)
	}
}

func TestBuildMatrix(t *testing.T) {
	controls, _ := loadControls("controls.csv")
	mapping, _ := loadMapping("mapping.csv")
	manual, _ := loadManual("manual.csv")
	nuclei, _ := readNuclei("testdata/nuclei-sample.jsonl")
	zap, _ := readZAP("testdata/zap-sample.json")

	rows, unmapped := buildMatrix(controls, mapping, manual, append(nuclei, zap...))

	// Turn the rows into control ID -> status so each check below is one line.
	status := map[string]string{}
	for _, r := range rows {
		status[r.ID] = r.Status
	}

	want := map[string]string{
		"164.312(a)(1)":        "Not met",              // default login + unauthenticated PACS
		"164.312(e)(1)":        "Not met",              // self-signed certificate
		"164.312(d)":           "Not met",              // cookie without HttpOnly
		"164.308(a)(1)(ii)(B)": "Not met",              // clickjacking, version leak, missing isolation
		"164.312(c)(1)":        "No issues found",      // automated, nothing mapped
		"164.310(a)(1)":        "Not applicable (lab)", // from manual.csv
		"164.312(b)":           "Needs manual review",  // manual, no evidence yet
	}
	for id, w := range want {
		if status[id] != w {
			t.Errorf("%s: status %q, want %q", id, status[id], w)
		}
	}

	// The tech-detect (info) and "Modern Web Application" (info, no CWE) findings map to nothing.
	if len(unmapped) != 3 {
		t.Errorf("unmapped = %d, want 3 (tech-detect, Modern Web Application, cacheable content)", len(unmapped))
	}
}

func TestHTMLEscapesScannerText(t *testing.T) {
	controls, _ := loadControls("controls.csv")
	zap, _ := readZAP("testdata/zap-sample.json")
	rows, unmapped := buildMatrix(controls, map[string][]string{}, nil, zap)

	out := t.TempDir() + "/matrix.html"
	if err := writeHTML(out, rows, unmapped); err != nil {
		t.Fatal(err)
	}
	page, _ := os.ReadFile(out)
	if strings.Contains(string(page), "<script>alert(1)</script>") {
		t.Error("scanner text reached the page unescaped: that's an XSS hole")
	}
}

func TestCloudFindings(t *testing.T) {
	cloud, err := readCloud("testdata/cloud-sample.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	if len(cloud) != 10 {
		t.Errorf("cloud findings = %d, want 10", len(cloud))
	}

	controls, _ := loadControls("controls.csv")
	mapping, _ := loadMapping("mapping.csv")
	rows, unmapped := buildMatrix(controls, mapping, nil, cloud)
	if len(unmapped) != 0 {
		t.Errorf("every cloud finding should map to a control, %d didn't: %v", len(unmapped), unmapped)
	}
	// The cloud checks turn three manual-only controls into ones with real evidence.
	for _, r := range rows {
		switch r.ID {
		case "164.308(a)(7)(ii)(A)", "164.312(a)(2)(iv)", "164.312(b)":
			if r.Status != "Not met" {
				t.Errorf("%s: status %q, want Not met from the cloud findings", r.ID, r.Status)
			}
		}
	}
}
