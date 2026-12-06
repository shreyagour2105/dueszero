"""Watches API endpoints for DuesZero."""

from fastapi import APIRouter, Body
from typing import Optional

from app.engine import auth
from app.integrations.crustdata_watches import get_crustdata_watches_service


router = APIRouter(prefix="/watches", tags=["Company Watches"])


@router.post("/create-funding-watch")
def create_funding_watch(
    company_name: str = Body(..., description="Company name to watch for funding changes"),
    company_id: Optional[str] = Body(None, description="Crustdata company ID (optional)"),
    user=auth.CurrentUser,
) -> dict:
    """
    Create a funding round watch for a company.
    
    Monitors the company for new funding rounds, round size changes,
    and valuation updates.
    """
    service = get_crustdata_watches_service(user["org_id"])
    result = service.create_funding_watch(company_name, company_id)
    return result


@router.post("/create-headcount-watch")
def create_headcount_watch(
    company_name: str = Body(..., description="Company name to watch for headcount changes"),
    company_id: Optional[str] = Body(None, description="Crustdata company ID (optional)"),
    user=auth.CurrentUser,
) -> dict:
    """
    Create a headcount change watch for a company.
    
    Monitors the company for headcount growth or decline,
    department changes, and hiring patterns.
    """
    service = get_crustdata_watches_service(user["org_id"])
    result = service.create_headcount_watch(company_name, company_id)
    return result


@router.post("/create-leadership-watch")
def create_leadership_watch(
    company_name: str = Body(..., description="Company name to watch for leadership changes"),
    company_id: Optional[str] = Body(None, description="Crustdata company ID (optional)"),
    user=auth.CurrentUser,
) -> dict:
    """
    Create a leadership change watch for a company.
    
    Monitors for new hires, departures, role changes,
    and executive appointments.
    """
    service = get_crustdata_watches_service(user["org_id"])
    result = service.create_leadership_watch(company_name, company_id)
    return result


@router.post("/check-watches")
def check_watches(user=auth.CurrentUser) -> dict:
    """
    Check all active watches for changes.
    
    Returns detected changes for all active company watches.
    Used by the Planning Agent to stay informed about
    buyer company changes that may affect recovery strategies.
    """
    service = get_crustdata_watches_service(user["org_id"])
    result = service.check_watches()
    return result


@router.post("/watch-status")
def watch_status(
    watch_id: str = Body(..., description="Watch ID to check status for"),
    user=auth.CurrentUser,
) -> dict:
    """
    Get status of a specific watch.
    
    Returns the current state of a watch including
    last checked time and any detected changes.
    """
    service = get_crustdata_watches_service(user["org_id"])
    result = service.get_watch_status(watch_id)
    return result


@router.post("/list-watches")
def list_watches(user=auth.CurrentUser) -> dict:
    """List all active watches."""
    service = get_crustdata_watches_service(user["org_id"])
    result = service.list_active_watches()
    return result
