"""Minnesota Statute § 144.292 Subd. 6 Fee Calculation Engine and Workplace Profile Auditing."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

try:
    from .constants import (
        DEFAULT_CONFIG_PATH,
        DEFAULT_WORKPLACE_PROFILES,
        HIPAA_ELECTRONIC_FLAT_FEE,
        MN_MAX_RETRIEVAL_FEE,
        MN_PAGE_FEE_TIER1_MAX,
        MN_PAGE_FEE_TIER2_MAX,
    )
    from .models import FeeCalculationResult
except ImportError:
    from constants import (
        DEFAULT_CONFIG_PATH,
        DEFAULT_WORKPLACE_PROFILES,
        HIPAA_ELECTRONIC_FLAT_FEE,
        MN_MAX_RETRIEVAL_FEE,
        MN_PAGE_FEE_TIER1_MAX,
        MN_PAGE_FEE_TIER2_MAX,
    )
    from models import FeeCalculationResult


def load_workplace_profiles(config_path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Load workplace fee schedule profiles with JSON config override support."""
    profiles = {k: dict(v) for k, v in DEFAULT_WORKPLACE_PROFILES.items()}
    path_to_try = config_path or DEFAULT_CONFIG_PATH
    if path_to_try and os.path.exists(path_to_try):
        try:
            with open(path_to_try, "r", encoding="utf-8") as f:
                custom = json.load(f)
                if isinstance(custom, dict):
                    for k, v in custom.items():
                        if isinstance(v, dict):
                            profiles[k.strip().upper()] = v
        except Exception:
            pass  # Fall back cleanly to defaults if custom config is malformed
    return profiles


def validate_workplace_profiles(
    profiles: Optional[Dict[str, Dict[str, Any]]] = None,
    config_path: Optional[str] = None,
) -> Dict[str, List[str]]:
    """Audit configured workplace profiles against statutory legal ceilings (Minn. Stat. § 144.292 & HIPAA).

    Returns a mapping of workplace profile names to statutory compliance warnings.
    """
    profs = profiles if profiles is not None else load_workplace_profiles(config_path)
    warnings: Dict[str, List[str]] = {}

    for name, prof in profs.items():
        if name == "STATUTORY":
            continue
        prof_warnings: List[str] = []

        # Check patient fees against HIPAA $6.50 safe harbor cap
        if not prof.get("patient_free", True):
            p_fee = float(prof.get("patient_fee", 0.0))
            if p_fee > HIPAA_ELECTRONIC_FLAT_FEE:
                prof_warnings.append(
                    f"Patient electronic record fee (${p_fee:.2f}) exceeds HIPAA Privacy Rule $6.50 safe harbor cap."
                )

        # Check no-records search fee against statutory base retrieval cap ($10.00)
        no_rec = float(prof.get("no_records_fee", 0.0))
        if no_rec > MN_MAX_RETRIEVAL_FEE:
            prof_warnings.append(
                f"No-records search fee (${no_rec:.2f}) exceeds statutory retrieval maximum (${MN_MAX_RETRIEVAL_FEE:.2f} per Minn. Stat. § 144.292 Subd. 6)."
            )

        # Check flat fee advisory for small page counts
        flat_fee = float(prof.get("third_party_flat_fee", 0.0))
        min_statutory = MN_MAX_RETRIEVAL_FEE + MN_PAGE_FEE_TIER1_MAX  # $11.56 for 1 page
        if flat_fee > min_statutory:
            prof_warnings.append(
                f"Third-party flat fee (${flat_fee:.2f}) exceeds statutory maximum for small requests "
                f"(e.g. $11.56 for 1 page). Runtime dynamic clamping to statutory ceiling is enforced."
            )

        if prof_warnings:
            warnings[name] = prof_warnings

    return warnings


def calculate_mn_statutory_fees(
    page_count: int,
    requestor_type: str,
    delivery_method: str = "Electronic / Portal",
    is_public_assistance_appeal: bool = False,
    postage_cost: float = 0.0,
    retrieval_fee: Optional[float] = None,
    tier1_rate: Optional[float] = None,
    tier2_rate: Optional[float] = None,
    no_records_found: bool = False,
    is_certified: bool = False,
    workplace_profile: Optional[str] = None,
    config_path: Optional[str] = None,
    clamp_to_statutory_ceiling: bool = False,
) -> FeeCalculationResult:
    """Calculate allowable copy charges under Minn. Stat. § 144.292 Subd. 6 or clinic profile.

    Supports dual-mode billing and statutory ceiling compliance:
    - STATUTORY: Minnesota Statute § 144.292 Subd. 6 legal maximum fee ceilings.
    - Workplace Overrides (e.g. ST_JUDE_CLINIC): Clinic-specific fee schedules (e.g., 100% complimentary
      patient access, commercial 3rd-party flat fee tiers, certification add-on fees,
      no-records search fees, zero postage).
    - Statutory Ceiling Guard: Automatically detects if a configured clinic fee exceeds the
      statutory maximum ceiling for the specific request, attaching compliance warnings and
      optionally clamping charges to prevent unlawful overbilling.
    """
    clean_type = requestor_type.strip().lower()
    clean_delivery = delivery_method.strip().lower()
    active_profile_key = (workplace_profile or os.getenv("ROI_WORKPLACE_PROFILE", "STATUTORY")).strip().upper()
    profiles = load_workplace_profiles(config_path)
    profile = profiles.get(active_profile_key, profiles.get("STATUTORY", {}))

    # Rule 1: Public Assistance / Social Security Appeal Statutory Waiver (Universal across all profiles)
    if is_public_assistance_appeal:
        return FeeCalculationResult(
            retrieval_fee=0.0,
            per_page_fee=0.0,
            postage_fee=0.0,
            total_fee=0.0,
            is_waived=True,
            waiver_reason="Statutory waiver per Minn. Stat. § 144.292 Subd. 6(c) (Public Assistance/Disability Appeal)",
            itemized_breakdown={"exemption": "MN_144_292_SUBD_6_C", "workplace_profile": active_profile_key},
            statutory_ceiling=0.0,
        )

    # Rule 2: Continuing Care Coordination (Universal across all profiles)
    if clean_type in ("continuing_care", "provider", "physician"):
        return FeeCalculationResult(
            retrieval_fee=0.0,
            per_page_fee=0.0,
            postage_fee=0.0,
            total_fee=0.0,
            is_waived=True,
            waiver_reason="Continuing clinical care coordination between healthcare providers",
            itemized_breakdown={"exemption": "CONTINUING_CARE", "workplace_profile": active_profile_key},
            statutory_ceiling=0.0,
        )

    # Branch A: Clinic Policy Workplace Override (e.g. ST_JUDE_CLINIC)
    if active_profile_key != "STATUTORY" and ("third_party_flat_fee" in profile or profile.get("patient_free")):
        # Patient record access: 100% complimentary clinic waiver
        if clean_type == "patient" and profile.get("patient_free", True):
            raw_res = FeeCalculationResult(
                retrieval_fee=0.0,
                per_page_fee=0.0,
                postage_fee=0.0,
                total_fee=0.0,
                is_waived=True,
                waiver_reason=f"{profile.get('name', active_profile_key)}: 100% complimentary patient record access",
                itemized_breakdown={
                    "rate_type": "PATIENT_COMPLIMENTARY_ACCESS",
                    "flat_fee": 0.0,
                    "workplace_profile": active_profile_key,
                },
            )
        else:
            # Commercial Third Parties (Insurance, Attorneys, Commercial Entities)
            flat_fee = float(profile.get("third_party_flat_fee", 20.00))
            cert_fee = float(profile.get("certification_fee", 20.00)) if is_certified else 0.0
            no_rec_fee = float(profile.get("no_records_fee", 10.00))
            charge_postage = bool(profile.get("charge_postage", False))
            postage = postage_cost if charge_postage else 0.0

            if no_records_found:
                raw_res = FeeCalculationResult(
                    retrieval_fee=round(no_rec_fee, 2),
                    per_page_fee=0.0,
                    postage_fee=0.0,
                    total_fee=round(no_rec_fee, 2),
                    is_waived=False,
                    waiver_reason=None,
                    itemized_breakdown={
                        "rate_type": "THIRD_PARTY_NO_RECORDS_SEARCH_FEE",
                        "flat_fee": round(no_rec_fee, 2),
                        "workplace_profile": active_profile_key,
                        "no_records_found": True,
                    },
                )
            else:
                total_due = flat_fee + cert_fee + postage
                raw_res = FeeCalculationResult(
                    retrieval_fee=round(flat_fee, 2),
                    per_page_fee=round(cert_fee, 2),
                    postage_fee=round(postage, 2),
                    total_fee=round(total_due, 2),
                    is_waived=False,
                    waiver_reason=None,
                    itemized_breakdown={
                        "rate_type": "THIRD_PARTY_FLAT_FEE",
                        "base_flat_fee": round(flat_fee, 2),
                        "is_certified": is_certified,
                        "certification_fee": round(cert_fee, 2),
                        "postage": round(postage, 2),
                        "delivery_method": delivery_method,
                        "workplace_profile": active_profile_key,
                        "no_records_found": False,
                    },
                )

        # Statutory Ceiling Verification Guard
        statutory_ref = calculate_mn_statutory_fees(
            page_count=page_count,
            requestor_type=requestor_type,
            delivery_method=delivery_method,
            is_public_assistance_appeal=is_public_assistance_appeal,
            postage_cost=postage_cost,
            retrieval_fee=retrieval_fee,
            tier1_rate=tier1_rate,
            tier2_rate=tier2_rate,
            no_records_found=no_records_found,
            is_certified=is_certified,
            workplace_profile="STATUTORY",
            config_path=config_path,
            clamp_to_statutory_ceiling=False,
        )
        stat_ceiling = statutory_ref.total_fee
        raw_res.statutory_ceiling = stat_ceiling
        raw_res.itemized_breakdown["statutory_ceiling"] = stat_ceiling

        if raw_res.total_fee > stat_ceiling:
            stat_warning = (
                f"COMPLIANCE WARNING: Configured {active_profile_key} fee (${raw_res.total_fee:.2f}) "
                f"exceeds Minnesota Statute § 144.292 maximum allowable ceiling (${stat_ceiling:.2f}) "
                f"for {page_count} page(s). Clinic billing policy cannot legally exceed state maximums."
            )
            raw_res.statutory_warning = stat_warning
            raw_res.itemized_breakdown["statutory_warning"] = stat_warning

            if clamp_to_statutory_ceiling:
                raw_res.itemized_breakdown["original_configured_fee"] = raw_res.total_fee
                raw_res.itemized_breakdown["clamped_to_statutory_ceiling"] = True
                raw_res.total_fee = stat_ceiling

        return raw_res

    # Branch B: Standard Minnesota Statutory Maximum (Minn. Stat. § 144.292 Subd. 6)
    # Rule 3: Patient Electronic Delivery (HIPAA Flat Fee Cap)
    if clean_type == "patient" and ("electronic" in clean_delivery or "portal" in clean_delivery or "email" in clean_delivery):
        flat_fee = min(HIPAA_ELECTRONIC_FLAT_FEE, 6.50)
        return FeeCalculationResult(
            retrieval_fee=0.0,
            per_page_fee=flat_fee,
            postage_fee=0.0,
            total_fee=flat_fee,
            is_waived=False,
            waiver_reason=None,
            itemized_breakdown={
                "rate_type": "HIPAA_PATIENT_ELECTRONIC_FLAT",
                "flat_fee": flat_fee,
                "workplace_profile": active_profile_key,
            },
            statutory_ceiling=flat_fee,
        )

    # Rule 4: Third-Party / Standard Commercial / Paper Rates
    base_retrieval = retrieval_fee if retrieval_fee is not None else MN_MAX_RETRIEVAL_FEE
    r_tier1 = tier1_rate if tier1_rate is not None else MN_PAGE_FEE_TIER1_MAX
    r_tier2 = tier2_rate if tier2_rate is not None else MN_PAGE_FEE_TIER2_MAX
    cert_addon = 20.00 if is_certified else 0.0

    if no_records_found:
        retrieval = 0.0 if clean_type == "patient" else base_retrieval
        return FeeCalculationResult(
            retrieval_fee=round(retrieval, 2),
            per_page_fee=0.0,
            postage_fee=0.0,
            total_fee=round(retrieval, 2),
            is_waived=False,
            waiver_reason=None,
            itemized_breakdown={
                "rate_type": "STATUTORY_NO_RECORDS_RETRIEVAL",
                "retrieval_fee": round(retrieval, 2),
                "workplace_profile": active_profile_key,
                "no_records_found": True,
            },
            statutory_ceiling=round(retrieval, 2),
        )

    pages = max(0, page_count)
    if pages <= 30:
        pages_t1 = pages
        pages_t2 = 0
    else:
        pages_t1 = 30
        pages_t2 = pages - 30

    fee_t1 = pages_t1 * r_tier1
    fee_t2 = pages_t2 * r_tier2
    per_page_total = fee_t1 + fee_t2 + cert_addon

    # Postage only applies if mailed
    postage = postage_cost if "mail" in clean_delivery or "paper" in clean_delivery else 0.0

    # If patient paper request, some clinics waive retrieval; statutory max permits it
    retrieval = 0.0 if clean_type == "patient" else base_retrieval
    total = retrieval + per_page_total + postage

    return FeeCalculationResult(
        retrieval_fee=round(retrieval, 2),
        per_page_fee=round(per_page_total, 2),
        postage_fee=round(postage, 2),
        total_fee=round(total, 2),
        is_waived=False,
        waiver_reason=None,
        itemized_breakdown={
            "retrieval_fee": round(retrieval, 2),
            "tier1_pages": pages_t1,
            "tier1_rate": r_tier1,
            "tier1_subtotal": round(fee_t1, 2),
            "tier2_pages": pages_t2,
            "tier2_rate": r_tier2,
            "tier2_subtotal": round(fee_t2, 2),
            "is_certified": is_certified,
            "certification_fee": round(cert_addon, 2),
            "postage": round(postage, 2),
            "delivery_method": delivery_method,
            "workplace_profile": active_profile_key,
            "no_records_found": no_records_found,
        },
        statutory_ceiling=round(total, 2),
    )
