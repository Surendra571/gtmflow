from datetime import UTC, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, Field

ProvenanceType = Literal["verified", "inferred", "unavailable"]


class EnrichmentTransientError(Exception):
    """Raised on transient provider errors (e.g. 429/5xx) that should be retried."""


class EnrichedField(BaseModel):
    value: str | int | list[str] | dict[str, str] | None = None
    provenance: ProvenanceType = "unavailable"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_url: str | None = None


class CompanyEnrichmentResult(BaseModel):
    provider: str
    fetched_at: datetime
    source_url: str | None = None
    description: EnrichedField = Field(default_factory=EnrichedField)
    industry: EnrichedField = Field(default_factory=EnrichedField)
    employee_count: EnrichedField = Field(default_factory=EnrichedField)
    headquarters: EnrichedField = Field(default_factory=EnrichedField)
    website: EnrichedField = Field(default_factory=EnrichedField)
    linkedin_url: EnrichedField = Field(default_factory=EnrichedField)
    technologies: EnrichedField = Field(default_factory=EnrichedField)
    hiring_indicators: EnrichedField = Field(default_factory=EnrichedField)
    expansion_indicators: EnrichedField = Field(default_factory=EnrichedField)
    funding_info: EnrichedField = Field(default_factory=EnrichedField)


class ContactEnrichmentResult(BaseModel):
    provider: str
    fetched_at: datetime
    source_url: str | None = None
    job_title: EnrichedField = Field(default_factory=EnrichedField)
    department: EnrichedField = Field(default_factory=EnrichedField)
    seniority: EnrichedField = Field(default_factory=EnrichedField)
    professional_profile_url: EnrichedField = Field(default_factory=EnrichedField)


class EnrichmentProvider(Protocol):
    """Swappable enrichment provider interface."""

    name: str

    def enrich_company(
        self,
        *,
        name: str,
        domain: str | None,
        website_url: str | None,
    ) -> CompanyEnrichmentResult: ...

    def enrich_contact(
        self,
        *,
        email: str | None,
        full_name: str | None,
        company_domain: str | None,
    ) -> ContactEnrichmentResult: ...


class DevMockEnrichmentProvider:
    """Development mock provider.

    Only returns fixture data for explicit '.example' dev domains; returns 'unavailable'
    for unknown companies instead of inventing company information.
    """

    name = "dev_mock_enrichment"

    def enrich_company(
        self,
        *,
        name: str,
        domain: str | None,
        website_url: str | None,
    ) -> CompanyEnrichmentResult:
        now = datetime.now(UTC)
        norm = (domain or "").lower()
        if not norm.endswith(".example"):
            return CompanyEnrichmentResult(
                provider=self.name,
                fetched_at=now,
                source_url=website_url,
            )

        src = website_url or f"https://{norm}"
        return CompanyEnrichmentResult(
            provider=self.name,
            fetched_at=now,
            source_url=src,
            description=EnrichedField(
                value=f"{name} provides B2B cloud software and operational automation.",
                provenance="inferred",
                confidence=0.78,
                source_url=src,
            ),
            industry=EnrichedField(
                value="B2B SaaS",
                provenance="inferred",
                confidence=0.82,
                source_url=src,
            ),
            employee_count=EnrichedField(
                value=180,
                provenance="verified",
                confidence=0.92,
                source_url=f"https://linkedin.example/company/{norm.split('.')[0]}",
            ),
            headquarters=EnrichedField(
                value="Austin, United States",
                provenance="verified",
                confidence=0.90,
                source_url=src,
            ),
            website=EnrichedField(
                value=src,
                provenance="verified",
                confidence=0.98,
                source_url=src,
            ),
            linkedin_url=EnrichedField(
                value=f"https://linkedin.example/company/{norm.split('.')[0]}",
                provenance="verified",
                confidence=0.90,
            ),
            technologies=EnrichedField(
                value=["HubSpot", "PostgreSQL", "React"],
                provenance="inferred",
                confidence=0.75,
                source_url=src,
            ),
            hiring_indicators=EnrichedField(
                value=["Hiring Revenue Operations"],
                provenance="verified",
                confidence=0.88,
                source_url=f"{src}/careers",
            ),
            expansion_indicators=EnrichedField(
                value=["Enterprise outbound team growth"],
                provenance="inferred",
                confidence=0.70,
                source_url=src,
            ),
            funding_info=EnrichedField(
                value=None,
                provenance="unavailable",
                confidence=0.0,
            ),
        )

    def enrich_contact(
        self,
        *,
        email: str | None,
        full_name: str | None,
        company_domain: str | None,
    ) -> ContactEnrichmentResult:
        now = datetime.now(UTC)
        if not email or not email.endswith(".example"):
            return ContactEnrichmentResult(provider=self.name, fetched_at=now)
        slug = (full_name or "contact").lower().replace(" ", "-")
        profile_url = f"https://linkedin.example/in/{slug}"
        return ContactEnrichmentResult(
            provider=self.name,
            fetched_at=now,
            source_url=profile_url,
            job_title=EnrichedField(
                value="VP of Revenue Operations", provenance="verified", confidence=0.9
            ),
            department=EnrichedField(value="Revenue", provenance="inferred", confidence=0.85),
            seniority=EnrichedField(value="VP", provenance="inferred", confidence=0.88),
            professional_profile_url=EnrichedField(
                value=profile_url,
                provenance="verified",
                confidence=0.9,
            ),
        )


class ExternalHttpEnrichmentProvider:
    """Real provider interface stub for future Clearbit/PDL/Apollo integration."""

    name = "external_http_enrichment"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def enrich_company(
        self,
        *,
        name: str,
        domain: str | None,
        website_url: str | None,
    ) -> CompanyEnrichmentResult:
        if not self.api_key:
            raise NotImplementedError("No external enrichment API key configured.")
        raise NotImplementedError("Live external enrichment HTTP client not yet wired.")

    def enrich_contact(
        self,
        *,
        email: str | None,
        full_name: str | None,
        company_domain: str | None,
    ) -> ContactEnrichmentResult:
        if not self.api_key:
            raise NotImplementedError("No external enrichment API key configured.")
        raise NotImplementedError("Live external enrichment HTTP client not yet wired.")
