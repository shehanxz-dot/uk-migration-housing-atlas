"""Registry of modular UK official data connectors."""

from __future__ import annotations

from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    log_data_source,
    reconcile_spreadsheet_totals,
    scrape_download_links,
)
from pipeline.connectors.fiscal_costs import FiscalCostsConnector
from pipeline.connectors.hmo_registers import HMORegistersConnector
from pipeline.connectors.homelessness import HomelessnessConnector
from pipeline.connectors.imd_deprivation import IMDDeprivationConnector
from pipeline.connectors.immigration_stats import ImmigrationStatsConnector
from pipeline.connectors.nhs_workforce import NHSWorkforceConnector
from pipeline.connectors.ons_geography import ONSGeographyConnector, canonicalize_lad_code
from pipeline.connectors.ons_nomis import ONSNomisConnector
from pipeline.connectors.police_crime import PoliceCrimeConnector
from pipeline.connectors.small_boats import SmallBoatsConnector

CONNECTOR_REGISTRY: dict[str, type[BaseConnector]] = {
    "ons_geography": ONSGeographyConnector,
    "small_boats": SmallBoatsConnector,
    "immigration_stats": ImmigrationStatsConnector,
    "police_crime": PoliceCrimeConnector,
    "hmo_registers": HMORegistersConnector,
    "homelessness": HomelessnessConnector,
    "ons_nomis": ONSNomisConnector,
    "imd_deprivation": IMDDeprivationConnector,
    "fiscal_costs": FiscalCostsConnector,
    "nhs_workforce": NHSWorkforceConnector,
}

__all__ = [
    "BaseConnector",
    "CONNECTOR_REGISTRY",
    "FiscalCostsConnector",
    "HMORegistersConnector",
    "HomelessnessConnector",
    "IMDDeprivationConnector",
    "ImmigrationStatsConnector",
    "NHSWorkforceConnector",
    "ONSGeographyConnector",
    "ONSNomisConnector",
    "PoliceCrimeConnector",
    "SmallBoatsConnector",
    "canonicalize_lad_code",
    "compute_sha256",
    "log_data_source",
    "reconcile_spreadsheet_totals",
    "scrape_download_links",
]
