"""
Crustdata Buyer Enrichment Service for DuesZero.

Integrates Crustdata API to enrich buyer companies from invoices.
Provides company verification, industry location data, and business intelligence.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx

from app.integrations.crustdata import get_crustdata_client


class CrustdataBuyerService:
    """Service for enriching buyer company data using Crustdata API."""
    
    def __init__(self):
        # Cache setup
        self.cache_dir = Path(__file__).parent.parent.parent / "cache" / "crustdata"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_cache_age_hours = 24
        
    def _is_cached(self, cache_key: str) -> Tuple[bool, Optional[Dict]]:
        """Check if results are cached and not expired."""
        cache_file = self.cache_dir / f"{cache_key}.json"
        if not cache_file.exists():
            return False, None
        
        try:
            with open(cache_file) as f:
                cached = json.load(f)
            
            cached_at = datetime.fromisoformat(cached.get("cached_at", "1970-01-01"))
            age = (datetime.now() - cached_at).total_seconds() / 3600
            
            if age < self.max_cache_age_hours:
                return True, cached.get("data")
            else:
                # Expired
                return False, None
        except Exception:
            return False, None
    
    def _cache_result(self, cache_key: str, data: Dict) -> None:
        """Cache search results."""
        cache_file = self.cache_dir / f"{cache_key}.json"
        cached_at = datetime.now().isoformat()
        cache_data = {
            "cached_at": cached_at,
            "data": data,
        }
        with open(cache_file, 'w') as f:
            json.dump(cache_data, f)
    
    @staticmethod
    def _company(match: Dict) -> Dict[str, Any]:
        company = match.get("company_data") or {}
        basic = company.get("basic_info") or {}
        headcount = company.get("headcount") or {}
        funding = company.get("funding") or {}
        location = basic.get("headquarters") or basic.get("location") or ""
        if isinstance(location, dict):
            location = ", ".join(str(location[key]) for key in ("city", "state", "country") if location.get(key))
        return {
            "crustdata_id": company.get("crustdata_company_id"),
            "name": basic.get("name") or "",
            "domain": basic.get("primary_domain"),
            "website": basic.get("website"),
            "linkedin_url": basic.get("professional_network_url"),
            "headcount": headcount.get("total"),
            "industry": basic.get("industry") or "",
            "location": location,
            "total_funding": funding.get("total_investment_usd"),
            "latest_funding_round": funding.get("last_round_type"),
            "verified": (match.get("confidence_score") or 0) >= 0.8,
        }

    def search_company(self, company_name: str, filters: Optional[Dict] = None) -> Dict[str, Any]:
        cache_key = hashlib.sha256(f"company-enrich-v2025:{company_name}:{filters}".encode()).hexdigest()
        cached, cached_data = self._is_cached(cache_key)
        if cached and cached_data is not None:
            return {"success": True, "cached": True, "data": cached_data, "credits_used": 0}
        try:
            result = get_crustdata_client().enrich_company_sync(name=company_name)
        except (httpx.HTTPError, ValueError) as error:
            return {"success": False, "error": str(error), "cached": False}
        companies = [self._company(match) for group in result["data"] for match in group.get("matches") or []]
        for field in ("location", "industry"):
            value = (filters or {}).get(field)
            if value:
                companies = [company for company in companies
                             if str(value).casefold() in str(company.get(field) or "").casefold()]
        self._cache_result(cache_key, companies)
        return {"success": True, "cached": False, "data": companies, "credits_used": result["credits_used"]}

    def enrich_company(self, crustdata_id: str) -> Dict[str, Any]:
        try:
            result = get_crustdata_client().enrich_company_sync(company_id=int(crustdata_id))
        except (httpx.HTTPError, TypeError, ValueError) as error:
            return {"success": False, "error": str(error)}
        matches = [match for group in result["data"] for match in group.get("matches") or []]
        if not matches:
            return {"success": False, "error": "No company found for this Crustdata ID"}
        return {"success": True, "data": self._company(matches[0]), "credits_used": result["credits_used"]}

    def verify_company_match(self, company_name: str, expected_location: str = None, expected_industry: str = None) -> Dict[str, Any]:
        """
        Verify if a company match is valid and consistent.
        
        Args:
            company_name: Name to verify
            expected_location: Expected location (e.g., "India" or "Mumbai")
            expected_industry: Expected industry (e.g., "Manufacturing")
        
        Returns:
            Verification result with match confidence
        """
        search_result = self.search_company(company_name)
        
        if not search_result.get("success"):
            return {
                "valid": False,
                "confidence": 0,
                "reason": search_result.get("error", "Search failed"),
            }
        
        companies = search_result.get("data", [])
        if not companies:
            return {
                "valid": False,
                "confidence": 0,
                "reason": "No companies found matching name",
            }
        
        # Find best match
        best_match = None
        best_confidence = 0
        best_reasons = []
        
        for company in companies:
            confidence = 0
            reasons = []
            
            # Name match (exact = high, partial = medium, none = low)
            company_name_match = str(company.get("name") or "").lower()
            query_name = company_name.lower()
            
            if company_name_match == query_name:
                confidence += 50
                reasons.append("Exact name match")
            elif company_name_match and (query_name in company_name_match or company_name_match in query_name):
                confidence += 30
                reasons.append("Partial name match")
            
            # Location match
            if expected_location:
                company_location = str(company.get("location") or "").lower()
                if company_location and expected_location.lower() in company_location:
                    confidence += 25
                    reasons.append("Location match")
            
            # Industry match
            if expected_industry:
                company_industry = str(company.get("industry") or "").lower()
                if company_industry and expected_industry.lower() in company_industry:
                    confidence += 25
                    reasons.append("Industry match")
            
            if confidence > best_confidence:
                best_confidence = confidence
                best_match = company
                best_reasons = reasons
        
        # Threshold for valid match
        is_valid = best_confidence >= 40
        
        return {
            "valid": is_valid,
            "confidence": best_confidence,
            "best_match": best_match,
            "reasons": best_reasons,
            "confidence_breakdown": {
                "name": 50 if "Exact name match" in best_reasons else 30 if "Partial name match" in best_reasons else 0,
                "location": 25 if "Location match" in best_reasons else 0,
                "industry": 25 if "Industry match" in best_reasons else 0,
            } if best_match else {},
        }
    
    def get_company_industry_location(self, company_name: str) -> Dict[str, Any]:
        """
        Get industry and location for a company (lightweight lookup).
        
        Args:
            company_name: Company name to look up
        
        Returns:
            Dict with industry and location, or defaults if not found
        """
        search_result = self.search_company(company_name)
        
        if not search_result.get("success") or not search_result.get("data"):
            return {
                "industry": "Unknown",
                "location": "Unknown",
                "confidence": 0,
            }
        
        company = search_result["data"][0]
        
        return {
            "industry": company.get("industry") or "Unknown",
            "location": company.get("location") or "Unknown",
            "confidence": 80 if company.get("verified", False) else 50,
        }


# Singleton instance
_crustdata_buyer_service: Optional[CrustdataBuyerService] = None


def get_crustdata_buyer_service() -> CrustdataBuyerService:
    """Get or create the Crustdata buyer service singleton."""
    global _crustdata_buyer_service
    if _crustdata_buyer_service is None:
        _crustdata_buyer_service = CrustdataBuyerService()
    return _crustdata_buyer_service
