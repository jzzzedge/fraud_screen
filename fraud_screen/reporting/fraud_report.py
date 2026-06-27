"""
Aggressive fraud screening report generator for research integrity.
Generates Chinese-language reports with cautious numerical anomaly screening terminology.
"""

from __future__ import annotations

import csv
import json
import math
import re
from datetime import date
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from fraud_screen.models.schemas import AnomalyFlag, RiskReport
from fraud_screen import __version__ as FRAUD_SCREEN_VERSION

# Detection type mapping to direct Chinese fraud language
FRAUD_TYPE_MAP = {
    "detect_constant_offsets": ("constant_offset", "数据平移异常，建议人工复核"),
    "detect_constant_ratios": ("constant_ratio", "数据比例关系异常，建议人工复核"),
    "detect_near_perfect_linear_relationship": ("near_perfect_linear", "完美线性关系，建议人工复核"),
    "detect_exact_duplicate_vectors": ("exact_duplicate", "重复数据模式，建议人工复核"),
    "detect_rounded_duplicate_vectors": ("rounded_duplicate", "四舍五入重复模式，建议人工复核"),
    "detect_similar_zscore_patterns": ("similar_zscore", "数据模板相似模式，建议人工复核"),
    "check_sem_sd_n": ("sem_sd_n_inconsistent", "统计量不一致（SEM/SD/n），建议人工复核"),
    "check_terminal_digit_uniformity": ("terminal_digit_anomaly", "数字分布异常，建议人工复核"),
    "check_digit_preference": ("digit_preference", "数字分布异常，建议人工复核"),
    "check_benford_first_digit": ("benford_anomaly", "数据分布异常，建议人工复核"),
    "check_repeated_error_values": ("repeated_error", "误差线重复模式，建议人工复核"),
    "check_impossible_or_suspicious_sem": ("sem_impossible", "统计量异常（SEM异常值），建议人工复核"),
    "detect_overly_smooth_monotonic_trend": ("too_smooth", "过度平滑趋势，建议人工复核"),
    "detect_low_residual_variance": ("low_residual", "过度平滑趋势，建议人工复核"),
    "cross_file_similarity": ("cross_file_duplicate", "跨文件数据相似模式，建议人工复核"),
}

FRAUD_PRIORITY = [
    "exact_duplicate", "constant_offset", "constant_ratio", "rounded_duplicate",
    "sem_sd_n_inconsistent", "similar_zscore", "repeated_error",
    "terminal_digit_anomaly", "too_smooth",
]


def classify_report_level(flags: list) -> tuple[str, str, str]:
    """Classify the overall report level based on all flags.

    Returns (classification, label, message) where classification is one of:
    - "no_flags"
    - "only_weak_low_priority"
    - "has_medium_priority"
    - "has_high_priority"
    """
    if not flags:
        return (
            "no_flags",
            "未发现明显数值异常",
            "本次筛查未发现当前检测器覆盖范围内的明显数值异常。该结果不代表数据不存在问题，"
            "也不能证明数据真实性。部分问题可能涉及图像处理、流式门控、原始仪器文件、"
            "实验记录完整性或不可复现性，超出当前数值筛查范围。"
        )

    has_high = False
    has_medium = False
    all_weak = True

    for flag in flags:
        if isinstance(flag, AnomalyFlag):
            conf_level, _ = classify_confidence(flag)
            if conf_level == "high":
                has_high = True
                all_weak = False
            elif conf_level == "medium":
                has_medium = True
                all_weak = False
            elif conf_level != "low":
                all_weak = False
        else:
            ev = flag.get("evidence", {}) or {}
            evidence_strength = ev.get("evidence_strength", "")
            severity = flag.get("severity", "")
            priority = ev.get("priority", "") or flag.get("priority", "")
            is_weak = (
                evidence_strength == "weak"
                or severity == "low"
                or priority in ("P3", "P4")
            )
            if severity in ("high", "critical"):
                has_high = True
                all_weak = False
            elif severity == "medium" and not is_weak:
                has_medium = True
                all_weak = False
            elif not is_weak:
                all_weak = False

    if has_high:
        return (
            "has_high_priority",
            "高优先级复核",
            "本次筛查发现一个或多个高优先级数值异常模式。"
            "建议优先核对原始实验记录、仪器导出文件、图像原始文件、"
            "source data 与论文图表的一致性。"
        )
    if has_medium:
        return (
            "has_medium_priority",
            "中等优先级复核",
            "本次筛查发现一个或多个中优先级数值异常模式。"
            "建议人工核对相关 sheet、相邻列、重复实验组和统计汇总方式。"
        )
    if all_weak:
        return (
            "only_weak_low_priority",
            "低风险 / 背景观察",
            "本次筛查仅发现低优先级背景观察信号。"
            "此类结果通常不能单独说明数据存在问题，建议结合其他证据判断。"
            "除非与重复数据、固定比例、固定差值、SEM/SD/n 不一致等更强异常共同出现，"
            "否则不建议作为重点问题处理。"
        )

    return (
        "no_flags",
        "未发现明显数值异常",
        "本次筛查未发现当前检测器覆盖范围内的明显数值异常。"
    )




def classify_confidence(flag: AnomalyFlag) -> tuple[str, str]:
    """Classify an anomaly flag by confidence level.
    
    Returns (confidence_level, confidence_label) where confidence_level is
    "high", "medium", or "low".
    """
    risk = flag.risk_points
    detector = flag.detector
    ev = flag.evidence if isinstance(flag.evidence, dict) else {}
    
    # High confidence conditions
    if detector == "detect_exact_duplicate_vectors":
        n = ev.get("n_points", 0)
        if n >= 4:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "detect_rounded_duplicate_vectors":
        n = ev.get("n_points", 0)
        if n >= 5:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "detect_constant_offsets":
        n = ev.get("n_points", 0)
        sd = ev.get("offset_sd", 1.0)
        if n >= 5 and sd < 1e-4:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "detect_constant_ratios":
        n = ev.get("n_points", 0)
        sd = ev.get("ratio_sd", 1.0)
        if n >= 5 and sd < 1e-4:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "check_sem_sd_n":
        re = ev.get("relative_error", 0)
        if re > 0.1:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "cross_file_similarity":
        corr = ev.get("correlation", 0)
        if corr > 0.999:
            return ("high", "高优先级数值异常")
        n = ev.get("n_points", 0)
        if n >= 5 and corr > 0.995:
            return ("medium", "中优先级数值异常")
        return ("low", "低优先级可复核异常")
    
    if detector in ("check_terminal_digit_uniformity", "check_digit_preference"):
        return ("low", "低优先级背景观察信号")
    
    if detector in ("detect_overly_smooth_monotonic_trend", "detect_low_residual_variance"):
        return ("low", "低优先级背景观察信号")
    
    if detector == "detect_near_perfect_linear_relationship":
        r2 = ev.get("r2", 0)
        if r2 >= 0.999:
            return ("high", "高优先级数值异常")
        return ("medium", "中优先级数值异常")
    
    if detector == "detect_similar_zscore_patterns":
        corr = ev.get("correlation", 0)
        n = ev.get("n_points", 0)
        if n >= 5 and corr > 0.995:
            return ("medium", "中优先级数值异常")
        return ("low", "低优先级可复核异常")
    
    # Default based on risk points
    if risk >= 30:
        return ("medium", "中优先级数值异常")
    if risk >= 15:
        return ("low", "低优先级可复核异常")
    return ("low", "低优先级可复核异常")


def get_fraud_type(detector: str) -> tuple[str, str]:
    """Get (fraud_type_key, fraud_type_label_cn) for a detector."""
    return FRAUD_TYPE_MAP.get(detector, ("unknown", "\u672a\u77e5\u5f02\u5e38"))


def generate_all_reports(
    flags: list[AnomalyFlag],
    records: list,
    all_extractions: list[dict],
    inventory: list[dict],
    paper_id: str,
    output_dir: Path,
    current_run=None,
    inventory_summary: dict | None = None,
) -> dict:
    """Generate all fraud screening reports.
    
    Returns a dict with summary statistics.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Classify all flags
    classified = []
    for flag in flags:
        conf_level, conf_label = classify_confidence(flag)
        fraud_key, fraud_label = get_fraud_type(flag.detector)
        classified.append({
            "flag": flag,
            "confidence_level": conf_level,
            "confidence_label": conf_label,
            "fraud_type_key": fraud_key,
            "fraud_type_label": fraud_label,
        })
    
    # Count by confidence
    high_count = sum(1 for c in classified if c["confidence_level"] == "high")
    medium_count = sum(1 for c in classified if c["confidence_level"] == "medium")
    low_count = sum(1 for c in classified if c["confidence_level"] == "low")
    
    # Count unique figures/sheets
    figures = set()
    panels = set()
    sheets = set()
    files = set()
    for c in classified:
        f = c["flag"]
        if f.figure_id:
            figures.add(f.figure_id)
        if f.panel_id:
            panels.add(f.panel_id)
    for ext in all_extractions:
        sn = ext.get("sheet_name", "")
        if sn: sheets.add(sn)
        fn = ext.get("file_name", "")
        if fn: files.add(fn)
    
    # Count vectors (groups of similar data)
    vector_ids = set()
    for c in classified:
        ev = c["flag"].evidence if isinstance(c["flag"].evidence, dict) else {}
        for key in ("vector_a_id", "vector_b_id", "group_a", "group_b"):
            v = ev.get(key, "")
            if v: vector_ids.add(v)
    
    # V1.1.15: compute report-level classification
    rl_classification, rl_label, rl_message = classify_report_level(flags)
    summary = {
        "high_confidence_count": high_count,
        "medium_confidence_count": medium_count,
        "low_confidence_count": low_count,
        "total_numerical_anomalies": high_count + medium_count,
        "total_flagged_items": len(classified),
        "involved_figures": len(figures),
        "involved_panels": len(panels),
        "involved_sheets": len(sheets),
        "involved_files": len(files),
        "anomaly_vectors": len(vector_ids),
        "report_level_classification": rl_classification,
        "report_level_label": rl_label,
        "report_level_message": rl_message,
        "inventory_summary": inventory_summary or {},
    }
    
    # 1. Generate suspected fabrication inventory
    _write_inventory_csv(summary, classified, output_dir, paper_id)
    
    # 2. Generate details CSV
    _write_details_csv(classified, records, output_dir, paper_id)
    
    # 3. Generate high-risk locations CSV
    _write_high_risk_csv(classified, output_dir, paper_id)
    
    # 4. Generate updated HTML report
    _write_fraud_html(summary, classified, figures, sheets, output_dir, paper_id, current_run, inventory_summary=inventory_summary)
    
    # 5. Generate report metadata CSV
    _write_report_metadata_csv(output_dir, paper_id, current_run, report_level_info=(rl_classification, rl_label, rl_message), inventory_summary=inventory_summary)
    
    return summary


def _write_inventory_csv(summary: dict, classified: list, output_dir: Path, paper_id: str):
    """Write the suspected fabrication inventory CSV."""
    path = output_dir / f"{paper_id}_suspected_fabricated_data_inventory.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["\u6307\u6807", "\u503c"])
        w.writerow(["数值异常数据点总数", summary["total_numerical_anomalies"]])
        w.writerow(["高优先级数值异常\u9879\u76ee\u6570", summary["high_confidence_count"]])
        w.writerow(["中优先级数值异常\u9879\u76ee\u6570", summary["medium_confidence_count"]])
        w.writerow(["低优先级可复核异常\u6570", summary["low_confidence_count"]])
        w.writerow(["数值异常数据向量组数", summary["anomaly_vectors"]])
        w.writerow(["\u6d89\u53ca\u7684 figure \u6570", summary["involved_figures"]])
        w.writerow(["\u6d89\u53ca\u7684 panel \u6570", summary["involved_panels"]])
        w.writerow(["\u6d89\u53ca\u7684 Excel sheet \u6570", summary["involved_sheets"]])
        w.writerow(["\u6d89\u53ca\u7684\u6587\u4ef6\u6570", summary["involved_files"]])
    print(f"  数值异常统计表: {path}")


def _write_details_csv(classified: list, records: list, output_dir: Path, paper_id: str):
    """Write detailed CSV of each suspected fabrication instance."""
    path = output_dir / f"{paper_id}_anomaly_data_details.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        fn = ["anomaly_item_id", "confidence_level", "anomaly_pattern_type",
              "raw_file_name", "sheet_name", "cell_address", "cell_range",
              "figure_id", "panel_id", "group", "x_label",
              "row_index", "column_name", "observed_value", "compared_value",
              "deviation", "detector", "reason_for_anomaly_flag",
              "evidence_summary", "suggested_manual_check"]
        w = csv.DictWriter(f, fieldnames=fn)
        w.writeheader()
        
        for idx, c in enumerate(classified, 1):
            flag = c["flag"]
            ev = flag.evidence if isinstance(flag.evidence, dict) else {}
            fraud_key, fraud_label = c["fraud_type_key"], c["fraud_type_label"]
            
            reason = _generate_reason(flag, fraud_label, ev)
            
            w.writerow({
                "anomaly_item_id": f"AN-{idx:04d}",
                "confidence_level": c["confidence_label"],
                "anomaly_pattern_type": fraud_label,
                "raw_file_name": "",
                "sheet_name": "",
                "cell_address": "",
                "cell_range": "",
                "figure_id": flag.figure_id,
                "panel_id": flag.panel_id or "",
                "group": str(ev.get("group", ev.get("group_a", ""))),
                "x_label": str(ev.get("x_label", "")),
                "row_index": "",
                "column_name": "",
                "observed_value": str(ev.get("mean_offset", ev.get("mean_ratio", ev.get("correlation", "")))),
                "compared_value": "",
                "deviation": str(ev.get("offset_sd", ev.get("ratio_sd", ""))),
                "detector": flag.detector,
                "reason_for_anomaly_flag": reason,
                "evidence_summary": str(ev)[:200],
                "suggested_manual_check": flag.recommendation,
            })
    print(f"  数值异常明细表: {path}")


def _write_high_risk_csv(classified: list, output_dir: Path, paper_id: str):
    """Write high-risk locations CSV sorted by priority."""
    path = output_dir / f"{paper_id}_priority_review_locations.csv"
    
    # Sort by priority and risk score
    def sort_key(c):
        fd = c["fraud_type_key"]
        priority = FRAUD_PRIORITY.index(fd) if fd in FRAUD_PRIORITY else 99
        return (priority, -c["flag"].risk_points)
    
    sorted_c = sorted(classified, key=sort_key)
    
    with open(path, "w", newline="", encoding="utf-8") as f:
        fn = ["review_priority_rank", "risk_score", "confidence_level", "raw_file_name",
              "sheet_name", "figure_id", "panel_id", "exact_location",
              "anomaly_pattern_type", "anomaly_pattern_summary", "suggested_review_action"]
        w = csv.DictWriter(f, fieldnames=fn)
        w.writeheader()
        
        for rank, c in enumerate(sorted_c, 1):
            flag = c["flag"]
            ev = flag.evidence if isinstance(flag.evidence, dict) else {}
            fraud_label = c["fraud_type_label"]
            
            anomaly_pattern_summary = _generate_anomaly_pattern_summary(flag, fraud_label)
            
            w.writerow({
                "review_priority_rank": rank,
                "risk_score": flag.risk_points,
                "confidence_level": c["confidence_label"],
                "raw_file_name": "",
                "sheet_name": "",
                "figure_id": flag.figure_id,
                "panel_id": flag.panel_id or "",
                "exact_location": f"{flag.figure_id}",
                "anomaly_pattern_type": fraud_label,
                "anomaly_pattern_summary": anomaly_pattern_summary,
                "suggested_review_action": flag.recommendation,
            })
    print(f"  优先复核位置清单: {path}")


def _generate_reason(flag: AnomalyFlag, fraud_label: str, ev: dict) -> str:
    """Generate cautious Chinese explanation for a flagged numerical pattern."""
    detector = flag.detector
    if detector == "detect_exact_duplicate_vectors":
        return f"该数据存在完全重复序列模式：{ev.get('n_points', 0)} 个数据点完全相同，建议核对这些组是否应为独立测量。"
    if detector == "detect_rounded_duplicate_vectors":
        return f"该数据存在四舍五入后重复模式：保留 {ev.get('decimals', 3)} 位小数后完全相同，建议核对是否由同一数据列派生或复制。"
    if detector == "detect_constant_offsets":
        mo = ev.get("mean_offset", 0)
        sd = ev.get("offset_sd", 0)
        return f"该数据存在固定差值关系：两组数据几乎始终相差 {mo:.4f}（差值标准差 {sd:.6f}），建议核对是否为合理换算、归一化或派生列。"
    if detector == "detect_constant_ratios":
        mr = ev.get("mean_ratio", 0)
        sd = ev.get("ratio_sd", 0)
        return f"该数据存在固定比例关系：两组数据几乎始终为固定倍数 {mr:.4f}（比例标准差 {sd:.6f}），建议核对是否为合理换算、归一化或派生列。"
    if detector == "check_sem_sd_n":
        re_val = ev.get("relative_error", 0)
        return f"该统计量存在 SEM/SD/n 数学关系不一致：SEM=SD/√n 与报告值不符，相对误差 {re_val:.4f}，建议核对统计计算过程和原始数据。"
    if detector == "detect_similar_zscore_patterns":
        corr = ev.get("correlation", 0)
        return f"该数据存在标准化形状高度相似模式：z-score 标准化后相关性 {corr:.4f}，建议核对不同组之间是否存在合理的共同来源或派生关系。"
    if detector == "cross_file_similarity":
        corr = ev.get("correlation", 0)
        return f"跨文件数据存在高度相似序列：不同图表或文件之间出现高度相似的数据模式（r={corr:.4f}），建议核对 source data 版本和图表对应关系。"
    if detector in ("check_terminal_digit_uniformity", "check_digit_preference"):
        return "该数据存在数字尾数分布异常：末位数字分布与均匀分布存在偏离。该信号属于弱证据，建议作为背景观察。"
    if detector == "detect_overly_smooth_monotonic_trend":
        r2 = ev.get("r2_poly", ev.get("r2", 0))
        return f"该趋势存在过度平滑模式：拟合 R²={r2:.4f}，残差较小，建议结合实验设计和理论曲线判断是否合理。"
    return flag.description[:100]


def _generate_anomaly_pattern_summary(flag: AnomalyFlag, fraud_label: str) -> str:
    """Generate short Chinese reason for the high-risk list."""
    detector = flag.detector
    if detector == "detect_exact_duplicate_vectors":
        return "\u5b8c\u5168\u76f8\u540c\u6570\u636e\u5e8f\u5217\u5728\u591a\u4e2a\u4f4d\u7f6e\u91cd\u590d\u51fa\u73b0"
    if detector == "detect_rounded_duplicate_vectors":
        return "\u56db\u820d\u4e94\u5165\u540e\u6570\u636e\u5b8c\u5168\u91cd\u590d"
    if detector == "detect_constant_offsets":
        return "两组数据存在固定差值"
    if detector == "detect_constant_ratios":
        return "两组数据存在固定比例"
    if detector == "check_sem_sd_n":
        return "SEM, SD, n \u6570\u5b66\u5173\u7cfb\u4e0d\u6210\u7acb"
    if detector == "detect_similar_zscore_patterns":
        return "\u4e0d\u540c\u6570\u636e\u7ec4\u6807\u51c6\u5316\u540e\u5f62\u72b6\u9ad8\u5ea6\u76f8\u4f3c"
    if detector == "cross_file_similarity":
        return "\u8de8\u6587\u4ef6/\u56fe\u8868\u6570\u636e\u9ad8\u5ea6\u76f8\u4f3c"
    if "terminal_digit" in detector or "digit" in detector:
        return "\u672b\u4f4d\u6570\u5b57\u5f02\u5e38\u96c6\u4e2d"
    if "smooth" in detector or "trend" in detector:
        return "\u6570\u636e\u8d8b\u52bf\u8fc7\u4e8e\u5b8c\u7f8e\u5e73\u6ed1"
    return fraud_label


def _write_fraud_html(summary: dict, classified: list, figures: set, sheets: set, output_dir: Path, paper_id: str, current_run=None, inventory_summary=None):
    """Write updated HTML report with direct Chinese language."""
    h = []
    display_title = current_run.display_title if current_run and current_run.display_title else paper_id
    run_type = getattr(current_run, 'run_type', 'standard') if current_run else 'standard'
    session_id = getattr(current_run, 'session_id', '') if current_run else ''
    input_fingerprint = getattr(current_run, 'input_fingerprint', '') if current_run else ''
    _run_labels = {"user_upload": "用户上传", "built_in_demo": "内置示例"}
    run_type_label = _run_labels.get(run_type, run_type)
    report_generated_date = getattr(current_run, 'report_generated_date', '') if current_run else date.today().strftime('%Y-%m-%d')
    h.append("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='UTF-8'>")
    h.append(f"<title>fraud_screen Numerical Anomaly Screening Report</title>")
    h.append("<style>")
    h.append("body{font-family:sans-serif;max-width:1200px;margin:2rem auto;padding:1rem;color:#222}")
    h.append("h1{color:#b71c1c;border-bottom:3px solid #b71c1c;padding-bottom:0.5rem}")
    h.append("h2{color:#c62828}.summary{display:flex;flex-wrap:wrap;gap:1rem;margin:1.5rem 0}")
    h.append(".box{background:#f5f5f5;padding:1rem;border-radius:8px;flex:1;min-width:150px}")
    h.append(".box h3{margin:0 0 0.3rem;font-size:0.9rem;color:#555}")
    h.append(".box .val{font-size:1.8rem;font-weight:bold}")
    h.append("table{width:100%;border-collapse:collapse;margin:1rem 0}")
    h.append("th,td{text-align:left;padding:0.5rem;border-bottom:1px solid #ddd;font-size:0.85rem}")
    h.append("th{background:#f0f0f0}")
    h.append("tr:hover{background:#fafafa}")
    h.append(".severity-high{background:#ffebee}.severity-critical{background:#ffcdd2}")
    h.append(".severity-medium{background:#fff3e0}.severity-low{background:#f1f8e9}")
    h.append(".disclaimer{background:#fff3e0;border-left:4px solid #e65100;padding:1rem;margin:2rem 0;border-radius:4px}")
    h.append("footer{margin:2rem 0;font-size:0.8rem;color:#999}")
    h.append(".high-risk{background:#ffebee;font-weight:bold}.med-risk{background:#fff8e1}")
    h.append(".risk-0{color:#2e7d32}.risk-1{color:#f57f17}.risk-2{color:#e65100}.risk-3{color:#c62828}.risk-4{color:#b71c1c}")
    h.append(".important-disclaimer{background:#fff3e0;border-left:4px solid #e65100;padding:1rem;margin:1.5rem 0;border-radius:4px;font-size:0.9rem}.no-anomaly-note{background:#e3f2fd;border-left:4px solid #1565c0;padding:1rem;margin:1.5rem 0;border-radius:4px;font-size:0.9rem}.review-guidance{background:#f5f5f5;border:1px solid #ddd;padding:1rem 1.5rem;margin:1.5rem 0;border-radius:4px}.review-guidance ul{padding-left:1.5rem}.review-guidance li{margin:0.5rem 0}.weak-evidence-note{background:#f3e5f5;border-left:4px solid #9c27b0;padding:1rem;margin:1.5rem 0;border-radius:4px;font-size:0.9rem}")
    h.append("</style></head><body>")
    
    # Title
    h.append(f"<h1>⚖️ fraud_screen Numerical Anomaly Screening Report</h1>")
    h.append(f"<p><strong>论文/文件标题：</strong>{display_title}</p>")
    h.append(f"<p><strong>检查编号：</strong>{paper_id}</p>")
    if current_run:
        uploaded_names = ", ".join(getattr(current_run, "uploaded_file_names", []) or [])
        uploaded_sizes = getattr(current_run, "uploaded_file_sizes", []) or []
        h.append(f"<p><strong>运行类型：</strong>{run_type_label}</p>")
        h.append(f"<p><strong>上传文件：</strong>{uploaded_names}</p>")
        h.append(f"<p><strong>文件大小：</strong>{uploaded_sizes}</p>")
        h.append(f"<p><strong>输入指纹：</strong>{input_fingerprint}</p>")
        h.append(f"<p><strong>Session ID：</strong>{session_id}</p>")
    h.append(f"<p><strong>报告生成日期：</strong>{report_generated_date}</p>")
    
    # V1.1.16: data reading overview section
    # V1.1.20: Run Traceability Info section
    h.append("<h2>运行可追溯信息</h2>")
    h.append("<div style='background:#f5f5f5;padding:1rem;border-radius:4px;margin:1rem 0;font-size:0.9rem;'>")
    fs_version = getattr(current_run, "fraud_screen_version", "") if current_run else ""
    if not fs_version:
        fs_version = FRAUD_SCREEN_VERSION
    h.append(f"<p><strong>fraud_screen 版本：</strong>{fs_version}</p>")
    inp_fp = getattr(current_run, "input_fingerprint", "") if current_run else ""
    h.append(f"<p><strong>input fingerprint：</strong>{inp_fp or '(not available)'}</p>")
    cpath = getattr(current_run, "config_path", "") if current_run else ""
    h.append(f"<p><strong>config path：</strong>{cpath or '(not set)'}</p>")
    chash = getattr(current_run, "config_hash", "") if current_run else ""
    h.append(f"<p><strong>config hash：</strong>{chash or '(not available)'}</p>")
    am = getattr(current_run, "aggressive_mode", False) if current_run else False
    h.append(f"<p><strong>aggressive mode：</strong>{'true' if am else 'false'}</p>")
    grr = getattr(current_run, "generate_reviewer_report", True) if current_run else True
    h.append(f"<p><strong>generate reviewer report：</strong>{'true' if grr else 'false'}</p>")
    tft = getattr(current_run, "target_figures_text", "") if current_run else ""
    h.append(f"<p><strong>target figures：</strong>{tft or '(none)'}</p>")
    dch = getattr(current_run, "detector_config_hash", "") if current_run else ""
    h.append(f"<p><strong>detector config hash：</strong>{dch or '(not available)'}</p>")
    dr = getattr(current_run, "deterministic_run", True) if current_run else True
    h.append(f"<p><strong>deterministic run：</strong>{'true' if dr else 'false'}</p>")
    h.append("<p style='color:#666;font-size:0.85rem;margin-top:0.5rem;'>")
    h.append("该信息用于解释不同版本或不同参数设置下结果可能出现差异。不同 fraud_screen 版本、不同配置或不同运行参数可能导致检测结果变化。")
    h.append("</p>")
    h.append("</div>")
    inv_sum = summary.get("inventory_summary", {}) or {}
    if inv_sum.get("total_files", 0) > 0 or inv_sum.get("total_sheets", 0) > 0:
        h.append("<h2>数据读取概况</h2>")
        h.append("<div class='summary'>")
        h.append(f"<div class='box'><h3>上传文件数</h3><div class='val' style='color:#1565c0'>{inv_sum.get('total_files', 0)}</div></div>")
        h.append(f"<div class='box'><h3>工作表总数</h3><div class='val' style='color:#1565c0'>{inv_sum.get('total_sheets', 0)}</div></div>")
        h.append(f"<div class='box'><h3>成功处理</h3><div class='val' style='color:#2e7d32'>{inv_sum.get('processed_sheets', 0)}</div></div>")
        h.append(f"<div class='box'><h3>跳过/空表</h3><div class='val' style='color:#f57f17'>{inv_sum.get('skipped_sheets', 0)}</div></div>")
        h.append(f"<div class='box'><h3>读取错误</h3><div class='val' style='color:#c62828'>{inv_sum.get('error_sheets', 0)}</div></div>")
        skipped = inv_sum.get('skipped_sheets', 0)
        if skipped > 0:
            h.append(f"<div class='box'><h3>跳过原因</h3><div class='val' style='color:#999;font-size:0.8rem'>空表/说明页/无数值</div></div>")
        h.append("</div>")
        h.append("<div class='no-anomaly-note'><p>部分 sheet 可能因空表、说明页、无数值数据或超过安全限制而被跳过。跳过不代表数据存在问题，仅表示该 sheet 未进入本次数值筛查。详情请查看 source_data_inventory.csv。</p></div>")

    # Summary boxes
    h.append("<div class='important-disclaimer'>")
    h.append("<strong>重要说明：</strong>")
    h.append("<br>")
    h.append("本报告仅基于公开上传的论文 Source Data、Supplementary Tables 或相关表格文件进行数值模式筛查。统计异常、重复模式或数字分布异常不等于学术不端证据。本报告仅用于科研诚信初筛和人工复核优先级排序，不能作为最终裁定依据。所有高优先级结果均需结合原始实验记录、仪器导出文件、图像原始文件、实验设计和作者说明进行人工复核。")
    h.append("</div>")
    h.append("")
    # V1.1.15: overall conclusion section
    h.append("<h2>整体筛查结论</h2>")
    rl_class = summary.get("report_level_classification", "no_flags")
    rl_label = summary.get("report_level_label", "")
    rl_msg = summary.get("report_level_message", "")
    conclusion_color = {
        "no_flags": "#1565c0",
        "only_weak_low_priority": "#2e7d32",
        "has_medium_priority": "#e65100",
        "has_high_priority": "#c62828",
    }.get(rl_class, "#1565c0")
    h.append(f"<div style='background:#f5f5f5;border-left:4px solid {conclusion_color};padding:1rem;margin:1.5rem 0;border-radius:4px;font-size:1rem;'>")
    h.append(f"<strong style='color:{conclusion_color}'>整体判断：{rl_label}</strong>")
    h.append("</div>")
    h.append(f"<div class='no-anomaly-note'><p>{rl_msg}</p></div>")

    rl_class = summary.get("report_level_classification", "")
    is_only_weak = (rl_class == "only_weak_low_priority")
    risk_title = "低优先级背景观察信号" if is_only_weak else "数值异常风险总览"
    h.append(f"<h2>{risk_title}</h2>")
    h.append("<div class='summary'>")
    total_color = "#2e7d32" if is_only_weak else "#b71c1c"
    total_label = "低优先级背景观察信号数" if is_only_weak else "数值异常总计"
    h.append(f"<div class='box'><h3>{total_label}</h3><div class='val' style='color:{total_color}'>{summary['total_flagged_items']}</div></div>")
    h.append(f"<div class='box'><h3>高优先级数值异常</h3><div class='val' style='color:#c62828'>{summary['high_confidence_count']}</div></div>")
    h.append(f"<div class='box'><h3>中优先级数值异常</h3><div class='val' style='color:#e65100'>{summary['medium_confidence_count']}</div></div>")
    low_color = "#2e7d32" if is_only_weak else "#f57f17"
    low_label = "低优先级背景观察信号" if is_only_weak else "低优先级可复核异常"
    h.append(f"<div class='box'><h3>{low_label}</h3><div class='val' style='color:{low_color}'>{summary['low_confidence_count']}</div></div>")
    h.append(f"<div class='box'><h3>\u6d89\u53ca figure \u6570</h3><div class='val'>{summary['involved_figures']}</div></div>")
    h.append(f"<div class='box'><h3>\u6d89\u53ca sheet \u6570</h3><div class='val'>{summary['involved_sheets']}</div></div>")
    h.append("</div>")
    if summary.get('total_numerical_anomalies', 0) == 0:
        h.append("<div class='no-anomaly-note'>")
        h.append("<p>说明：本次筛查未发现当前检测器覆盖范围内的明显数值异常。该结果不代表数据不存在问题，也不能证明数据真实性。部分问题可能涉及图像处理、流式门控、原始仪器文件、实验记录完整性或不可复现性，超出当前数值筛查范围。</p>")
        h.append("</div>")
    
    # Top 10 high risk
    sorted_c = sorted(classified, key=lambda c: [
        FRAUD_PRIORITY.index(c['fraud_type_key']) if c['fraud_type_key'] in FRAUD_PRIORITY else 99,
        -c['flag'].risk_points
    ])
    
    h.append("<h2>最高优先级的 10 个需人工复核位置</h2>")
    h.append("<table><tr><th>\u4f18\u5148\u7ea7</th><th>\u7f6e\u4fe1\u5ea6</th><th>异常模式类型</th><th>\u5206\u6570</th><th>\u56fe\u8868</th><th>\u539f\u56e0</th></tr>")
    for c in sorted_c[:10]:
        flag = c["flag"]
        cls = "high-risk" if c["confidence_level"] == "high" else "med-risk"
        reason = _generate_anomaly_pattern_summary(flag, c["fraud_type_label"])
        h.append(f"<tr class='{cls}'><td>\u2b06</td><td>{c.get('confidence_label','')}</td><td>{c['fraud_type_label']}</td><td>{flag.risk_points}</td><td>{flag.figure_id}</td><td>{reason}</td></tr>")
    h.append("</table>")
    
    # All anomalies
    h.append("<h2>全部数值异常明细</h2>")
    h.append("<table><tr><th>ID</th><th>\u7c7b\u578b</th><th>\u7f6e\u4fe1\u5ea6</th><th>\u5206\u6570</th><th>\u56fe\u8868</th><th>\u63cf\u8ff0</th><th>\u68c0\u67e5\u5efa\u8bae</th></tr>")
    for idx, c in enumerate(sorted_c, 1):
        flag = c["flag"]
        cls = "severity-high" if c["confidence_level"] in ("high",) else "severity-medium" if c["confidence_level"] == "medium" else "severity-low"
        reason = _generate_reason(flag, c["fraud_type_label"], flag.evidence if isinstance(flag.evidence, dict) else {})
        h.append(f"<tr class='{cls}'><td>SF-{idx:04d}</td><td>{c['fraud_type_label']}</td><td>{c.get('confidence_label','')}</td><td>{flag.risk_points}</td><td>{flag.figure_id}</td><td>{reason[:150]}</td><td>{flag.recommendation[:100]}</td></tr>")
    h.append("</table>")
    
    # Disclaimer
    h.append("<div class='disclaimer'><strong>重要声明：</strong><br>")
    h.append("本报告仅基于公开上传的论文 Source Data、Supplementary Tables 或相关表格文件进行数值模式筛查。统计异常、重复模式或数字分布异常不等于学术不端证据。本报告仅用于科研诚信初筛和人工复核优先级排序，不能作为最终裁定依据。所有高优先级结果均需结合原始实验记录、仪器导出文件、图像原始文件、实验设计和作者说明进行人工复核。")
    h.append("</div>")
    
    h.append("<div class='review-guidance'>")
    h.append("<h2>人工复核建议</h2>")
    h.append("<ul>")
    h.append("<li><strong>P1 高优先级：</strong>建议优先核对原始实验记录、仪器导出文件、图像原始文件、source data 与论文图表的一致性。</li>")
    h.append("<li><strong>P2 中优先级：</strong>建议核对相关 sheet、相邻列、重复实验组和统计汇总方式。</li>")
    h.append("<li><strong>P3 低优先级：</strong>通常为背景观察信号，例如数字分布偏差、小样本趋势或弱统计模式。建议记录并结合其他证据判断，一般不应单独作为重点复核依据。</li>")
    h.append("</ul>")
    h.append("</div>")
    h.append("<footer>Generated by fraud_screen \u2014 科研数值异常初筛工具</footer>")
    h.append("</body></html>")
    
    with open(output_dir / f"{paper_id}_fraud_screening_report.html", "w", encoding="utf-8") as f:
        f.write("\n".join(h))
    print(f"  数值异常筛查报告: {output_dir / f'{paper_id}_fraud_screening_report.html'}")
    h = []


def _write_report_metadata_csv(output_dir, paper_id, current_run=None, report_level_info=None, inventory_summary=None):
    """Write report_metadata.csv with current_run information as key-value pairs."""
    path = Path(output_dir) / f"{paper_id}_report_metadata.csv"
    with open(path, "w", newline="", encoding="utf-8") as fp:
        w = csv.writer(fp)
        w.writerow(["key", "value"])
        w.writerow(["session_id", getattr(current_run, "session_id", "") if current_run else ""])
        w.writerow(["paper_id", paper_id])
        w.writerow(["run_type", getattr(current_run, "run_type", "") if current_run else ""])
        names = ", ".join(getattr(current_run, "uploaded_file_names", []) or []) if current_run else ""
        w.writerow(["uploaded_file_names", names])
        sizes = getattr(current_run, "uploaded_file_sizes", []) or [] if current_run else []
        w.writerow(["uploaded_file_sizes", str(sizes)])
        w.writerow(["input_fingerprint", getattr(current_run, "input_fingerprint", "") if current_run else ""])
        w.writerow(["display_title", getattr(current_run, "display_title", "") if current_run else ""])
        w.writerow(["report_generated_date", getattr(current_run, "report_generated_date", "") if current_run else date.today().strftime("%Y-%m-%d")])
        w.writerow(["output_dir", getattr(current_run, "output_dir", "") if current_run else str(output_dir)])
        # V1.1.15: add report_level info
        if report_level_info:
            rl_class, rl_label, _ = report_level_info
        else:
            rl_class, rl_label = "", ""
        w.writerow(["report_level_classification", rl_class])
        w.writerow(["report_level_label", rl_label])
        # V1.1.16: add inventory_summary
        if inventory_summary:
            w.writerow(["processed_sheets", inventory_summary.get("processed_sheets", "")])
            w.writerow(["skipped_sheets", inventory_summary.get("skipped_sheets", "")])
            w.writerow(["error_sheets", inventory_summary.get("error_sheets", "")])
            w.writerow(["total_extracted_records", inventory_summary.get("total_extracted_records", "")])
        # V1.1.20: add run parameters
        w.writerow(["fraud_screen_version", getattr(current_run, "fraud_screen_version", "") if current_run else ""])
        python_ver = getattr(current_run, "python_version", "") if current_run else "" 
        w.writerow(["python_version", python_ver])
        platform_ver = getattr(current_run, "platform", "") if current_run else "" 
        w.writerow(["platform", platform_ver])
        w.writerow(["config_path", getattr(current_run, "config_path", "") if current_run else ""])
        w.writerow(["config_hash", getattr(current_run, "config_hash", "") if current_run else ""])
        w.writerow(["detector_config_hash", getattr(current_run, "detector_config_hash", "") if current_run else ""])
        w.writerow(["aggressive_mode", str(getattr(current_run, "aggressive_mode", False) if current_run else False)])
        w.writerow(["generate_reviewer_report", str(getattr(current_run, "generate_reviewer_report", True) if current_run else True)])
        tft = getattr(current_run, "target_figures_text", "") if current_run else "" 
        w.writerow(["target_figures_text", tft])
        w.writerow(["deterministic_run", str(getattr(current_run, "deterministic_run", True) if current_run else True)])
        w.writerow(["random_seed", str(getattr(current_run, "random_seed", None) if current_run else "")])
    print(f"  Report metadata CSV: {path}")


def _inject_case_review_html(
    html_path: str,
    summary: dict,
) -> None:
    """Inject a Case Review section into an existing HTML report.

    Adds a \u6848\u4f8b\u590d\u6838\u6458\u8981 section after the review guidance
    section and before the disclaimer.  Does not modify existing content.
    """
    from pathlib import Path
    html_path = Path(html_path)
    if not html_path.exists():
        return

    section_html = _build_case_review_html(summary)
    if not section_html:
        return

    html = html_path.read_text(encoding="utf-8")
    # Insert before the disclaimer section
    marker = "<div class='disclaimer'"
    idx = html.find(marker)
    if idx == -1:
        marker = "</body>"
        idx = html.find(marker)
    if idx == -1:
        return

    html = html[:idx] + section_html + html[idx:]
    html_path.write_text(html, encoding="utf-8")


def _build_case_review_html(summary: dict) -> str:
    """Build the HTML fragment for the case review section."""
    parts = []

    # Case review section
    parts.append('<h2>\u6848\u4f8b\u590d\u6838\u6458\u8981</h2>')

    cr_note = summary.get("case_note", "") or ""
    if cr_note:
        parts.append(
            '<div style="background:#f3e5f5;border-left:4px solid #9c27b0;'
            'padding:1rem;margin:1rem 0;border-radius:4px;font-size:0.9rem;">'
            '<strong>Case note:</strong><br>' + cr_note
            + '</div>'
        )

    parts.append('<div class="summary">')
    parts.append(
        '<div class="box"><h3>\u6574\u4f53\u62a5\u544a\u7ea7\u522b</h3>'
        '<div class="val" style="font-size:1.2rem;color:#1565c0">'
        + str(summary.get("overall_report_level", ""))
        + '</div></div>'
    )
    parts.append(
        '<div class="box"><h3>\u5339\u914d\u5e26\u6807\u8bb0</h3>'
        '<div class="val" style="color:#c62828">'
        + str(summary.get("matched_with_flags_count", 0))
        + '</div></div>'
    )
    parts.append(
        '<div class="box"><h3>\u5339\u914d\u65e0\u6807\u8bb0</h3>'
        '<div class="val" style="color:#2e7d32">'
        + str(summary.get("matched_no_flags_count", 0))
        + '</div></div>'
    )
    parts.append(
        '<div class="box"><h3>\u672a\u5339\u914d</h3>'
        '<div class="val" style="color:#f57f17">'
        + str(summary.get("not_found_target_count", 0))
        + '</div></div>'
    )
    parts.append(
        '<div class="box"><h3>P1 / P2 / P3</h3>'
        '<div class="val" style="font-size:1.2rem">'
        + str(summary.get("p1_count", 0)) + " / "
        + str(summary.get("p2_count", 0)) + " / "
        + str(summary.get("p3_count", 0))
        + '</div></div>'
    )
    parts.append('</div>')

    cov = summary.get("coverage_limitations", "")
    if cov:
        parts.append(
            '<div class="no-anomaly-note"><p><strong>\u8986\u76d6\u9650\u5236\uff1a'
            '</strong>' + cov + '</p></div>'
        )

    rec = summary.get("manual_review_recommendations", "")
    if rec:
        parts.append(
            '<div class="review-guidance"><h2>\u4eba\u5de5\u590d\u6838\u5efa\u8bae'
            '</h2><ul>'
        )
        for line in rec.split(". "):
            if line.strip():
                parts.append('<li>' + line.strip() + '</li>')
        parts.append('</ul></div>')

    return "\n".join(parts)
