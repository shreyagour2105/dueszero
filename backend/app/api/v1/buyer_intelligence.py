"""Buyer Intelligence API endpoints for DuesZero."""

from fastapi import APIRouter, Body, HTTPException
from typing import Optional

from app.services.buyer_enrichment_service import get_buyer_enrichment_service, BuyerEnrichmentService
from app import store
from app.engine import auth

router = APIRouter(prefix="/buyer", dependencies=[auth.CurrentUser], tags=["Buyer Intelligence"])


@router.post("/enrich-from-invoice")
async def enrich_buyer_from_invoice(
    invoice_id: str = Body(..., description="Invoice ID to enrich from"),
    invoice_text: str = Body(..., description="Full invoice text for buyer extraction"),
    invoice_number: str = Body("", description="Invoice number"),
    user=auth.CurrentUser,
) -> dict:
    """
    Enrich buyer company from invoice using Crustdata API.
    
    Extracts buyer company name from invoice text and searches Crustdata
    for matching company data including industry, location, and business intelligence.
    """
    if not store.invoices.get(invoice_id, user["org_id"]):
        raise HTTPException(status_code=404, detail="invoice not found")
    service = get_buyer_enrichment_service()

    # Try to extract buyer name from invoice text
    buyer_name = service.extract_company_name_from_invoice(invoice_text, invoice_number)
    
    if not buyer_name:
        raise HTTPException(
            status_code=400,
            detail="Could not extract buyer company name from invoice. "
                    "Please ensure the invoice text contains the buyer company name.",
        )
    
    # Enrich using Crustdata
    result = await service.enrich_buyer_from_invoice({
        "invoice_id": invoice_id,
        "invoice_text": invoice_text,
        "invoice_number": invoice_number,
        "extracted_buyer_name": buyer_name,
    })
    
    if not result.get("success"):
        raise HTTPException(
            status_code=422,
            detail=result.get("error", "Buyer enrichment failed"),
        )
    
    return {
        "success": True,
        "buyer_name": result.get("buyer_name"),
        "matched_company": result.get("matched_company"),
        "verification": result.get("verification"),
        "enrichment": result.get("enrichment"),
        "cached": result.get("cached", False),
        "retrieved_at": result.get("retrieved_at"),
    }


@router.post("/verify-match")
def verify_company_match(
    company_name: str = Body(..., description="Company name to verify"),
    expected_location: Optional[str] = Body(None, description="Expected location (e.g., 'India')"),
    expected_industry: Optional[str] = Body(None, description="Expected industry (e.g., 'Manufacturing')"),
) -> dict:
    """
    Verify if a company match is valid and consistent.
    
    Used by the Planning Agent to validate company identities
    before developing recovery strategies.
    """
    service = get_buyer_enrichment_service()
    verification = service.crustdata_service.verify_company_match(company_name, expected_location, expected_industry)
    
    return {
        "company_name": company_name,
        "valid": verification.get("valid", False),
        "confidence": verification.get("confidence", 0),
        "best_match": verification.get("best_match"),
        "reasons": verification.get("reasons", []),
        "confidence_breakdown": verification.get("confidence_breakdown", {}),
    }


@router.post("/industry-location")
def get_industry_location(
    company_name: str = Body(..., description="Company name to look up"),
) -> dict:
    """
    Get quick industry and location summary for a buyer company.
    
    Used for dashboard display and initial validation.
    """
    service = get_buyer_enrichment_service()
    result = service.get_industry_location_summary(company_name)
    
    return {
        "company_name": company_name,
        "industry": result.get("industry", "Unknown"),
        "location": result.get("location", "Unknown"),
        "confidence": result.get("confidence", 0),
        "retrieved_at": result.get("retrieved_at"),
    }
