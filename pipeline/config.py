"""Central configuration and official UK government/ONS data source registry."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR: Path = REPO_ROOT / "db" / "migrations"
DEFAULT_DATA_DIR: Path = REPO_ROOT / "data"
DEFAULT_SQLITE_PATH: Path = DEFAULT_DATA_DIR / "uk_atlas.db"

HTTP_USER_AGENT: str = (
    "UKMigrationHousingAtlas/1.0 (+https://github.com/uk-migration-housing-atlas; public-data-etl)"
)
HTTP_TIMEOUT_SECONDS: float = 30.0

# 11 Official UK Government, ONS, Police & NHS Landing URLs
SMALL_BOATS_URL = (
    "https://www.gov.uk/government/publications/"
    "migrants-detected-crossing-the-english-channel-in-small-boats"
)
IMMIGRATION_STATS_URL = (
    "https://www.gov.uk/government/statistical-data-sets/"
    "immigration-system-statistics-data-tables"
)
POLICE_UK_DOCS_URL = "https://data.police.uk/docs/"
POLICE_UK_DATA_URL = "https://data.police.uk/data/"
HMO_CKAN_SEARCH_URL = (
    "https://www.data.gov.uk/api/3/action/package_search?q=HMO+register"
)
MHCLG_HOMELESSNESS_URL = (
    "https://www.gov.uk/government/collections/homelessness-statistics"
)
ONS_GEOPORTAL_URL = "https://geoportal.statistics.gov.uk/"
ONS_NOMIS_HELP_URL = "https://www.nomisweb.co.uk/api/v01/help"
ENGLISH_IMD_URL = (
    "https://www.gov.uk/government/collections/english-indices-of-deprivation"
)
HOME_OFFICE_ANNUAL_REPORTS_URL = (
    "https://www.gov.uk/government/collections/home-office-annual-reports-and-accounts"
)
FCDO_SID_URL = (
    "https://www.gov.uk/government/collections/"
    "statistics-on-international-development"
)
NHS_GP_WORKFORCE_URL = (
    "https://digital.nhs.uk/data-and-information/publications/statistical/"
    "general-and-personal-medical-services"
)


@dataclass(frozen=True)
class SourceDefinition:
    source_key: str
    source_title: str
    source_url: str
    update_frequency: str
    methodology_note: str
    secondary_url: str | None = None


OFFICIAL_SOURCES: dict[str, SourceDefinition] = {
    "home_office_small_boats": SourceDefinition(
        source_key="home_office_small_boats",
        source_title="Home Office: Migrants detected crossing the English Channel in small boats",
        source_url=SMALL_BOATS_URL,
        update_frequency="Daily / Weekly provisional updates",
        methodology_note=(
            "Daily detections of migrants arriving in the UK by small boat across the "
            "English Channel, plus French-prevented crossing counts where published. "
            "Figures are provisional until reconciled in quarterly Immigration System Statistics."
        ),
    ),
    "home_office_immigration_stats": SourceDefinition(
        source_key="home_office_immigration_stats",
        source_title="Home Office: Immigration System Statistics Quarterly Data Tables (Irr_D01, Asy_D01, Asy_D03, Asy_D11, Ret_D01)",
        source_url=IMMIGRATION_STATS_URL,
        update_frequency="Quarterly",
        methodology_note=(
            "Reconciled Home Office quarterly ODS tables covering irregular migration "
            "demographics (Irr_D01), asylum applications and initial decisions (Asy_D01), "
            "backlog awaiting decision (Asy_D03), Section 95/98/4 asylum support by Local "
            "Authority (Asy_D11), and enforced/voluntary returns (Ret_D01)."
        ),
    ),
    "police_uk_crime": SourceDefinition(
        source_key="police_uk_crime",
        source_title="data.police.uk: Street-Level Recorded Crime Statistics",
        source_url=POLICE_UK_DATA_URL,
        secondary_url=POLICE_UK_DOCS_URL,
        update_frequency="Monthly",
        methodology_note=(
            "Recorded street-level crime counts published by Home Office / Police UK, "
            "aggregated by Local Authority District and normalised per 1,000 residents "
            "using ONS mid-year population estimates. Note: Police Scotland is not "
            "included in data.police.uk bulk archives; where Scottish figures appear in "
            "snapshots they are clearly benchmarked from Police Scotland / Scottish "
            "Government recorded crime bulletins."
        ),
    ),
    "data_gov_uk_hmo_registers": SourceDefinition(
        source_key="data_gov_uk_hmo_registers",
        source_title="data.gov.uk / Local Councils: Public Registers of Licensed HMOs (GDPR-Redacted)",
        source_url=HMO_CKAN_SEARCH_URL,
        update_frequency="Periodic (council-dependent)",
        methodology_note=(
            "Publicly licensed Houses in Multiple Occupation (HMO) discovered via the "
            "data.gov.uk CKAN API and local council open-data registers. Strict UK GDPR "
            "redaction is applied prior to persistence: landlord names, licence-holder "
            "home addresses, emails, and phone numbers are stripped at ingestion."
        ),
    ),
    "mhclg_homelessness": SourceDefinition(
        source_key="mhclg_homelessness",
        source_title="MHCLG: Statutory Homelessness Live Tables (H-CLIC)",
        source_url=MHCLG_HOMELESSNESS_URL,
        update_frequency="Quarterly",
        methodology_note=(
            "Statutory homelessness assessments, households owed a prevention or relief "
            "duty per 1,000 households, and households in temporary accommodation by "
            "Local Authority."
        ),
    ),
    "ons_geography": SourceDefinition(
        source_key="ons_geography",
        source_title="ONS Open Geography Portal: Local Authority Districts (LAD) & ONS Postcode Directory (ONSPD)",
        source_url=ONS_GEOPORTAL_URL,
        update_frequency="Quarterly (ONSPD) / Annual (Boundaries)",
        methodology_note=(
            "Official ONS 9-character Local Authority District codes, simplified WGS84 "
            "GeoJSON boundaries, centroids, mid-year population estimates, and postcode-"
            "to-LAD lookup with historical boundary merger canonicalisation."
        ),
    ),
    "ons_nomis_census": SourceDefinition(
        source_key="ons_nomis_census",
        source_title="ONS Nomis API: Census 2021 Demography, Religion & Country of Birth",
        source_url=ONS_NOMIS_HELP_URL,
        update_frequency="Decennial (Census 2021) / Annual (Population & Migration)",
        methodology_note=(
            "ONS Nomis statistical API providing Census 2021 usual-resident distributions "
            "by religion and country of birth (UK-born vs non-UK-born) alongside national "
            "long-term international net migration series."
        ),
    ),
    "mhclg_english_imd": SourceDefinition(
        source_key="mhclg_english_imd",
        source_title="MHCLG: English Indices of Deprivation (IMD)",
        source_url=ENGLISH_IMD_URL,
        update_frequency="Periodic (2019 / latest release)",
        methodology_note=(
            "English Indices of Multiple Deprivation (IMD) average score and national "
            "decile (1 = most deprived, 10 = least deprived). Strictly England-only; "
            "Scotland (SIMD), Wales (WIMD), and Northern Ireland (NIMDM) use separate "
            "non-comparable indices and are intentionally left NULL for English IMD."
        ),
    ),
    "home_office_annual_accounts": SourceDefinition(
        source_key="home_office_annual_accounts",
        source_title="Home Office: Annual Report and Accounts (Asylum Support & Operations Expenditure)",
        source_url=HOME_OFFICE_ANNUAL_REPORTS_URL,
        update_frequency="Annual",
        methodology_note=(
            "Audited Home Office annual expenditure on asylum support, contingency "
            "accommodation, and asylum operations in £ millions (nominal)."
        ),
    ),
    "fcdo_international_development": SourceDefinition(
        source_key="fcdo_international_development",
        source_title="FCDO: Statistics on International Development (In-Donor Refugee Costs ODA)",
        source_url=FCDO_SID_URL,
        update_frequency="Annual",
        methodology_note=(
            "Official Development Assistance (ODA) spent on in-donor refugee costs in "
            "the UK, reported annually by the Foreign, Commonwealth & Development Office "
            "under OECD-DAC rules (£ millions)."
        ),
    ),
    "nhs_digital_gp_workforce": SourceDefinition(
        source_key="nhs_digital_gp_workforce",
        source_title="NHS England / NHS Digital: General Practice Workforce Statistics",
        source_url=NHS_GP_WORKFORCE_URL,
        update_frequency="Monthly",
        methodology_note=(
            "Registered patients per full-time equivalent (FTE) qualified GP mapped from "
            "Sub-ICB / PCN footprints to English Local Authority Districts. Published for "
            "England by NHS England; devolved nations report separately."
        ),
    ),
}


def get_database_url() -> str | None:
    url = os.environ.get("DATABASE_URL", "").strip()
    return url or None


def get_sqlite_path() -> Path:
    custom = os.environ.get("SQLITE_DB_PATH", "").strip()
    if custom:
        return Path(custom).expanduser().resolve()
    return DEFAULT_SQLITE_PATH
