"""Batch dashboard and chart data CSV generator."""
from __future__ import annotations
import csv
from collections import Counter, defaultdict
from pathlib import Path

def generate_chart_csvs(results, output_dir):
    """Generate chart data CSVs from batch results."""
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = [r for r in results if r["status"] == "completed"]
    
    # risk_level_distribution.csv
    lvls = Counter(r.get("risk_level", "") for r in completed)
    with open(output_dir / "risk_level_distribution.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["risk_level", "count"])
        for l, c in sorted(lvls.items()): w.writerow([l, c])
    
    # detector_frequency.csv
    dets = Counter()
    for r in completed:
        dets[r.get("top_detector", "")] += 1
    with open(output_dir / "detector_frequency.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["detector", "papers_flagged"])
        for d, c in dets.most_common(): w.writerow([d, c])
    
    # confidence_distribution.csv
    with open(output_dir / "confidence_distribution.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "high", "medium", "low"])
        for r in sorted(completed, key=lambda x: -x["high_confidence_count"]):
            w.writerow([r["paper_id"], r["high_confidence_count"], r["medium_confidence_count"], r["low_confidence_count"]])
    
    # top_20_papers_by_score.csv
    with open(output_dir / "top_20_papers_by_score.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rank", "paper_id", "total_score", "risk_level", "total_flags"])
        for i, r in enumerate(sorted(completed, key=lambda x: -x["total_score"])[:20], 1):
            w.writerow([i, r["paper_id"], r["total_score"], r["risk_level"], r["total_flags"]])
    
    # top_20_papers_by_p1_count.csv
    with open(output_dir / "top_20_papers_by_p1_count.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rank", "paper_id", "high_confidence", "medium_confidence", "total_score"])
        for i, r in enumerate(sorted(completed, key=lambda x: -x["high_confidence_count"])[:20], 1):
            w.writerow([i, r["paper_id"], r["high_confidence_count"], r["medium_confidence_count"], r["total_score"]])
    
    # manual_review_priority_distribution.csv
    with open(output_dir / "manual_review_priority_distribution.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "p1_count", "p2_count", "p3_count"])
        for r in sorted(completed, key=lambda x: -(x["high_confidence_count"] + x["medium_confidence_count"])):
            w.writerow([r["paper_id"], r["high_confidence_count"], r["medium_confidence_count"], r["low_confidence_count"]])

def generate_batch_dashboard(results, output_dir, batch_id="batch"):
    generated = generate_chart_csvs(results, output_dir)
    completed = [r for r in results if r["status"] == "completed"]
    failed = [r for r in results if r["status"] == "failed"]
    skipped = [r for r in results if r["status"] == "skipped"]
    
    lvls = Counter(r.get("risk_level", "") for r in completed)
    top_p1 = sorted(completed, key=lambda x: -x["high_confidence_count"])[:10]
    top_score = sorted(completed, key=lambda x: -x["total_score"])[:10]
    dets = Counter(r.get("top_detector", "") for r in completed)
    
    h = []
    h.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    h.append("<title>Batch Dashboard - " + batch_id + "</title>")
    h.append("<style>body{font-family:sans-serif;max-width:1200px;margin:2rem auto;padding:1rem}")
    h.append("h1{border-bottom:3px solid #333}.summary{display:flex;flex-wrap:wrap;gap:1rem;margin:1.5rem 0}")
    h.append(".box{background:#f5f5f5;padding:1rem;border-radius:8px;flex:1;min-width:100px}")
    h.append(".box h3{margin:0;font-size:0.85rem;color:#555}.box .val{font-size:1.6rem;font-weight:bold}")
    h.append("table{width:100%;border-collapse:collapse;margin:1rem 0}")
    h.append("th,td{text-align:left;padding:0.5rem;border-bottom:1px solid #ddd;font-size:0.9rem}")
    h.append("th{background:#f0f0f0}tr:hover{background:#fafafa}")
    h.append(".disclaimer{background:#fff3e0;border-left:4px solid #ff9800;padding:1rem;margin:2rem 0;border-radius:4px}")
    h.append(".severity-high{background:#ffebee}.severity-medium{background:#fff3e0}")
    h.append("a{color:#1565c0;text-decoration:none}a:hover{text-decoration:underline}")
    h.append("</style></head><body>")
    
    h.append("<h1>Batch Dashboard: " + batch_id + "</h1>")
    h.append("<div class='summary'>")
    h.append("<div class='box'><h3>Total</h3><div class='val'>" + len(results) + "</div></div>")
    h.append("<div class='box'><h3>Completed</h3><div class='val'>" + len(completed) + "</div></div>")
    h.append("<div class='box'><h3>Failed</h3><div class='val'>" + len(failed) + "</div></div>")
    h.append("<div class='box'><h3>Skipped</h3><div class='val'>" + len(skipped) + "</div></div>")
    h.append("</div>")
    
    h.append("<h2>Risk Level Distribution</h2><table><tr><th>Level</th><th>Count</th></tr>")
    for l, c in sorted(lvls.items()): h.append("<tr><td>" + l + "</td><td>" + str(c) + "</td></tr>")
    h.append("</table>")
    
    h.append("<h2>Top Detectors Fired</h2><table><tr><th>Detector</th><th>Papers</th></tr>")
    for d, c in dets.most_common(10): h.append("<tr><td>" + d + "</td><td>" + str(c) + "</td></tr>")
    h.append("</table>")
    
    h.append("<h2>Top Papers by P1 Count</h2><table><tr><th>Rank</th><th>Paper</th><th>P1</th><th>Score</th></tr>")
    for i, r in enumerate(top_p1, 1): h.append("<tr class='severity-high'><td>" + str(i) + "</td><td>" + r["paper_id"] + "</td><td>" + str(r["high_confidence_count"]) + "</td><td>" + str(r["total_score"]) + "</td></tr>")
    h.append("</table>")
    
    h.append("<h2>Downloadable CSVs</h2><ul>")
    for fn in ["risk_level_distribution.csv","detector_frequency.csv","confidence_distribution.csv","top_20_papers_by_score.csv","top_20_papers_by_p1_count.csv","manual_review_priority_distribution.csv"]:
        fp = output_dir / fn
        if fp.exists(): h.append("<li><a href='" + fn + "'>" + fn + "</a></li>")
    h.append("</ul>")
    
    h.append("<div class='disclaimer'><strong>Important:</strong> Statistical anomalies do not prove misconduct. This dashboard is for initial screening and human review priority sorting.</div>")
    h.append("</body></html>")
    
    html_path = output_dir / "batch_dashboard.html"
    with open(html_path, "w", encoding="utf-8-sig") as fp: fp.write("\n".join(h))
    print("  Dashboard: " + str(html_path))

