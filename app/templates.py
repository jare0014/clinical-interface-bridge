"""AthenaPractice Clinical Interface Templates & Styling.

Backward-compatible facade preserving all public functions, classes,
and constants from modular components in app/templates/.

Faithfully implements the AthenaPractice clinical desktop layout
(blue left sidebar, top command ribbon, patient demographic banner,
clinical flowsheet, and HIE wire audit inspector) connected dynamically
to live HAPI FHIR and Mirth Connect MLLP channels.
"""

from app.templates.styles import CSS
from app.templates.layout import (
    render_shell,
    render_patient_banner,
)
from app.templates.flowsheet import (
    render_chart_summary_page,
    render_encounters_page,
    render_flowsheet_page,
    render_orders_page,
    render_referrals_page,
)
from app.templates.audit import (
    render_audit_page,
    render_engineering_page,
)
from app.templates.scheduling import render_scheduling_page
from app.templates.roi import render_roi_page

__all__ = [
    "CSS",
    "render_shell",
    "render_patient_banner",
    "render_chart_summary_page",
    "render_encounters_page",
    "render_flowsheet_page",
    "render_orders_page",
    "render_referrals_page",
    "render_scheduling_page",
    "render_roi_page",
    "render_audit_page",
    "render_engineering_page",
]
