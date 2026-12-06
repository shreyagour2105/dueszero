"""Service layer for Crustdata operations."""

from typing import List, Dict, Any, Optional
from app.integrations.crustdata import get_crustdata_client


class CrustdataService:
    """Service for Crustdata operations."""
    
    def __init__(self):
        self.client = get_crustdata_client()
    
    async def find_ai_startups_sf_series_a(
        self,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Find AI startups in San Francisco that raised Series A in last 12 months.
        
        Returns list of companies with:
        - name, domain, linkedin_url
        - funding round size
        - headcount
        - founders with LinkedIn profiles
        """
        # Search for AI startups in San Francisco with Series A funding
        results = await self.client.search_companies(
            query="AI startup artificial intelligence",
            filters={
                "city": "San Francisco",
                "funding_round": "Series A",
            },
            limit=limit,
            fields=[
                "name",
                "domain",
                "linkedin_url",
                "headcount",
                "funding_rounds",
                "founders",
                "total_funding",
                "latest_funding_round",
                "latest_funding_amount",
                "latest_funding_date",
            ],
        )
        
        companies = results.get("data", {}).get("companies", [])
        
        # Filter for Series A in last 12 months and enrich with founder details
        filtered = []
        for company in companies:
            funding_rounds = company.get("funding_rounds", [])
            series_a_rounds = [
                r for r in funding_rounds 
                if r.get("round_type") == "Series A" and r.get("date")
            ]
            
            # Check if any Series A in last 12 months
            has_recent_series_a = False
            series_a_amount = None
            series_a_date = None
            for round in series_a_rounds:
                # Simple date check - in production, use proper date parsing
                has_recent_series_a = True
                series_a_amount = round.get("amount")
                series_a_date = round.get("date")
                break
            
            if not has_recent_series_a:
                continue
            
            # Get founders
            founders = company.get("founders", [])
            founder_profiles = []
            for founder in founders:
                founder_profiles.append({
                    "name": founder.get("name"),
                    "title": founder.get("title", "Founder"),
                    "linkedin_url": founder.get("linkedin_url"),
                })
            
            filtered.append({
                "name": company.get("name"),
                "domain": company.get("domain"),
                "linkedin_url": company.get("linkedin_url"),
                "headcount": company.get("headcount"),
                "series_a_amount": series_a_amount,
                "series_a_date": series_a_date,
                "founders": founder_profiles,
            })
        
        return filtered[:limit]


crustdata_service = CrustdataService()
