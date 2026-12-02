// Command matrix builds a HIPAA Security Rule compliance matrix from Nuclei and OWASP ZAP results.
//
//	go run . -nuclei ../reports/nuclei.jsonl -zap ../reports/zap-openemr.json -cloud ../reports/cloud.jsonl
//
// It writes ../reports/matrix.csv and ../reports/matrix.html.
package main

import (
	"flag"
	"fmt"
	"os"
)

func main() {
	// Command-line options. flag.String returns a pointer, so we read the value with *nucleiPath.
	nucleiPath := flag.String("nuclei", "", "Nuclei results file (-jsonl output)")
	zapPath := flag.String("zap", "", "ZAP traditional JSON report (-J output)")
	cloudPath := flag.String("cloud", "", "cloud findings from lab/cloud/check.sh")
	outDir := flag.String("out", "../reports", "folder to write matrix.csv and matrix.html into")
	flag.Parse()

	// 1. Load the three CSV files that describe the rules.
	controls, err := loadControls("controls.csv")
	check(err)
	mapping, err := loadMapping("mapping.csv")
	check(err)
	manual, err := loadManual("manual.csv")
	check(err)

	// 2. Load whatever scan results we were given.
	var findings []Finding
	if *nucleiPath != "" {
		f, err := readNuclei(*nucleiPath)
		check(err)
		fmt.Printf("Nuclei: %d findings\n", len(f))
		findings = append(findings, f...)
	}
	if *zapPath != "" {
		f, err := readZAP(*zapPath)
		check(err)
		fmt.Printf("ZAP:    %d findings\n", len(f))
		findings = append(findings, f...)
	}
	if *cloudPath != "" {
		f, err := readCloud(*cloudPath)
		check(err)
		fmt.Printf("Cloud:  %d findings\n", len(f))
		findings = append(findings, f...)
	}
	if len(findings) == 0 {
		fmt.Println("No scan results given. Use -nuclei, -zap and/or -cloud. Building a matrix from manual evidence only.")
	}

	// 3. Map findings to controls and write the reports.
	rows, unmapped := buildMatrix(controls, mapping, manual, findings)
	check(writeCSV(*outDir+"/matrix.csv", rows))
	check(writeHTML(*outDir+"/matrix.html", rows, unmapped))

	// 4. Print a short summary.
	for status, n := range countStatuses(rows) {
		fmt.Printf("  %-22s %d\n", status, n)
	}
	if len(unmapped) > 0 {
		fmt.Printf("  %d findings didn't match any control. They're listed in the report; consider adding rows to mapping.csv.\n", len(unmapped))
	}
	fmt.Println("Wrote", *outDir+"/matrix.csv", "and", *outDir+"/matrix.html")
}

// loadControls reads controls.csv into a list of Control.
func loadControls(path string) ([]Control, error) {
	rows, err := readCSV(path)
	if err != nil {
		return nil, err
	}
	var controls []Control
	for _, r := range rows {
		controls = append(controls, Control{ID: r[0], Requirement: r[1], NIST: r[2], Evidence: r[3]})
	}
	return controls, nil
}

// loadMapping reads mapping.csv into a map: key -> control IDs.
// One key can point at several controls, so the value is a list.
func loadMapping(path string) (map[string][]string, error) {
	rows, err := readCSV(path)
	if err != nil {
		return nil, err
	}
	mapping := map[string][]string{}
	for _, r := range rows {
		mapping[r[0]] = append(mapping[r[0]], r[1])
	}
	return mapping, nil
}

// loadManual reads manual.csv into a map: control ID -> [status, evidence].
func loadManual(path string) (map[string][2]string, error) {
	rows, err := readCSV(path)
	if err != nil {
		return nil, err
	}
	manual := map[string][2]string{}
	for _, r := range rows {
		manual[r[0]] = [2]string{r[1], r[2]}
	}
	return manual, nil
}

// check stops the program with a readable message if err is not nil.
// Fine for a small command-line tool; bigger programs return errors to the caller instead.
func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
