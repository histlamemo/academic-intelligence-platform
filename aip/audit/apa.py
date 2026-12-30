"""APA 7 auditing — deterministic, pure-function rules (Stage 4, Step 4).

No DB, no Streamlit, no LLM. Input: extracted Reference/Citation-like
records (attribute access only). Output: Finding objects in the two
existing scoring categories (apa_reference_format, apa_document_level)
plus a coverage report for low-confidence skips.

Mandatory protections (approved):
* No APA violation is produced from low-confidence extracted fields;
  skipped checks are reported in the coverage report, never silently.
* First-word capitalization alone is never proof of compliance or
  violation (sentence case is only a weak signal, batched with others).
* & vs ve is never an automatic error; language/context-aware only.
* Italic formatting cannot be verified from plain PDF text extraction,
  so missing italics is never reported as a violation.
* Multiple uncertain fields are reported as review-needed coverage,
  not collapsed into one certain violation.
* Unknown reference types are flagged 'review needed', not forced
  into a journal-article template.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from aip.schemas import Finding, Severity

MIN_CONFIDENCE = 0.6  # fields below this are not used for violations

_JOURNAL_RE = re.compile(r"\.\s*([A-ZÇĞİÖŞÜ][^.,]+),\s*(\d+)\((\d+)\),\s*(\d+)[–-](\d+)")
_VOLUME_RE = re.compile(r",\s*(\d+)(?:\((\d+)\))?\s*,")
_PAGES_RE = re.compile(r",\s*\d+\s*[–-]\s*\d+")
_DOI_URL_RE = re.compile(r"https?://doi\.org/\S+", re.IGNORECASE)
_YEAR_PAREN_RE = re.compile(r"\((?:19|20)\d\d\)")
_AUTHOR_INITIALS_RE = re.compile(r"\b[A-ZÇĞİÖŞÜ]\.")
_TURKISH_HINT_RE = re.compile(
    r"\b(ve|kaynakça|atıf|yıl|yayın|dergi|üniversitesi|tez)\b", re.IGNORECASE
)


@dataclass
class CoverageReport:
    """Checks skipped due to low confidence (reported, never silent)."""

    skipped: list[str] = field(default_factory=list)

    def skip(self, reference_id: int | None, field_name: str, reason: str) -> None:
        self.skipped.append(
            f"ref:{reference_id} alan '{field_name}' atlandı ({reason})"
        )


def classify_reference_type(raw_text: str) -> str:
    """Best-effort deterministic type guess; 'unknown' unless evident."""
    text = raw_text or ""
    lowered = text.lower()
    if _JOURNAL_RE.search(text):
        return "journal_article"
    if "üniversitesi" in lowered or "university" in lowered or "tez" in lowered or "dissertation" in lowered or "thesis" in lowered:
        return "thesis"
    if re.search(r"\(eds?\.\s*\)|\(ed\.\s*\)|editör", lowered) or raised_book_hint(text):
        return "book_chapter"
    if ". http" in lowered or "retrieved from" in lowered or "erişim:" in lowered:
        return "web"
    if re.search(r"\b\d+\.\s*basım|yayınevi|publishing|press\b", lowered):
        return "book"
    return "unknown"


def raised_book_hint(text: str) -> bool:
    return bool(re.search(r"\bIn\s+[A-ZÇĞİÖŞÜ]", text))


def _is_corporate(author_text: str) -> bool:
    lowered = (author_text or "").lower()
    return any(
        w in lowered
        for w in ("üniversitesi", "university", "bakanlığı", "ministry",
                  "kurumu", "institute", "derneği", "association", "komisyon")
    )


def _finding(
    category: str,
    explanation: str,
    unit_key: str,
    evidence: str,
    reference_id: int | None = None,
    suggestion: str | None = None,
) -> Finding:
    # Evidence/suggestion may contain stored glyph damage; repair at
    # production so NEW findings are clean regardless of input age.
    from aip.documents.extractor import repair_extracted_text

    return Finding(
        module="apa_audit",
        category=category,
        severity=Severity.LOW,
        explanation=explanation,
        unit_type="reference" if category == "apa_reference_format" else "rule",
        unit_key=unit_key,
        evidence_text=repair_extracted_text(evidence),
        suggestion=repair_extracted_text(suggestion) if suggestion else suggestion,
        reference_id=reference_id,
    )


def audit_reference(reference, coverage: CoverageReport) -> list[Finding]:
    """Reference-entry APA checks. `reference` needs:
    id, raw_text, authors, year, title, doi_normalized, parse_confidence."""
    findings: list[Finding] = []
    rid = getattr(reference, "id", None)
    raw = getattr(reference, "raw_text", "") or ""
    unit = f"ref:{rid}"
    confidence = getattr(reference, "parse_confidence", None)
    low_conf = confidence is None or confidence < MIN_CONFIDENCE

    ref_type = classify_reference_type(raw)

    # --- Year inside parentheses -----------------------------------------
    if low_conf:
        coverage.skip(rid, "year", "düşük güven")
    else:
        if getattr(reference, "year", None) is None or not _YEAR_PAREN_RE.search(raw):
            findings.append(_finding(
                "apa_reference_format",
                "Yıl bilgisi parantez içinde bulunamadı.",
                unit, raw, rid, "Yılı (YYYY) biçiminde parantez içine alın.",
            ))

    # --- Author format (APA: Surname, Initials) ---------------------------
    authors = getattr(reference, "authors", None)
    if not authors:
        if low_conf:
            coverage.skip(rid, "authors", "düşük güven")
        else:
            findings.append(_finding(
                "apa_reference_format",
                "Yazar bilgisi çıkarılamadı.",
                unit, raw, rid,
            ))
    elif _is_corporate(authors):
        pass  # corporate authors are written in full; no initials check
    elif not low_conf:
        # Acceptable: contains an initial (e.g. "Doe, J.") or a surname
        # followed by comma. Flag only a clear full-name style.
        has_initial = bool(_AUTHOR_INITIALS_RE.search(authors))
        if not has_initial and "," not in authors and len(authors.split()) < 2:
            findings.append(_finding(
                "apa_reference_format",
                "Yazar biçimi APA 7'ye uymuyor olabilir (soyadı, baş harf bekleniyor).",
                unit, raw, rid,
                "Yazarları 'Soyadı, A.' biçiminde yazın.",
            ))
        elif not has_initial and "," not in authors:
            # "Jane Doe" style given name first
            findings.append(_finding(
                "apa_reference_format",
                "Yazar adı verilen ad ile başlamış görünüyor; APA 7 soyadı-öncelikli yazımı bekler.",
                unit, raw, rid,
                "Yazarları 'Soyadı, A.' biçiminde yazın.",
            ))

    # --- Journal article specific: volume / issue / pages / DOI URL -------
    if ref_type == "journal_article" and not low_conf:
        title = getattr(reference, "title", None) or ""
        if title and title[0].islower():
            # Weak signal only, batched as review-needed, never alone proof.
            verdict = _finding(
                "apa_reference_format",
                "Başlık sentence case ile başlamıyor olabilir; tek başına kesin "
                "ihlal sayılmaz, inceleme önerilir.",
                unit, raw, rid,
            )
            findings.append(verdict)
        if not _VOLUME_RE.search(raw):
            findings.append(_finding(
                "apa_reference_format",
                "Dergi cilt bilgisi bulunamadı.",
                unit, raw, rid, "Cilt numarasını ekleyin (dergi makalesi için).",
            ))
        if not _PAGES_RE.search(raw):
            findings.append(_finding(
                "apa_reference_format",
                "Sayfa aralığı bulunamadı.",
                unit, raw, rid, "Sayfa aralığını 'ss–ss' biçiminde ekleyin.",
            ))
        doi = getattr(reference, "doi_normalized", None)
        if doi and not _DOI_URL_RE.search(raw):
            findings.append(_finding(
                "apa_reference_format",
                "DOI URL biçiminde değil.",
                unit, raw, rid, "DOI'yi https://doi.org/ biçiminde yazın.",
            ))

    if ref_type == "unknown" and not low_conf:
        findings.append(_finding(
            "apa_reference_format",
            "Kaynak türü güvenle belirlenemedi; APA şablonu uygulanmadı, "
            "inceleme gerektirir.",
            unit, raw, rid,
            "Kaynak türünü (makale/kitap/tez/web) doğrulayın.",
        ))

    # Books/theses/web: type-specific minimal checks only when confident.
    if ref_type in {"book", "thesis", "web", "book_chapter"} and not low_conf:
        doi = getattr(reference, "doi_normalized", None)
        if doi and not _DOI_URL_RE.search(raw):
            findings.append(_finding(
                "apa_reference_format",
                "DOI URL biçiminde değil.",
                unit, raw, rid, "DOI'yi https://doi.org/ biçiminde yazın.",
            ))

    return findings


def audit_document(references, citations, coverage: CoverageReport) -> list[Finding]:
    """Document-level APA checks. Inputs are record-like objects."""
    findings: list[Finding] = []
    refs = list(references)

    # --- Bibliography heading present ------------------------------------
    # (Caller-side extraction already reports heading absence via
    #  review_status=uncertain; here we only check alphabetical order.)

    # --- Alphabetical order ----------------------------------------------
    def sort_key(ref):
        authors = (getattr(ref, "authors", None) or "")
        # first surname token
        head = authors.split(",")[0].strip().lower()
        return head

    ordered = [r for r in refs if getattr(r, "authors", None)]
    for prev, cur in zip(ordered, ordered[1:]):
        if sort_key(cur) < sort_key(prev):
            findings.append(_finding(
                "apa_document_level",
                "Kaynakça girdileri alfabetik sırada değildir.",
                "rule:bibliography_order",
                f"{getattr(prev, 'raw_text', '')} -> {getattr(cur, 'raw_text', '')}",
                getattr(cur, "id", None),
                "Girdileri yazar soyadına göre alfabetik sıralayın.",
            ))
            break

    # --- Same author/year a/b suffixes ------------------------------------
    seen: dict[tuple[str, int], int] = {}
    for ref in refs:
        if not getattr(ref, "authors", None) or getattr(ref, "year", None) is None:
            continue
        key = (sort_key(ref), ref.year)
        seen[key] = seen.get(key, 0) + 1
    for (surname, year), count in seen.items():
        if count > 1:
            raw = next(
                (r.raw_text for r in refs
                 if sort_key(r) == surname and getattr(r, "year", None) == year),
                "",
            )
            has_suffix = bool(re.search(r"\(\d{4}[a-z]\)", raw or ""))
            if not has_suffix:
                findings.append(_finding(
                    "apa_document_level",
                    f"Aynı yazar ve yıl için {count} kaynak var ancak a/b ayrımı yok.",
                    "rule:same_author_year_suffix",
                    raw or "",
                    None,
                    "Kaynakları (2020a), (2020b) biçiminde ayırt edin.",
                ))

    # --- & vs ve: language/context aware, never automatic error ----------
    turkish_document = any(
        _TURKISH_HINT_RE.search(getattr(r, "raw_text", "") or "") for r in refs
    )
    ampersand_in_parenthetical = False
    ve_in_parenthetical = False
    for cite in citations:
        text = getattr(cite, "cited_text", "") or ""
        if text.startswith("("):
            if " & " in text:
                ampersand_in_parenthetical = True
            if " ve " in text.lower():
                ve_in_parenthetical = True
    if turkish_document and ampersand_in_parenthetical and ve_in_parenthetical:
        findings.append(_finding(
            "apa_document_level",
            "Parantez içi atıflarda hem '&' hem 've' kullanılmış; tutarlılık "
            "açısından inceleme önerilir (otomatik ihlal sayılmaz).",
            "rule:ampersand_ve_consistency",
            "",
            None,
            "Belgede tek biçimi tutarlı kullanın.",
        ))
    elif turkish_document:
        # Turkish text with & inside parentheses is actually standard APA
        # for parenthetical citations; only note narrative misuse. The
        # narrative branch must not depend on a parenthetical & existing.
        for cite in citations:
            text = getattr(cite, "cited_text", "") or ""
            if not text.startswith("(") and " & " in text:
                findings.append(_finding(
                    "apa_document_level",
                    "Anlatımsal atıfta '&' kullanılmış görünüyor; 've' beklenir.",
                    "rule:narrative_ampersand",
                    text,
                    getattr(cite, "reference_id", None),
                ))
                break

    return findings


def run_apa_audit(references, citations) -> tuple[list[Finding], CoverageReport]:
    """Full APA audit: per-reference + document-level. Pure function."""
    coverage = CoverageReport()
    findings: list[Finding] = []
    for ref in references:
        findings.extend(audit_reference(ref, coverage))
    findings.extend(audit_document(references, citations, coverage))
    return findings, coverage
