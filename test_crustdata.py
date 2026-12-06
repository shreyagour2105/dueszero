"""
Crustdata API Integration Test Script

This script can be run in your local terminal to test the Crustdata integration.
Run: source venv/bin/activate && python test_crustdata.py
"""

import os
import json
import urllib.request
from pathlib import Path
from datetime import datetime, timedelta

def load_env():
    """Load API key from .env file."""
    env_path = Path(__file__).parent / "backend" / ".env"
    env_vars = {}
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    env_vars[key.strip()] = value.strip()
    return env_vars.get("CRUSTDATA_API_KEY", "")

def search_ai_startups_sf_series_a(crustdata_key):
    """
    Search for AI startups in San Francisco that raised Series A in last 12 months.
    
    Crustdata API: POST /v1/search/companies
    """
    url = "https://api.crustdata.com/v1/search/companies"
    
    # Calculate date from 12 months ago
    twelve_months_ago = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    
    payload = json.dumps({
        "query": "artificial intelligence startup",
        "limit": 10,
        "mode": "hybrid",
        "filters": {
            "city": "San Francisco",
            "funding_round": "Series A",
            "funding_date_from": twelve_months_ago,
        }
    }).encode("utf-8")
    
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {crustdata_key}",
            "Content-Type": "application/json",
        },
        method="POST"
    )
    
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode("utf-8"))
            return result, None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        return None, f"HTTP {e.code}: {body[:500]}"
    except Exception as e:
        return None, str(e)

def main():
    crustdata_key = load_env()
    if not crustdata_key:
        print("❌ CRUSTDATA_API_KEY not found in .env file")
        print("   Please add CRUSTDATA_API_KEY=your_key to backend/.env")
        return
    
    print(f"🔑 CRUSTDATA_API_KEY loaded: {crustdata_key[:10]}...")
    print(f"\n🔍 Searching for AI startups in San Francisco with Series A funding (last 12 months)...\n")
    
    result, error = search_ai_startups_sf_series_a(crustdata_key)
    
    if error:
        print(f"❌ Search error: {error}")
        return
    
    if not result or "data" not in result:
        print("❌ No results returned or unexpected response format")
        return
    
    companies = result.get("data", {}).get("companies", [])
    
    if not companies:
        print("📊 No AI startups found matching the criteria.")
        print("   Try adjusting the search filters or query.")
        return
    
    print(f"📋 Found {len(companies)} AI startup(s):\n")
    print(f"{'Name':<50} {'Headcount':<12} {'Series A Amount':<20} {'Founders':<40}")
    print("-" * 125)
    
    for company in companies[:10]:
        name = company.get("name", "N/A")
        headcount = company.get("headcount", "N/A")
        funding = company.get("latest_funding_round", {})
        series_a_amount = funding.get("amount", "N/A")
        series_a_date = funding.get("date", "N/A")
        
        # Extract founders
        founders = company.get("founders", [])
        founder_names = ", ".join([f.get("name", "Unknown") for f in founders[:3]])
        if len(founders) > 3:
            founder_names += f" +{len(founders)-3} more"
        
        # Truncate founder names
        founder_names = (founder_names[:37] + "...") if len(founder_names) > 40 else founder_names
        
        amount_str = f"${series_a_amount}" if series_a_amount and series_a_amount != "N/A" else "N/A"
        
        print(f"{name:<50} {str(headcount):<12} {amount_str:<20} {founder_names:<40}")
    
    print(f"\n💡 Tips:")
    print(f"   - Use Crustdata watches to monitor these companies for changes")
    print(f"   - Enrich specific records with emails, LinkedIn URLs, and tech stack")
    print(f"   - Request specific fields to reduce API costs (0.03 credits/result)")

if __name__ == "__main__":
    main()
