
"""Target figure review: lightweight figure/panel matching against source data.

V1.1.19 - Does not run deep scan, does not change detection algorithms.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any


def parse_target_figures(text: str) -> list[dict[str, str]]:
    """Parse user input into normalized target figure entries.

    Accepts comma, newline, or semicolon separated values.
    Returns list of dicts with keys: original, normalized.
    """
    if not text or not text.strip():
        return []

    parts = re.split(r"[,;\n]+", text)
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for part in parts:
        part = part.strip()
        if not part:
            continue
        normalized = _normalize_target(part)
        if normalized and normalized not in seen:
            seen.add(normalized)
            results.append({"original": part, "normalized": normalized})
    return results


def _normalize_target(text: str) -> str:
    """Normalize a target figure string to a canonical form.

    Input examples -> Output:
      "Fig. 5c"                    -> "fig_5c"
      "Figure 5c"                  -> "fig_5c"
      "Fig 5c"                     -> "fig_5c"
      "5c"                         -> "fig_5c"
      "Extended Data Fig. 5c"     -> "extended_data_fig_5c"
      "Extended Fig. 5c"          -> "extended_data_fig_5c"
      "ED Fig. 5c"                -> "extended_data_fig_5c"
    """
    t = text.strip()
    if not t:
        return ""

    is_extended = bool(re.search(r"\b(extended|ed)\b", t, re.IGNORECASE))

    # Strip common prefixes to isolate the figure identifier (e.g. "5c")
    cleaned = re.sub(
        r"^(?:Extended\s+(?:Data\s+)?)?(?:ED\s+)?"
        r"(?:Fig(?:ure)?\s*\.?\s*)?"
        r"(?:Figure\s*\.?\s*)?",
        "", t, flags=re.IGNORECASE
    ).strip()

    identifier = re.sub(r"[^a-zA-Z0-9]", "", cleaned)
    if not identifier:
        return ""

    prefix = "extended_data_" if is_extended else ""
    return f"{prefix}fig_{identifier.lower()}"


def _field_text_candidate(field: str, row: dict[str, Any]) -> str:
    """Return the value of a field from a CSV row dict, cleaned."""
    val = row.get(field, row.get(field.lower(), ""))
    return str(val).strip() if val else ""


def _target_identifier(norm: str) -> tuple[bool, str]:
    """Return (is_extended, figure_panel_id) for a normalized target.

    Examples:
      fig_5c -> (False, "5c")
      extended_data_fig_5c -> (True, "5c")
    """
    is_extended = norm.startswith("extended_data_")
    ident = norm.replace("extended_data_", "", 1) if is_extended else norm
    ident = ident.replace("fig_", "", 1)
    return is_extended, ident.lower()


def _extract_figure_identifier(candidate: str) -> tuple[bool | None, str]:
    """Extract a figure/panel identifier from human figure labels.

    This deliberately avoids matching arbitrary file names such as
    ``41586_2023_5771_MOESM5_ESM.xlsx`` to ``Fig. 5e`` just because the
    substring "5e" appears inside "MOESM5_ESM".

    Returns (is_extended, identifier). is_extended is None when the text is
    only a bare identifier such as "5c".
    """
    s = str(candidate or "").strip().lower()
    if not s:
        return None, ""

    # Explicit extended-data figure labels.
    m = re.search(
        r"\b(?:extended\s+(?:data\s+)?)?(?:ed\s+)?fig(?:ure)?\.?\s*([0-9]+[a-z]?)\b",
        s,
        flags=re.IGNORECASE,
    )
    if m:
        is_ext = bool(re.search(r"\b(?:extended|ed)\b", s, flags=re.IGNORECASE))
        return is_ext, m.group(1).lower()

    # A bare identifier is only accepted if the whole field is the identifier.
    # This supports cells/sheets literally named "5c" but prevents substring
    # matches in source filenames.
    bare = re.fullmatch(r"\s*([0-9]+[a-z]?)\s*", s)
    if bare:
        return None, bare.group(1).lower()

    return None, ""


def _soft_match_text(norm: str, haystack: str, *, allow_bare: bool = True) -> bool:
    """Strict-enough figure label match.

    Matching is case-insensitive and tolerates spaces/dots, but it does *not*
    treat an arbitrary substring in a file name as a figure label.  This fixes
    false matches such as Fig. 5e -> MOESM5_ESM.
    """
    target_is_ext, target_ident = _target_identifier(norm)
    cand_is_ext, cand_ident = _extract_figure_identifier(haystack)
    if not cand_ident or cand_ident != target_ident:
        return False

    # Extended targets require an explicit extended/ED label.
    if target_is_ext:
        return cand_is_ext is True

    # Non-extended targets should not match explicit Extended Data labels.
    if cand_is_ext is True:
        return False

    # Bare fields like "5c" are okay only when allowed by caller.
    if cand_is_ext is None and not allow_bare:
        return False

    return True


def _path_stem_text(value: str) -> str:
    return Path(str(value or "")).stem.lower()


def _same_source_file(flag_file_or_id: str, matched_file: str) -> bool:
    if not flag_file_or_id or not matched_file:
        return False
    a = _path_stem_text(flag_file_or_id)
    b = _path_stem_text(matched_file)
    return a == b or a in b or b in a


def _priority_from_confidence(value: str) -> str:
    s = str(value or "").lower()
    if "高" in s or "high" in s:
        return "P1"
    if "中" in s or "medium" in s or "med" in s:
        return "P2"
    if "低" in s or "low" in s:
        return "P3"
    return ""


def _merge_priority(current: str, new: str) -> str:
    order = {"": 0, "P3": 1, "P2": 2, "P1": 3}
    return new if order.get(new, 0) > order.get(current, 0) else current


def _get_flag_priority(flag: dict[str, Any]) -> str:
    """Return P1/P2/P3 for an anomaly flag dict."""
    pts = int(flag.get("risk_points", 0) or 0)
    return "P1" if pts >= 30 else "P2" if pts >= 15 else "P3"


def match_target_figures(
    targets: list[dict[str, str]],
    extracted_records_path: str | Path,
    source_inventory_path: str | Path | None,
    anomaly_flags: list[Any],
    anomaly_details_path: str | Path | None,
) -> list[dict[str, Any]]:
    """Match each target figure against source inventory, extracted records,
    and existing anomaly outputs.

    V1.1.19 reviewed fix:
    - Match figure labels from sheet/figure fields, not arbitrary substrings in
      file names.
    - Once a target panel is located in a file/sheet, count existing anomaly
      flags from the same source file as file-level nearby flags when sheet
      granularity is unavailable.
    """
    results: list[dict[str, Any]] = []

    def _load_csv(path: str | Path | None) -> list[dict[str, Any]]:
        if not path:
            return []
        try:
            p = Path(path)
            if p.exists():
                with open(p, "r", encoding="utf-8-sig") as f:
                    return list(csv.DictReader(f))
        except Exception:
            return []
        return []

    extracted_rows = _load_csv(extracted_records_path)
    inventory_rows = _load_csv(source_inventory_path)
    detail_rows = _load_csv(anomaly_details_path)

    # Normalize anomaly flags to lightweight dicts. Some existing detectors only
    # preserve figure_id as a source-file stem, so file-level association matters.
    normalized_flags: list[dict[str, Any]] = []
    for fl in anomaly_flags or []:
        if isinstance(fl, dict):
            d = dict(fl)
        else:
            d = {
                "figure_id": getattr(fl, "figure_id", "") or "",
                "sheet_name": getattr(fl, "sheet_name", "") or "",
                "source_file": getattr(fl, "source_file", "") or "",
                "risk_points": getattr(fl, "risk_points", 0) or 0,
                "detector": getattr(fl, "detector", "") or "",
            }
        normalized_flags.append(d)

    for target in targets:
        norm = target["normalized"]
        orig = target["original"]
        target_is_ext, target_ident = _target_identifier(norm)

        matched_files: set[str] = set()
        matched_sheets: set[str] = set()
        matched_labels: set[str] = set()
        records_found = 0
        flags_found = 0
        highest_priority = ""
        ambiguous_notes: list[str] = []

        # 1) Match target labels in extracted records. Prefer sheet_name and
        # explicit figure/panel fields. Do not match raw_file_name by label.
        for row in extracted_rows:
            label_fields = (
                "sheet_name", "sheet", "figure", "figure_label", "panel_id", "panel", "notes"
            )
            row_matched = False
            for field in label_fields:
                candidate = _field_text_candidate(field, row)
                if candidate and _soft_match_text(norm, candidate):
                    row_matched = True
                    matched_labels.add(candidate)
                    break
            if row_matched:
                records_found += 1
                mf = _field_text_candidate("raw_file_name", row) or _field_text_candidate("source_file", row)
                ms = _field_text_candidate("sheet_name", row) or _field_text_candidate("sheet", row)
                if mf:
                    matched_files.add(mf)
                if ms:
                    matched_sheets.add(ms)

        # 2) Match target labels in source inventory sheet names/notes. File
        # names are not used for direct target matching to avoid MOESM5 -> Fig 5e.
        for row in inventory_rows:
            row_matched = False
            for field in ("sheet_name", "notes"):
                candidate = _field_text_candidate(field, row)
                if candidate and _soft_match_text(norm, candidate):
                    row_matched = True
                    matched_labels.add(candidate)
                    break
            if row_matched:
                records_found += 1
                mf = _field_text_candidate("file_name", row)
                ms = _field_text_candidate("sheet_name", row)
                if mf:
                    matched_files.add(mf)
                if ms:
                    matched_sheets.add(ms)

        # 3) Count anomaly rows near the matched target. Prefer exact sheet label
        # matches; if anomaly outputs only carry source-file stems, count them as
        # file-level nearby flags after the target has been located in that file.
        def _detail_row_priority(dr: dict[str, Any]) -> str:
            pr = _priority_from_confidence(_field_text_candidate("confidence_level", dr))
            if pr:
                return pr
            pr = _priority_from_confidence(_field_text_candidate("risk_level", dr))
            return pr or "P3"

        seen_flag_keys: set[tuple[str, str, str, str]] = set()
        for dr in detail_rows:
            dfid = _field_text_candidate("figure_id", dr)
            dsheet = _field_text_candidate("sheet_name", dr)
            draw = _field_text_candidate("raw_file_name", dr)
            detector = _field_text_candidate("detector", dr)
            direct_label_match = False
            if dfid and _soft_match_text(norm, dfid):
                direct_label_match = True
            if dsheet and _soft_match_text(norm, dsheet):
                direct_label_match = True

            file_level_match = False
            for mf in matched_files:
                if _same_source_file(dfid, mf) or _same_source_file(draw, mf):
                    file_level_match = True
                    break

            sheet_level_match = bool(dsheet and any(dsheet.strip().lower() == s.strip().lower() for s in matched_sheets))

            if direct_label_match or sheet_level_match or (matched_files and file_level_match):
                key = (dfid.lower(), dsheet.lower(), draw.lower(), detector.lower())
                if key not in seen_flag_keys:
                    seen_flag_keys.add(key)
                    flags_found += 1
                    highest_priority = _merge_priority(highest_priority, _detail_row_priority(dr))
                    if not matched_files and draw:
                        matched_files.add(draw)
                    if not matched_sheets and dsheet:
                        matched_sheets.add(dsheet)

        for fl in normalized_flags:
            fid = str(fl.get("figure_id", "") or "")
            fsheet = str(fl.get("sheet_name", "") or "")
            fsrc = str(fl.get("source_file", "") or "")
            direct_label_match = bool((fid and _soft_match_text(norm, fid)) or (fsheet and _soft_match_text(norm, fsheet)))
            file_level_match = False
            for mf in matched_files:
                if _same_source_file(fid, mf) or _same_source_file(fsrc, mf):
                    file_level_match = True
                    break
            sheet_level_match = bool(fsheet and any(fsheet.strip().lower() == s.strip().lower() for s in matched_sheets))
            if direct_label_match or sheet_level_match or (matched_files and file_level_match):
                # Avoid double-counting when detail_rows already represented it.
                prio = _get_flag_priority(fl)
                highest_priority = _merge_priority(highest_priority, prio)

        # When normalized_flags were the only source, estimate flags_found from
        # matching flag objects if detail CSV did not count anything.
        if flags_found == 0:
            flag_obj_count = 0
            for fl in normalized_flags:
                fid = str(fl.get("figure_id", "") or "")
                fsrc = str(fl.get("source_file", "") or "")
                fsheet = str(fl.get("sheet_name", "") or "")
                if (fid and _soft_match_text(norm, fid)) or (fsheet and _soft_match_text(norm, fsheet)):
                    flag_obj_count += 1
                    highest_priority = _merge_priority(highest_priority, _get_flag_priority(fl))
                    continue
                if matched_files and any(_same_source_file(fid, mf) or _same_source_file(fsrc, mf) for mf in matched_files):
                    flag_obj_count += 1
                    highest_priority = _merge_priority(highest_priority, _get_flag_priority(fl))
            flags_found = flag_obj_count

        # 4) Ambiguity check for extended-data targets: if the extended target is
        # absent but the corresponding ordinary figure exists, tell the reviewer.
        if target_is_ext:
            bare_norm = f"fig_{target_ident}"
            for row in list(extracted_rows) + list(inventory_rows):
                for field in ("sheet_name", "sheet", "figure", "figure_id"):
                    candidate = _field_text_candidate(field, row)
                    if candidate and _soft_match_text(bare_norm, candidate):
                        note = (
                            f"Potential overlap: ordinary Fig. {target_ident} was found, "
                            f"but Extended Data Fig. {target_ident} was not explicitly matched."
                        )
                        if note not in ambiguous_notes:
                            ambiguous_notes.append(note)
                        break
                if ambiguous_notes:
                    break

        # 5) Assemble best display location.
        matched_file = sorted(matched_files)[0] if matched_files else ""
        matched_sheet = sorted(matched_sheets)[0] if matched_sheets else ""
        matched_figure_label = sorted(matched_labels)[0] if matched_labels else matched_sheet

        if records_found > 0 or matched_file or matched_sheet or matched_figure_label:
            match_status = "matched_with_flags" if flags_found > 0 else "matched_no_flags"
        elif ambiguous_notes:
            match_status = "ambiguous"
        else:
            match_status = "not_found"

        if match_status == "matched_with_flags":
            review_rec = (
                "P1: target figure matched and current numerical flags were found in the same file or nearby output. "
                "This is a prioritization signal for manual review, not a misconduct conclusion."
            )
        elif match_status == "matched_no_flags":
            review_rec = (
                "P2: target figure matched but no current numerical flags were detected nearby; "
                "manual review may still be needed if external concerns exist."
            )
        elif match_status == "ambiguous":
            review_rec = "P2: target figure matching is ambiguous; manual check recommended."
        else:
            review_rec = (
                "P3: target figure not found in uploaded source data; check whether the relevant source data file was uploaded."
            )

        if ambiguous_notes:
            review_rec += " " + "; ".join(dict.fromkeys(ambiguous_notes))

        results.append({
            "target_original": orig,
            "target_normalized": norm,
            "match_status": match_status,
            "matched_file": matched_file,
            "matched_sheet": matched_sheet,
            "matched_figure_label": matched_figure_label,
            "records_found": records_found,
            "flags_found": flags_found,
            "highest_priority": highest_priority,
            "report_level": "",
            "review_recommendation": review_rec,
            "notes": "; ".join(dict.fromkeys(ambiguous_notes)) if ambiguous_notes else "",
        })

    return results


def write_target_figure_review(
    results: list[dict[str, Any]],
    output_dir: str | Path,
    paper_id: str,
) -> Path:
    """Write target_figure_review.csv and return its Path."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    fields = [
        "target_original",
        "target_normalized",
        "match_status",
        "matched_file",
        "matched_sheet",
        "matched_figure_label",
        "records_found",
        "flags_found",
        "highest_priority",
        "report_level",
        "review_recommendation",
        "notes",
    ]

    path = output_dir / "target_figure_review.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)

    print(f"  Target figure review: {path}")
    return path


def compute_review_summary(
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute a short summary dict for embedding in JSON manifests."""
    total = len(results)
    matched = sum(1 for r in results if r.get("match_status", "").startswith("matched"))
    matched_with_flags = sum(1 for r in results if r.get("match_status") == "matched_with_flags")
    not_found = sum(1 for r in results if r.get("match_status") == "not_found")
    return {
        "targets_count": total,
        "matched_count": matched,
        "matched_with_flags_count": matched_with_flags,
        "not_found_count": not_found,
    }


def inject_target_review_section(
    html_path: str | Path,
    results: list[dict[str, Any]],
) -> None:
    """Inject a Target Figure Review section into an existing HTML report."""
    html_path = Path(html_path)
    if not html_path.exists():
        return

    section_html = _build_target_review_html(results)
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
    print(f"  Target review section injected into: {html_path}")


def _build_target_review_html(results: list[dict[str, Any]]) -> str:
    """Build the HTML fragment for the target figure review section."""
    parts: list[str] = []

    parts.append('<h2>\u9776\u5411\u56fe\u8868\u590d\u6838</h2>')
    parts.append(
        '<div class="no-anomaly-note">'
        '<p>\u9776\u5411\u56fe\u8868\u590d\u6838\u4ec5\u6839\u636e\u4e0a\u4f20\u6587\u4ef6\u4e2d\u7684 figure / sheet / label \u6587\u672c\u548c\u5f53\u524d\u6570\u503c\u5f02\u5e38\u7ed3\u679c\u8fdb\u884c\u5b9a\u4f4d\u3002'
        '\u672a\u5339\u914d\u6216\u672a\u68c0\u51fa\u5f02\u5e38\u4e0d\u4ee3\u8868\u76ee\u6807\u56fe\u8868\u4e0d\u5b58\u5728\u95ee\u9898\uff1b\u90e8\u5206\u95ee\u9898\u53ef\u80fd\u6d89\u53ca\u56fe\u50cf\u539f\u59cb\u6587\u4ef6\u3001\u5b9e\u9a8c\u8bb0\u5f55\u3001'
        '\u6d41\u5f0f\u95e8\u63a7\u6216\u4e0d\u53ef\u590d\u73b0\u6027\uff0c\u8d85\u51fa\u5f53\u524d\u6570\u503c\u7b5b\u67e5\u8303\u56f4\u3002</p>'
        '</div>'
    )
    parts.append(
        '<table><thead><tr>'
        '<th>Target figure</th>'
        '<th>Match status</th>'
        '<th>Matched file / sheet</th>'
        '<th>Flags found</th>'
        '<th>Highest priority</th>'
        '<th>Review recommendation</th>'
        '</tr></thead><tbody>'
    )

    for r in results:
        match_status = r.get("match_status", "")
        if match_status == "matched_with_flags":
            status_label = '\u5df2\u5339\u914d\uff08\u6709\u5f02\u5e38\u6807\u8bb0\uff09'
            row_class = ' class="high-risk"'
        elif match_status == "matched_no_flags":
            status_label = '\u5df2\u5339\u914d\uff08\u65e0\u5f02\u5e38\u6807\u8bb0\uff09'
            row_class = ' class="med-risk"'
        elif match_status == "ambiguous":
            status_label = '\u5339\u914d\u4e0d\u6e05'
            row_class = ""
        else:
            status_label = '\u672a\u5339\u914d'
            row_class = ""

        matched_loc = _field_text_candidate("matched_file", r) or "-"
        sheet_val = _field_text_candidate("matched_sheet", r) or ""
        if sheet_val:
            matched_loc += f" / {sheet_val}"

        target_orig = _field_text_candidate("target_original", r)
        flags_found = r.get("flags_found", 0)
        highest_prio = r.get("highest_priority", "")
        rec = _field_text_candidate("review_recommendation", r)

        parts.append(
            f'<tr{row_class}>'
            f'<td>{target_orig}</td>'
            f'<td>{status_label}</td>'
            f'<td>{matched_loc}</td>'
            f'<td>{flags_found}</td>'
            f'<td>{highest_prio}</td>'
            f'<td>{rec}</td>'
            f'</tr>'
        )

    parts.append('</tbody></table>')
    return "\n".join(parts)
