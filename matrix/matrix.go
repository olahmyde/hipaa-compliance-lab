package main

import (
	"encoding/csv"
	"html/template"
	"os"
	"strconv"
	"strings"
)

// Control is one HIPAA requirement, a row from controls.csv.
type Control struct {
	ID          string // e.g. "164.312(e)(1)"
	Requirement string // plain-English summary
	NIST        string // matching NIST CSF 2.0 categories
	Evidence    string // "automated" (a scanner can test it) or "manual" (a person has to check)
}

// Row is one line of the finished matrix: a control plus what we found for it.
type Row struct {
	Control
	Status   string    // Not met, No issues found, Needs manual review, or a manual status
	Severity string    // worst severity among the findings, "" if none
	Findings []Finding // everything mapped to this control
	Notes    string    // manual evidence, or why the status was chosen
}

// readCSV loads a CSV file and returns its rows without the header line.
func readCSV(path string) ([][]string, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()

	rows, err := csv.NewReader(file).ReadAll()
	if err != nil {
		return nil, err
	}
	if len(rows) == 0 {
		return nil, nil
	}
	return rows[1:], nil // rows[1:] means "everything from row 1 on", which skips the header (row 0)
}

// severityRank lets us compare severities: a bigger number is worse.
var severityRank = map[string]int{"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

// buildMatrix matches every finding to its HIPAA controls and decides each control's status.
//
//	controls: the rows of controls.csv
//	mapping:  "cwe-319" or "tag:default-login" -> list of control IDs
//	manual:   control ID -> [status, evidence] for things a person checked
func buildMatrix(controls []Control, mapping map[string][]string, manual map[string][2]string, findings []Finding) ([]Row, []Finding) {
	// Step 1: put each finding in a bucket for every control it maps to.
	byControl := map[string][]Finding{}
	var unmapped []Finding

	for _, f := range findings {
		matched := map[string]bool{} // which controls this finding already landed in, so we don't add it twice

		// Every CWE and every tag is a possible key into mapping.csv.
		var keys []string
		keys = append(keys, f.CWEs...) // the "..." spreads a list into separate items
		for _, tag := range f.Tags {
			keys = append(keys, "tag:"+tag)
		}

		for _, key := range keys {
			for _, controlID := range mapping[key] {
				if !matched[controlID] {
					byControl[controlID] = append(byControl[controlID], f)
					matched[controlID] = true
				}
			}
		}
		if len(matched) == 0 {
			unmapped = append(unmapped, f) // never drop a finding silently: report what didn't map
		}
	}

	// Step 2: decide a status for each control.
	var rows []Row
	for _, c := range controls {
		row := Row{Control: c, Findings: byControl[c.ID]}

		// Count only real problems. "info" findings are notes, not failures.
		problems := 0
		for _, f := range row.Findings {
			if severityRank[f.Severity] > 0 {
				problems++
			}
			if row.Severity == "" || severityRank[f.Severity] > severityRank[row.Severity] {
				row.Severity = f.Severity
			}
		}

		entry, hasManual := manual[c.ID] // the "comma ok" form: hasManual is false if the key isn't there
		switch {
		case problems > 0:
			row.Status = "Not met"
			row.Notes = "Scanner findings below"
		case hasManual:
			row.Status = entry[0]
			row.Notes = entry[1]
		case c.Evidence == "automated":
			// Careful wording: a clean scan is not proof of compliance, only that the scanners found nothing.
			row.Status = "No issues found"
			row.Notes = "Scanned; nothing above info severity"
		default:
			row.Status = "Needs manual review"
			row.Notes = "Scanners can't test this. Add evidence to manual.csv"
		}
		rows = append(rows, row)
	}
	return rows, unmapped
}

// writeCSV saves the matrix as a spreadsheet, one row per control.
func writeCSV(path string, rows []Row) error {
	file, err := os.Create(path)
	if err != nil {
		return err
	}
	defer file.Close()

	w := csv.NewWriter(file)
	w.Write([]string{"control", "requirement", "nist_csf", "evidence_type", "status", "worst_severity", "finding_count", "findings", "notes"})
	for _, r := range rows {
		var names []string
		for _, f := range r.Findings {
			names = append(names, f.Tool+": "+f.Name)
		}
		w.Write([]string{
			r.ID, r.Requirement, r.NIST, r.Evidence, r.Status, r.Severity,
			strconv.Itoa(len(r.Findings)), strings.Join(names, "; "), r.Notes,
		})
	}
	w.Flush() // the writer buffers rows in memory; Flush writes them to the file
	return w.Error()
}

// writeHTML saves the matrix as a web page.
// html/template escapes everything it inserts, which matters here: scanner findings
// contain text from the scanned websites, and that text could include <script> tags.
func writeHTML(path string, rows []Row, unmapped []Finding) error {
	page, err := template.ParseFiles("report.html")
	if err != nil {
		return err
	}
	file, err := os.Create(path)
	if err != nil {
		return err
	}
	defer file.Close()

	// The template can read anything in this struct, e.g. {{.Rows}}.
	data := struct {
		Rows     []Row
		Unmapped []Finding
		Counts   map[string]int
	}{rows, unmapped, countStatuses(rows)}
	return page.Execute(file, data)
}

func countStatuses(rows []Row) map[string]int {
	counts := map[string]int{}
	for _, r := range rows {
		counts[r.Status]++
	}
	return counts
}
