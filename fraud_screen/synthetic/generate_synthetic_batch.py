"""Synthetic paper data generator for fraud_screen batch testing.

Generates Nature-style Source Data Excel workbooks with configurable
anomaly types for testing the batch pipeline.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path

import numpy as np
import openpyxl


CASE_TYPES = [
    "clean", "duplicate_vector", "constant_offset", "constant_ratio",
    "sem_error", "terminal_digit_anomaly", "smooth_trend", "mixed",
]


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _make_panel_wide_sheet(ws, panel_ids: list[str], groups: list[str],
                            n_rows: int, rng: np.random.Generator,
                            base_values: np.ndarray | None = None):
    """Create a Nature-style wide-format multi-panel sheet."""
    ws.cell(row=1, column=1, value="Sheet title")
    # Row 2: panel IDs
    col = 2
    for pid in panel_ids:
        ws.cell(row=2, column=col, value=pid)
        col += len(groups) + (1 if len(groups) > 1 else 2)
    # Row 3-4: group headers
    col = 2
    for pid in panel_ids:
        ws.cell(row=3, column=col, value="x_label")
        for gi, g in enumerate(groups):
            ws.cell(row=3, column=col + 1 + gi, value=g)
        col += len(groups) + 1
    # Data rows
    for ri in range(n_rows):
        col = 2
        for pi, pid in enumerate(panel_ids):
            ws.cell(row=5 + ri, column=col, value=f"x{ri}")
            for gi, g in enumerate(groups):
                if base_values is not None:
                    val = float(base_values[ri * len(panel_ids) * len(groups) + pi * len(groups) + gi])
                else:
                    val = float(round(rng.uniform(5, 50), 2))
                ws.cell(row=5 + ri, column=col + 1 + gi, value=val)
            col += len(groups) + 1


def generate_source_data_excel(path: Path, paper_id: str,
                                case_type: str, seed: int):
    """Generate a Nature-style Source Data Excel workbook for one figure."""
    rng = _rng(seed)
    wb = openpyxl.Workbook()

    if case_type == "clean":
        # Sheet 1: two panels, clean data
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        base = rng.uniform(5, 50, size=12)
        _make_panel_wide_sheet(ws1, ["Fig.1a", "Fig.1c"],
                                ["Ctrl", "Treat"], 6, rng, base)
        # Sheet 2
        ws2 = wb.create_sheet("Source Data ED Fig.1")
        _make_panel_wide_sheet(ws2, ["ED Fig.1a"], ["WT", "KO"], 5, rng)

    elif case_type == "duplicate_vector":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        vec = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        base = np.array(vec * 2)  # two groups, identical
        _make_panel_wide_sheet(ws1, ["Fig.1a"], ["GroupA", "GroupB"],
                                6, rng, base)

    elif case_type == "constant_offset":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        offset = 8.5
        vec_b = [round(v + offset, 2) for v in vec_a]
        base = np.array(vec_a + vec_b)
        _make_panel_wide_sheet(ws1, ["Fig.1a"], ["Ctrl", "Treat"],
                                6, rng, base)

    elif case_type == "constant_ratio":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        ratio = 2.5
        vec_b = [round(v * ratio, 2) for v in vec_a]
        base = np.array(vec_a + vec_b)
        _make_panel_wide_sheet(ws1, ["Fig.1a"], ["Ctrl", "Treat"],
                                6, rng, base)

    elif case_type == "sem_error":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        ws1.cell(row=2, column=2, value="Fig.1a")
        ws1.cell(row=3, column=2, value="x_label")
        ws1.cell(row=3, column=3, value="y_value")
        ws1.cell(row=3, column=4, value="sd")
        ws1.cell(row=3, column=5, value="sem")
        ws1.cell(row=3, column=6, value="n")
        for i in range(6):
            sd = round(rng.uniform(0.5, 2.0), 2)
            n = random.choice([3, 4, 5])
            correct_sem = round(sd / math.sqrt(n), 3)
            wrong_sem = round(correct_sem * random.uniform(1.5, 3.0), 3)
            ws1.cell(row=4 + i, column=2, value=f"x{i}")
            ws1.cell(row=4 + i, column=3,
                     value=round(rng.uniform(10, 40), 2))
            ws1.cell(row=4 + i, column=4, value=sd)
            ws1.cell(row=4 + i, column=5, value=wrong_sem)
            ws1.cell(row=4 + i, column=6, value=n)

    elif case_type == "terminal_digit_anomaly":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        choices = [0, 0, 0, 0, 5, 5, 5, 5, 5]
        vals = [float(random.choice(choices)) + random.randint(10, 100)
                for _ in range(30)]
        base = np.array(vals)
        _make_panel_wide_sheet(ws1, ["Fig.1a"], ["Ctrl"], 30, rng, base)

    elif case_type == "smooth_trend":
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        ws1.cell(row=2, column=2, value="Fig.1a")
        ws1.cell(row=3, column=2, value="x_label")
        ws1.cell(row=3, column=3, value="Dose")
        for i in range(8):
            ws1.cell(row=4 + i, column=2, value=f"dose_{i}")
            ws1.cell(row=4 + i, column=3,
                     value=round(1.0 + 2.0 * i + 0.5 * i**2, 2))

    elif case_type == "mixed":
        # Sheet 1: constant offset
        ws1 = wb.active
        ws1.title = "Source Data Fig.1"
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        offset = 8.5
        vec_b = [round(v + offset, 2) for v in vec_a]
        base = np.array(vec_a + vec_b)
        _make_panel_wide_sheet(ws1, ["Fig.1a"], ["Ctrl", "Treat"],
                                6, rng, base)
        # Sheet 2: duplicated vector
        ws2 = wb.create_sheet("Source Data ED Fig.1")
        vec = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        base2 = np.array(vec * 2)
        _make_panel_wide_sheet(ws2, ["ED Fig.1a"], ["WT", "KO"],
                                6, rng, base2)

    # Supplementary Tables sheet (always add)
    if "Supplementary" not in [s.title for s in wb.sheetnames]:
        ws_st = wb.create_sheet("Supplementary Table 1")
        ws_st.cell(row=1, column=1, value="Supplementary Table 1")
        ws_st.cell(row=2, column=1, value="Parameter")
        ws_st.cell(row=2, column=2, value="Value")
        for i in range(5):
            ws_st.cell(row=3 + i, column=1, value=f"param_{i + 1}")
            ws_st.cell(row=3 + i, column=2,
                       value=round(rng.uniform(0.1, 10), 3))

    wb.save(str(path))
    wb.close()


def generate_supplementary_tables(path: Path, paper_id: str, seed: int):
    """Generate a Supplementary Tables Excel workbook."""
    rng = _rng(seed + 100)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Supplementary Table 2"
    ws.cell(row=1, column=1, value="Supplementary Table 2")
    ws.cell(row=2, column=1, value="Gene")
    ws.cell(row=2, column=2, value="Log2FC")
    ws.cell(row=2, column=3, value="p_value")
    genes = ["GENE_A", "GENE_B", "GENE_C", "GENE_D", "GENE_E"]
    for i, gene in enumerate(genes):
        ws.cell(row=3 + i, column=1, value=gene)
        ws.cell(row=3 + i, column=2, value=round(rng.uniform(-2, 2), 3))
        ws.cell(row=3 + i, column=3,
                value=round(rng.uniform(0.001, 0.05), 4))
    wb.save(str(path))
    wb.close()


def generate_placeholder_pdf(path: Path):
    """Generate a minimal valid PDF placeholder."""
    from io import BytesIO
    try:
        from pypdf import PdfWriter
        w = PdfWriter()
        w.add_blank_page(612, 792)
        with open(path, "wb") as f:
            w.write(f)
    except Exception:
        # Minimal PDF bytes fallback
        pdf = (
            b"%PDF-1.4\\n1 0 obj\\n<< /Type /Catalog /Pages 2 0 R >>\\n"
            b"endobj\\n2 0 obj\\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\\n"
            b"endobj\\n3 0 obj\\n<< /Type /Page /Parent 2 0 R "
            b"/MediaBox [0 0 612 792] >>\\nendobj\\n"
            b"xref\\n0 4\\n0000000000 65535 f \\n0000000009 00000 n \\n"
            b"0000000058 00000 n \\n0000000115 00000 n \\n"
            b"trailer\\n<< /Size 4 /Root 1 0 R >>\\n"
            b"startxref\\n190\\n%%%%EOF"
        )
        path.write_bytes(pdf)


def generate_paper_folder(
    root: Path,
    paper_id: str,
    case_type: str,
    seed: int,
):
    """Generate one synthetic paper folder with Source Data + ground truth."""
    folder = root / paper_id
    folder.mkdir(parents=True, exist_ok=True)

    generate_source_data_excel(
        folder / "Source Data Fig. 1.xlsx", paper_id, case_type, seed)
    generate_source_data_excel(
        folder / "Source Data Extended Data Fig. 1.xlsx",
        paper_id, case_type, seed + 10)
    generate_supplementary_tables(
        folder / "Supplementary Tables.xlsx", paper_id, seed)
    generate_placeholder_pdf(folder / "article.pdf")
    _generate_csv(folder, paper_id, case_type, seed)

    expected = _compute_expected_flags(case_type)
    ground_truth = {
        "paper_id": paper_id,
        "case_type": case_type,
        "inserted_anomalies": expected["inserted"],
        "expected_high_confidence_flags": expected["high"],
        "expected_medium_confidence_flags": expected["medium"],
        "expected_low_confidence_flags": expected["low"],
    }
    with open(folder / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(ground_truth, f, indent=2)


def _compute_expected_flags(case_type: str) -> dict:
    mapping = {
        "clean": {"inserted": [], "high": 0, "medium": 0, "low": 0},
        "duplicate_vector": {
            "inserted": ["exact_duplicate_vector"],
            "high": 2, "medium": 0, "low": 0,
        },
        "constant_offset": {
            "inserted": ["constant_offset"],
            "high": 1, "medium": 1, "low": 0,
        },
        "constant_ratio": {
            "inserted": ["constant_ratio"],
            "high": 1, "medium": 1, "low": 0,
        },
        "sem_error": {
            "inserted": ["sem_sd_n_inconsistent"],
            "high": 1, "medium": 0, "low": 0,
        },
        "terminal_digit_anomaly": {
            "inserted": ["terminal_digit_anomaly"],
            "high": 0, "medium": 1, "low": 0,
        },
        "smooth_trend": {
            "inserted": ["smooth_trend"],
            "high": 0, "medium": 1, "low": 0,
        },
        "mixed": {
            "inserted": ["constant_offset", "duplicate_vector"],
            "high": 2, "medium": 1, "low": 0,
        },
    }
    return mapping.get(case_type, mapping["clean"])



def _generate_csv(folder, paper_id, case_type, seed):
    """Generate reliable CSV data that detectors can parse."""
    import csv
    import math
    import random
    import numpy as np
    rng = np.random.default_rng(seed)
    csv_path = folder / "data.csv"
    rows = []
    if case_type == "duplicate_vector":
        vec = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        for i, v in enumerate(vec):
            rows.append([paper_id, "fig1", "A", f"x{i}", v, "", "", ""])
            rows.append([paper_id, "fig1", "B", f"x{i}", v, "", "", ""])
    elif case_type == "constant_offset":
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        for i, v in enumerate(vec_a):
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", v, "", "", ""])
            rows.append([paper_id, "fig1", "treat", f"x{i}", round(v + 8.5, 2), "", "", ""])
    elif case_type == "constant_ratio":
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        for i, v in enumerate(vec_a):
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", v, "", "", ""])
            rows.append([paper_id, "fig1", "treat", f"x{i}", round(v * 2.5, 2), "", "", ""])
    elif case_type == "sem_error":
        for i in range(6):
            sd = round(rng.uniform(0.5, 2.0), 2)
            n = random.choice([3, 4, 5])
            correct_sem = round(sd / math.sqrt(n), 3)
            wrong_sem = round(correct_sem * random.uniform(1.5, 3.0), 3)
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", round(rng.uniform(10, 40), 2), sd, wrong_sem, n])
    elif case_type == "terminal_digit_anomaly":
        for i in range(30):
            choices = [0, 0, 0, 0, 5, 5, 5, 5, 5]
            v = float(random.choice(choices)) + random.randint(10, 100)
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", v, "", "", ""])
    elif case_type == "smooth_trend":
        for i in range(8):
            v = round(1.0 + 2.0 * i + 0.5 * i * i, 2)
            rows.append([paper_id, "fig1", "ctrl", f"dose_{i}", v, "", "", ""])
    elif case_type == "mixed":
        vec_a = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        for i, v in enumerate(vec_a):
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", v, "", "", ""])
            rows.append([paper_id, "fig1", "treat", f"x{i}", round(v + 8.5, 2), "", "", ""])
        vec = [round(rng.uniform(5, 50), 2) for _ in range(6)]
        for i, v in enumerate(vec):
            rows.append([paper_id, "fig2", "A", f"x{i}", v, "", "", ""])
            rows.append([paper_id, "fig2", "B", f"x{i}", v, "", "", ""])
    else:
        for i in range(6):
            rows.append([paper_id, "fig1", "ctrl", f"x{i}", round(rng.uniform(5, 50), 2), 1.0, round(1.0 / math.sqrt(3), 3), 3])
            rows.append([paper_id, "fig1", "treat", f"x{i}", round(rng.uniform(5, 50), 2), 1.2, round(1.2 / math.sqrt(4), 3), 4])
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "figure_id", "group", "x_label", "y_value", "sd", "sem", "n"])
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic paper batch for fraud_screen testing.")
    parser.add_argument("--out", default="data/synthetic_batch_001",
                        help="Output directory")
    parser.add_argument("--num-papers", type=int, default=20,
                        help="Number of synthetic papers")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed")
    args = parser.parse_args()

    root = Path(args.out)
    root.mkdir(parents=True, exist_ok=True)
    rng = _rng(args.seed)

    for idx in range(1, args.num_papers + 1):
        paper_id = f"synthetic_paper_{idx:03d}"
        case_type = CASE_TYPES[idx % len(CASE_TYPES)]
        seed = args.seed + idx * 100
        generate_paper_folder(root, paper_id, case_type, seed)
        print(f"  {paper_id}: {case_type}")

    # Write batch manifest
    manifest_path = root / "synthetic_manifest.csv"
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "case_type", "folder"])
        for idx in range(1, args.num_papers + 1):
            paper_id = f"synthetic_paper_{idx:03d}"
            case_type = CASE_TYPES[idx % len(CASE_TYPES)]
            w.writerow([paper_id, case_type, str(root / paper_id)])
    print(f"\\nGenerated {args.num_papers} synthetic papers in {root}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
