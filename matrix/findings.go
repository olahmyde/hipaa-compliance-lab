package main

import (
	"bufio"
	"encoding/json"
	"os"
	"strings"
)

// Finding is one problem a scanner reported, in a shape both scanners share.
type Finding struct {
	Tool     string   // "nuclei" or "zap"
	Name     string   // what was found, e.g. "Missing Anti-clickjacking Header"
	Severity string   // info, low, medium, high or critical
	Location string   // the URL or host where it was found
	CWEs     []string // e.g. ["cwe-1021"]; most findings have zero or one
	Tags     []string // Nuclei tags, e.g. ["default-login", "openemr"]
}

// ---------- Nuclei ----------

// nucleiLine matches one line of Nuclei's JSONL output (one JSON object per line).
// The `json:"..."` text after each field tells Go which JSON key fills it.
// Only the keys we need are listed; Go ignores the rest.
type nucleiLine struct {
	TemplateID string `json:"template-id"`
	MatchedAt  string `json:"matched-at"`
	Info       struct {
		Name           string   `json:"name"`
		Severity       string   `json:"severity"`
		Tags           []string `json:"tags"`
		Classification struct {
			CWEIDs []string `json:"cwe-id"`
		} `json:"classification"`
	} `json:"info"`
}

// readNuclei reads a Nuclei -jsonl results file.
// It returns the findings and an error. Returning an error value (instead of crashing)
// is the normal Go way to report that something went wrong.
func readNuclei(path string) ([]Finding, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close() // "defer" runs this when the function returns, so the file always gets closed

	var findings []Finding
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 1024*1024), 10*1024*1024) // allow long lines (responses can be big)

	for scanner.Scan() { // one loop pass per line
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		var n nucleiLine
		if err := json.Unmarshal([]byte(line), &n); err != nil {
			continue // skip a line we can't read instead of failing the whole report
		}
		findings = append(findings, Finding{
			Tool:     "nuclei",
			Name:     n.Info.Name + " (" + n.TemplateID + ")",
			Severity: strings.ToLower(n.Info.Severity),
			Location: n.MatchedAt,
			CWEs:     lowerAll(n.Info.Classification.CWEIDs),
			Tags:     lowerAll(n.Info.Tags),
		})
	}
	return findings, scanner.Err()
}

// ---------- OWASP ZAP ----------

// zapReport matches ZAP's "traditional JSON" report (the -J option).
// ZAP stores numbers as text, e.g. "riskcode": "2", so these fields are strings.
type zapReport struct {
	Site []struct {
		Name   string `json:"@name"`
		Alerts []struct {
			Name     string `json:"alert"`
			RiskCode string `json:"riskcode"`
			CWEID    string `json:"cweid"`
		} `json:"alerts"`
	} `json:"site"`
}

// zapSeverity turns ZAP's risk code into the same words Nuclei uses.
var zapSeverity = map[string]string{"0": "info", "1": "low", "2": "medium", "3": "high"}

// readZAP reads a ZAP traditional JSON report.
func readZAP(path string) ([]Finding, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var report zapReport
	if err := json.Unmarshal(data, &report); err != nil {
		return nil, err
	}

	var findings []Finding
	for _, site := range report.Site { // "_" means "I don't need the index"
		for _, alert := range site.Alerts {
			f := Finding{
				Tool:     "zap",
				Name:     alert.Name,
				Severity: zapSeverity[alert.RiskCode],
				Location: site.Name,
			}
			if alert.CWEID != "" && alert.CWEID != "-1" && alert.CWEID != "0" { // ZAP uses -1 or 0 for "no CWE"
				f.CWEs = []string{"cwe-" + alert.CWEID}
			}
			findings = append(findings, f)
		}
	}
	return findings, nil
}

// ---------- Cloud checks (lab/cloud/check.sh) ----------

// cloudLine matches one line written by check.sh. Its fields already match Finding,
// so this reader is the simplest of the three: decode, lower-case, keep.
type cloudLine struct {
	Tool     string   `json:"tool"`
	Name     string   `json:"name"`
	Severity string   `json:"severity"`
	Location string   `json:"location"`
	Tags     []string `json:"tags"`
}

// readCloud reads the JSON Lines file written by lab/cloud/check.sh.
func readCloud(path string) ([]Finding, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()

	var findings []Finding
	scanner := bufio.NewScanner(file)
	for scanner.Scan() {
		var c cloudLine
		if err := json.Unmarshal(scanner.Bytes(), &c); err != nil {
			continue // skip blank or broken lines
		}
		findings = append(findings, Finding{
			Tool:     c.Tool,
			Name:     c.Name,
			Severity: strings.ToLower(c.Severity),
			Location: c.Location,
			Tags:     lowerAll(c.Tags),
		})
	}
	return findings, scanner.Err()
}

// lowerAll returns a copy of the list with every item in lower case, so "CWE-79" matches "cwe-79".
func lowerAll(items []string) []string {
	var out []string
	for _, item := range items {
		out = append(out, strings.ToLower(strings.TrimSpace(item)))
	}
	return out
}
