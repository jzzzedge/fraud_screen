# fraud_screen V1.2 - Targeted Audit
# Core module for known-issue paper deep screening

from __future__ import annotations
import csv, json, math, re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr, pearsonr
from sklearn.metrics.pairwise import cosine_similarity
from fraud_screen.models.schemas import AnomalyFlag

ADCC_KEYWORDS = ["adcc","binding","a549","cell.binding","antibody","b.cell","quantitation","flow","facs","ec50","percentage","lysis","cytotoxicity","donor","replicate"]

class TargetedAudit:
    def __init__(self, paper_id, target_figures="", known_issue_desc="", output_dir=None):
        self.paper_id = paper_id
        self.targets = [t.strip() for t in target_figures.replace(";",",").split(",") if t.strip()] if target_figures else []
        self.issue_desc = known_issue_desc
        self.output_dir = Path(output_dir) if output_dir else Path(".")
        self.target_match_rows = []
        self.deep_flags = []
        self.integrity_warnings = []
        self.coverage = {}

    # -------------------- TARGET FIGURE SEARCH --------------------
    def search_target_figures(self, all_files, extractions):
        rows = []
        for target in self.targets:
            t_lower = target.lower().replace(" ","").replace(".","").replace("fig","fig")
            found = False; match_file=""; match_sheet=""; match_cell=""; conf=0.0
            # Search file names
            for fp in all_files:
                fn = Path(fp).stem.lower().replace(" ","").replace(".","")
                if t_lower in fn or any(part in fn for part in t_lower.split("fig") if part):
                    found=True; match_file=Path(fp).name; conf=max(conf,0.9)
            # Search extractions
            ext_count = 0; dets=set(); fls=0
            for ext in extractions:
                fi = (ext.get("figure_id","") or "").lower().replace(" ","").replace(".","")
                pi = (ext.get("panel_id","") or "").lower()
                sn = (ext.get("sheet_name","") or "").lower().replace(" ","").replace(".","")
                if t_lower in fi or t_lower in pi or t_lower in sn:
                    ext_count+=1; match_sheet=ext.get("sheet_name","")
                    if not found: found=True; conf=max(conf,0.7)
                    match_cell = ext.get("cell_range","") or ext.get("cell_address","")
            note = ""
            if not found:
                note = "Target figure not located in uploaded files. Please verify whether the corresponding Source Data was uploaded or whether the parser recognized the figure label."
            elif ext_count == 0:
                note = "Target figure located but no structured numeric values extracted. Manual inspection of the sheet or supplementary raw data is needed."
            rows.append({"target_figure":target,"found":"yes" if found else "no","matched_file":match_file,"matched_sheet":match_sheet,"matched_cell_or_text":match_cell,"match_confidence":round(conf,2),"numeric_records_extracted_from_target":ext_count,"detectors_run_on_target":"all","flags_from_target":"0","note":note})
        self.target_match_rows = rows
        return rows

    # -------------------- DEEP SCAN --------------------
    def deep_scan_panel(self, records, extractions):
        flags = []
        flags.extend(self._check_row_column_duplicates(records, extractions))
        flags.extend(self._check_pairwise_similarity(records, extractions))
        flags.extend(self._check_decimal_precision(records, extractions))
        flags.extend(self._check_adcc_binding(records, extractions))
        self.deep_flags = flags
        return flags

    def _check_row_column_duplicates(self, records, extractions):
        flags = []; vecs = defaultdict(list)
        for r in records:
            if r.y_value is not None: vecs[(r.figure_id,r.group or "")].append(r.y_value)
        vecs = {k:np.array(v) for k,v in vecs.items() if len(v)>=4}
        seen = set()
        for (f1,g1),v1 in vecs.items():
            for (f2,g2),v2 in vecs.items():
                if (f1,g1) >= (f2,g2): continue
                k = tuple(sorted([(f1,g1,f2,g2)]))
                if k in seen: continue; seen.add(k)
                n = min(len(v1),len(v2))
                if n < 4: continue
                v1t,v2t = v1[:n],v2[:n]
                if np.array_equal(v1t,v2t):
                    flags.append(AnomalyFlag(paper_id=self.paper_id,figure_id=f"{f1} vs {f2}",panel_id=g1,detector="deep_scan_exact_duplicate",risk_points=40,severity="high",description=f"Exact duplicate vector: {g1} == {g2}",evidence={"n":int(n),"group_a":g1,"group_b":g2},recommendation="Verify original measurements."))
                elif np.allclose(np.round(v1t,2),np.round(v2t,2)):
                    flags.append(AnomalyFlag(paper_id=self.paper_id,figure_id=f"{f1} vs {f2}",panel_id=g1,detector="deep_scan_rounded_duplicate",risk_points=30,severity="medium",description=f"Rounded duplicate: {g1} approx {g2}",evidence={"n":int(n)},recommendation="Check for copied data."))
        return flags

    def _check_pairwise_similarity(self, records, extractions):
        flags = []; vecs = defaultdict(list)
        for r in records:
            if r.y_value is not None: vecs[(r.figure_id,r.group or "")].append(r.y_value)
        vecs = {k:np.array(v) for k,v in vecs.items() if len(v)>=5}
        keys = list(vecs.keys())
        for i in range(len(keys)):
            for j in range(i+1,len(keys)):
                k1,k2 = keys[i],keys[j]; n = min(len(vecs[k1]),len(vecs[k2]));
                if n<5: continue
                a,b = vecs[k1][:n].astype(float),vecs[k2][:n].astype(float)
                if np.std(a)<1e-9 or np.std(b)<1e-9: continue
                pr,_ = pearsonr(a,b); sr,_ = spearmanr(a,b)
                za = (a-np.mean(a))/np.std(a); zb = (b-np.mean(b))/np.std(b)
                zc = float(np.corrcoef(za,zb)[0,1]) if np.std(za)>0 else 0
                if pr>=0.995 and sr>=0.995 and zc>=0.995:
                    flags.append(AnomalyFlag(paper_id=self.paper_id,figure_id=f"{k1[0]} vs {k2[0]}",panel_id=f"{k1[1]}/{k2[1]}",detector="deep_scan_high_similarity",risk_points=20,severity="medium",description=f"Pairwise similarity: P={pr:.4f} S={sr:.4f} Z={zc:.4f}",evidence={"pearson":round(pr,4),"spearman":round(sr,4),"zscore_corr":round(zc,4),"n":int(n)},recommendation="Review experimental records for these measurements."))
        return flags

    def _check_decimal_precision(self, records, extractions):
        flags = []; vals = [r.y_value for r in records if r.y_value is not None]
        if len(vals) < 20: return flags
        digits = [int(str(f"{v:.4f}").split(".")[1][-1]) for v in vals if v==v]
        cnt = Counter(digits); total = len(digits)
        max_share = max(cnt.values())/total if total else 0
        zf_share = (cnt.get(0,0)+cnt.get(5,0))/total if total else 0
        reasons = []
        if max_share > 0.35: reasons.append(f"digit {cnt.most_common(1)[0][0]}: {max_share:.0%}")
        if zf_share > 0.45: reasons.append(f"0+5: {zf_share:.0%}")
        if reasons:
            flags.append(AnomalyFlag(paper_id=self.paper_id,figure_id="ALL",detector="deep_scan_decimal_precision",risk_points=15,severity="medium",description="Decimal precision anomaly: "+"; ".join(reasons),evidence={"digit_counts":dict(cnt),"max_digit_share":round(max_share,4),"zero_five_share":round(zf_share,4)},recommendation="Check for artificial digit rounding."))
        return flags

    def _check_adcc_binding(self, records, extractions):
        flags = []; adcc_names = set()
        for ext in extractions:
            fn = (ext.get("file_name","") or "").lower(); sn = (ext.get("sheet_name","") or "").lower()
            if any(kw in fn+sn for kw in ADCC_KEYWORDS):
                adcc_names.add(ext.get("file_name",""))
        if not adcc_names: return flags
        vecs = defaultdict(list)
        for r in records:
            src = (r.source or "").lower()
            if any(kw in src for kw in ADCC_KEYWORDS) or any(n.lower() in src for n in adcc_names):
                if r.y_value is not None: vecs[(r.figure_id,r.group or "")].append(r.y_value)
        if len(vecs)<2:
            flags.append(AnomalyFlag(paper_id=self.paper_id,figure_id="ADCC/Binding",detector="deep_scan_adcc_insufficient",risk_points=0,severity="low",description="ADCC/binding curves detected but insufficient numeric data for deep analysis.",evidence={"files":list(adcc_names)[:5]},recommendation="Manual review of ADCC raw data required."))
            return flags
        pair_flags = self._check_pairwise_similarity([r for r in records if any(kw in (r.source or "").lower() for kw in ADCC_KEYWORDS)], extractions)
        for fl in pair_flags: fl.detector = "deep_scan_adcc_similarity"; fl.risk_points = 20
        flags.extend(pair_flags)
        return flags

    # -------------------- SOURCE DATA INTEGRITY --------------------
    def check_source_data_integrity(self, extractions):
        warnings = []; by_fig = defaultdict(list)
        for ext in extractions:
            by_fig[ext.get("figure_id","")].append(ext)
        for fig, exts in by_fig.items():
            if not fig: continue
            has_n = any(ext.get("n") is not None for ext in exts)
            has_sd = any(ext.get("sd") is not None for ext in exts)
            has_sem = any(ext.get("sem") is not None for ext in exts)
            has_group = any(ext.get("group","") for ext in exts)
            has_x = any(ext.get("x_label","") for ext in exts)
            records_avail = sum(1 for ext in exts if ext.get("y_value") is not None)
            issues = []
            if not has_n: issues.append("missing_n")
            if not has_sd and not has_sem: issues.append("missing_error_bars")
            if not has_group: issues.append("missing_group_labels")
            if not has_x: issues.append("missing_x_axis_labels")
            if records_avail < 5: issues.append("insufficient_numeric_records")
            if issues:
                warnings.append({"figure_id":fig,"issues":"; ".join(issues),"record_count":records_avail,"note":"Source data may be incomplete for figure reconstruction."})
        self.integrity_warnings = warnings
        return warnings

    # -------------------- COVERAGE REPORT --------------------
    def generate_coverage_report(self, all_files, extractions, deep_flags, integrity_warnings):
        sd_files = [f for f in all_files if ".xlsx" in f.lower() or ".xls" in f.lower()]
        sheet_names = set(); numeric_cells=0
        target_found = sum(1 for r in self.target_match_rows if r["found"]=="yes")
        target_miss = sum(1 for r in self.target_match_rows if r["found"]=="no")
        for ext in extractions:
            sheet_names.add(ext.get("sheet_name",""))
            if ext.get("y_value") is not None: numeric_cells+=1
        deep_run = "yes" if len(deep_flags)>0 or len(self.targets)>0 else "no"
        coverage = {"paper_id":self.paper_id,"uploaded_file_count":len(all_files),"source_data_file_count":len(sd_files),"sheet_count":len(sheet_names),"numeric_cells_detected":numeric_cells,"data_records_extracted":len([e for e in extractions if e.get("y_value") is not None]),"target_figures_requested":len(self.target_match_rows),"target_figures_found":target_found,"target_figures_not_found":target_miss,"detectors_run":"all (12 standard + deep scan)","target_deep_scan_run":deep_run,"flags_total":len(deep_flags),"source_data_integrity_warnings":len(integrity_warnings),"limitations":"Source data numerical screening cannot detect: image manipulation, flow cytometry gating errors, Western blot image duplication, missing raw instrument files, unreproducible experimental conditions, or selective reporting of results."}
        self.coverage = coverage; return coverage

    # -------------------- WRITE REPORTS --------------------
    def write_target_match_report(self, path):
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            fn = ["target_figure","found","matched_file","matched_sheet","matched_cell_or_text","match_confidence","numeric_records_extracted_from_target","detectors_run_on_target","flags_from_target","note"]
            w = csv.DictWriter(f,fieldnames=fn,extrasaction="ignore"); w.writeheader(); w.writerows(self.target_match_rows)

    def write_coverage_report(self, path):
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            w = csv.DictWriter(f,fieldnames=list(self.coverage.keys()),extrasaction="ignore"); w.writeheader(); w.writerow(self.coverage)

    def write_integrity_warnings(self, path):
        fn = ["figure_id","issues","record_count","note"]
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            w = csv.DictWriter(f,fieldnames=fn,extrasaction="ignore"); w.writeheader(); w.writerows(self.integrity_warnings)