"""
Crustdata Buyer Enrichment Test Script for DuesZero

Run locally: source venv/bin/activate && python test_crustdata_buyer.py
"""

import os
import json
import re
from pathlib import Path
from datetime import datetime


def test_extract_company_name():
    """Test company name extraction from invoice text."""
    from app.integrations.crustdata_buyer import CrustdataBuyerService
    
    service = CrustdataBuyerService()
    
    # Test cases
    test_invoices = [
        {
            "name": "Bill To pattern",
            "text": "INVOICE #123\nBill To: ABC Pvt Ltd\n123 Main Street\nMumbai 400001\nTotal: ₹50,000",
        },
        {
            "name": "Sold To pattern",
            "text": "SELLER: XYZ Manufacturing\nBUYER: PQR Industries\nInvoice Date: 2024-01-15",
        },
        {
            "name": "No company name",
            "text": "INVOICE\nDate: 2024-01-15\nAmount: ₹50,000\n\nTerms: Net 30",
        },
    ]
    
    for test in test_invoices:
        extracted = service.extract_company_name_from_invoice(test["text"])
        print(f"{test['name']}: '{extracted}'")


def test_verify_company():
    """Test company verification logic."""
    from app.integrations.crustdata_buyer import CrustdataBuyerService
    
    service = CrustdataBuyerService()
    
    # Test verification
    result = service.verify_company_match("Tata Motors", expected_location="India")
    print(f"\nTata Motors verification: valid={result['valid']}, confidence={result['confidence']}")
    print(f"  Best match: {result.get('best_match')}")
    print(f"  Reasons: {result.get('reasons')}")


def test_industry_location():
    """Test industry/location lookup."""
    from app.integrations.crustdata_buyer import CrustdataBuyerService
    
    service = CrustdataBuyerService()
    
    result = service.get_company_industry_location("Tata Motors")
    print(f"\nTata Motors industry/location: {result}")


def test_enrich_buyer():
    """Test buyer enrichment workflow."""
    from app.services.buyer_enrichment_service import get_buyer_enrichment_service
    
    service = get_buyer_enrichment_service()
    
    # Test invoice text with buyer name
    invoice_text = "INVOICE #DZ-2024-001\nBill To: ACME Manufacturing Pvt Ltd\n123 Industrial Area\nBangalore 560001\nGST: 29ABCDE1234F1Z5\nTotal: ₹75,000"
    
    result = service.enrich_buyer_from_invoice({
        "invoice_id": "INV-001",
        "invoice_text": invoice_text,
        "invoice_number": "DZ-2024-001",
    })
    
    print(f"\nBuyer enrichment result: success={result.get('success')}")
    if result.get("success"):
        print(f"  Buyer name: {result.get('buyer_name')}")
        print(f"  Matched company: {result.get('matched_company')}")
        print(f"  Verification valid: {result.get('verification', {}).get('valid')}")
        print(f"  Enrichment industry: {result.get('enrichment', {}).get('industry')}")
        print(f"  Cached: {result.get('cached')}")


if __name__ == "__main__":
    print("=== Testing Company Name Extraction ===")
    test_extract_company_name()
    
    print("\n=== Testing Company Verification ===")
    test_verify_company()
    
    print("\n=== Testing Industry/Location Lookup ===")
    test_industry_location()
    
    print("\n=== Testing Buyer Enrichment Workflow ===")
    test_enrich_buyer()
    
    print("\n=== All tests complete ===")
