"""
Buyer Enrichment Service for DuesZero.

Integrates with the invoice recovery workflow to enrich buyer company data
using Crustdata API. Extracts buyer information from uploaded invoices,
searches Crustdata for matching companies, and provides verification intelligence.
"""

import re
import json
from typing import Optional, Dict, Any, List
from asyncio import to_thread
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException

from app.integrations.crustdata_buyer import get_crustdata_buyer_service, CrustdataBuyerService


class BuyerEnrichmentService:
    """Service for buyer company enrichment in the DuesZero workflow."""
    
    def __init__(self):
        self.crustdata_service = get_crustdata_buyer_service()
    
    def extract_company_name_from_invoice(self, invoice_text: str, invoice_number: str = "") -> Optional[str]:
        """
        Extract buyer company name from invoice text.
        
        Looks for patterns like:
        - "Bill To: Company Name"
        - "Sold to: Company Name"
        - "From: Company Name"
        - Company name at the top of invoice
        """
        if not invoice_text:
            return None
        
        # Common invoice patterns for buyer/company info
        patterns = [
            r"(?:Bill To|Sold To|From|Bill To Party|Purchaser)[\s:]*([A-Za-z0-9\s&'\\-]+?)(?:\n|$)",
            r"(?:Remitter|Drawer)[\s:]*([A-Za-z0-9\s&'\\-]+?)(?:\n|$)",
            r"^([A-Z][A-Za-z0-9\s&'\\-]{2,30}(?:Pvt\.?Ltd|Limited|Inc|Corp|Co)[^\n]{0,50})",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, invoice_text, re.IGNORECASE | re.MULTILINE)
            if match:
                name = match.group(1).strip()
                # Filter out very short or very long names
                if 3 <= len(name) <= 80 and not any(
                    skip in name.lower() for skip in ['company', 'corp', 'inc', 'ltd', 'pvt']
                ):
                    return name
        
        # Fallback: try to find capitalized company-like names
        # Look for patterns like "XYZ Pvt Ltd" or "XYZ Limited" at line start
        lines = invoice_text.split('\n')
        for line in lines[:20]:  # First 20 lines
            line = line.strip()
            # Match company suffix patterns
            if re.search(r'[A-Z][A-Za-z]+\s*(?:Pvt\.?Ltd|Limited|Inc|Corp|Co)$', line):
                match = re.search(r'^([A-Z][A-Za-z0-9\s]{2,30}(?:Pvt\.?Ltd|Limited|Inc|Corp|Co))', line)
                if match:
                    return match.group(1).strip()
        
        return None
    
    async def enrich_buyer_from_invoice(self, invoice_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich buyer company from invoice data using Crustdata.
        
        Args:
            invoice_data: Dict with invoice fields including extracted buyer info
        
        Returns:
            Enriched buyer intelligence
        """
        buyer_name = invoice_data.get("extracted_buyer_name") or \
                    self.extract_company_name_from_invoice(
                        invoice_data.get("invoice_text", ""),
                        invoice_data.get("invoice_number", "")
                    )
        
        if not buyer_name:
            return {
                "success": False,
                "error": "Could not extract buyer company name from invoice",
                "buyer_name": None,
            }
        
        # Search Crustdata for the buyer company
        search_result = await to_thread(self.crustdata_service.search_company, buyer_name)
        
        if not search_result.get("success"):
            return {
                "success": False,
                "error": search_result.get("error", "Crustdata search failed"),
                "buyer_name": buyer_name,
            }
        
        companies = search_result.get("data", [])
        if not companies:
            return {
                "success": False,
                "error": "No companies found matching buyer name",
                "buyer_name": buyer_name,
            }
        
        # Verify and select best match
        verification = await to_thread(
            self.crustdata_service.verify_company_match, buyer_name,
            expected_location="India",  # MSMEs are India-focused
            expected_industry=None,  # Will be detected
        )
        
        # Select the best matching company
        best_match = None
        if verification.get("valid") and verification.get("best_match"):
            best_match = verification["best_match"]
        
        # If no good match, take the first result but mark as unverified
        if not best_match and companies:
            best_match = {
                "name": companies[0].get("name"),
                "domain": companies[0].get("domain"),
                "location": companies[0].get("location"),
                "industry": companies[0].get("industry"),
                "crustdata_id": companies[0].get("crustdata_id"),
            }
        
        # Enrich the best match for detailed intelligence
        enrichment_data = {}
        if best_match:
            enrichment_data = next(
                (company for company in companies if company["crustdata_id"] == best_match.get("crustdata_id")),
                {},
            )
        
        return {
            "success": True,
            "buyer_name": buyer_name,
            "matched_company": best_match,
            "verification": verification,
            "enrichment": enrichment_data,
            "search_result": search_result,
            "cached": search_result.get("cached", False),
            "retrieved_at": datetime.utcnow().isoformat(),
        }
    
    def get_industry_location_summary(self, company_name: str) -> Dict[str, Any]:
        """
        Get quick industry and location summary for a buyer company.
        
        Used for dashboard display and initial validation.
        """
        result = self.crustdata_service.get_company_industry_location(company_name)
        
        return {
            "company_name": company_name,
            "industry": result.get("industry", "Unknown"),
            "location": result.get("location", "Unknown"),
            "confidence": result.get("confidence", 0),
            "retrieved_at": datetime.utcnow().isoformat(),
        }


# Singleton instance
_buyer_enrichment_service: Optional[BuyerEnrichmentService] = None


def get_buyer_enrichment_service() -> BuyerEnrichmentService:
    """Get the buyer enrichment service singleton."""
    global _buyer_enrichment_service
    if _buyer_enrichment_service is None:
        _buyer_enrichment_service = BuyerEnrichmentService()
    return _buyer_enrichment_service
