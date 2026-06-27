"""Column type classification for Source Data columns."""

from __future__ import annotations

import re


COLUMN_TYPE_PATTERNS: list[tuple[str, str, float]] = [
    # (column_type, regex_pattern, priority_low)
    ("coordinate_column", r"^(chr|seqnames|chromosome|chrom|contig|scaffold)$", 0.9),
    ("coordinate_column", r"^(start|end|position|pos|bp|base|location|loc|coord)$", 0.9),
    ("coordinate_column", r"^(start_hg19|end_hg19|start_hg38|end_hg38)$", 0.9),
    ("index_column", r"^(index|idx|row_id|id|rank|row_number|entry)$", 0.8),
    ("index_column", r"^(gene_id|protein_id|transcript_id|ensembl|entrez|uniprot)$", 0.8),
    ("index_column", r"^(probe|probe_id|probeset|target|query)$", 0.7),
    ("p_value_column", r"^(p[-_]?value|pval|p.val|pvalue|p$|adj.p|padj|q[-_]?value|qval|fdr)$", 0.9),
    ("p_value_column", r"^(p.adj|adjusted.*p|bonferroni|bh|by|fdr_corrected)$", 0.8),
    ("q_value_column", r"^(q[-_]?value|qval|q.val|local.*fdr)$", 0.8),
    ("fold_change_column", r"^(fold[-_]?change|fc|log2fc|logfc|log2_fc|log2.*fold|enrichment)$", 0.9),
    ("fold_change_column", r"^(ratio|diff|difference|delta|l2fc)$", 0.7),
    ("error_value_column", r"^(sd|std|stddev|standard_dev|standard.deviation)$", 0.9),
    ("error_value_column", r"^(sem|se|standard_error|error_bar)$", 0.9),
    ("error_value_column", r"^(ci_low|ci_high|ci_upper|ci_lower|conf_int|ci_95)$", 0.8),
    ("sample_id_column", r"^(sample|sample_id|subject|subject_id|donor|patient|replicate|bio_rep)$", 0.8),
    ("measurement_column", r"^(mean|avg|average|expression|intensity|abundance|count|value|signal)$", 0.6),
    ("measurement_column", r"^(rpkm|fpkm|tpm|cpm|norm_count|normalized)", 0.6),
    ("measurement_column", r"^(score|zscore|z_score|t_score|es|effect_size)$", 0.5),
    ("measurement_column", r"^(percent|percentage|fraction|rate|freq|frequency)$", 0.5),
    ("measurement_column", r"^(temperature|conc|dose|time|hr|hour|min|day|week)$", 0.5),
]


def classify_column(header: str) -> tuple[str, float]:
    """Classify a column by its header name.
    
    Returns (column_type, confidence).
    """
    h = header.strip().lower()
    h = re.sub(r"[_\s\-\.]+", "_", h)
    for ctype, pattern, conf in COLUMN_TYPE_PATTERNS:
        if re.match(pattern, h, re.IGNORECASE):
            return (ctype, conf)
    return ("unknown", 0.1)


def should_exclude_from_vector_checks(col_type: str) -> bool:
    """Return True if this column type should be excluded from vector checks."""
    return col_type in ("coordinate_column", "index_column", "rank_column",
                        "gene_id_column", "protein_id_column")
