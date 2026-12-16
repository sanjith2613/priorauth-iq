"""One normalized record for every document, whatever service extracted it.

Document Intelligence, Content Understanding and the offline parser all return different
shapes. Normalizing to one schema means the criteria engine, graph and agents never care which
provider ran.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

REQUIRED_FIELDS = {
    "pa_request": ["request_id", "member_id", "provider_id", "org_id", "cpt_code", "icd10_code", "urgency", "received_at"],
    "clinical_note": ["request_id", "member_id", "facts"],
    "additional_info": ["request_id", "member_id", "facts"],
    "unknown": ["request_id"],
}
REVIEW_THRESHOLD = 0.8  # below this share of required fields, a person must check the document


@dataclass
class ExtractedDoc:
    doc_id: str
    file_name: str
    doc_type: str = "unknown"
    request_id: str | None = None
    member_id: str | None = None
    provider_id: str | None = None
    org_id: str | None = None
    cpt_code: str | None = None
    icd10_code: str | None = None
    urgency: str | None = None
    received_at: str | None = None
    facts: dict = field(default_factory=dict)  # clinical facts, e.g. {"conservative_weeks": 8}
    provider: str = "local"
    confidence: float = 0.0
    needs_review: bool = False
    content: str = ""
    notes: list[str] = field(default_factory=list)

    def score(self) -> "ExtractedDoc":
        """Confidence = share of the fields this document type must have that were found."""
        req = REQUIRED_FIELDS.get(self.doc_type, REQUIRED_FIELDS["unknown"])
        found = sum(1 for f in req if getattr(self, f) not in (None, "", {}))
        self.confidence = round(found / len(req), 2)
        self.needs_review = self.confidence < REVIEW_THRESHOLD
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ExtractedDoc":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
