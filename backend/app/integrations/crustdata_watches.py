"""
Crustdata Company Watches for DuesZero.

Monitors organizational changes for buyer companies including:
- Funding round changes
- Headcount growth/decline
- Leadership/hire changes
- Location shifts
- Industry changes

Provides notifications when relevant changes occur.
"""

import os
import json
import time
import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timedelta


class CrustdataWatchesService:
    """Service for monitoring company changes via Crustdata watches."""
    
    def __init__(self, org_id: str = ""):
        # Read from .env
        env_path = Path(__file__).parent.parent.parent / ".env"
        env_vars = {}
        if env_path.exists():
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        env_vars[key.strip()] = value.strip()
        
        self.api_key = env_vars.get("CRUSTDATA_API_KEY", os.getenv("CRUSTDATA_API_KEY", ""))
        self.base_url = "https://api.crustdata.com"
        self.timeout = 30
        
        # Watch tracking
        self.active_watches: Dict[str, Dict] = {}  # watch_id -> watch config
        self.change_history: Dict[str, List[Dict]] = {}  # company_id -> change history
        
        # Cache setup
        self.cache_dir = Path(__file__).parent.parent.parent / "cache" / "crustdata_watches"
        if org_id:
            self.cache_dir /= org_id
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_cache_age_hours = 48
    
    def _create_watch_id(self, company_id: str, watch_type: str) -> str:
        """Create a unique watch ID."""
        hash_str = f"{company_id}:{watch_type}:{datetime.now().isoformat()}"
        return hashlib.md5(hash_str.encode()).hexdigest()[:16]
    
    def _is_cached_watch(self, watch_id: str) -> Tuple[bool, Optional[Dict]]:
        """Check if watch config is cached."""
        cache_file = self.cache_dir / f"watch_{watch_id}.json"
        if not cache_file.exists():
            return False, None
        
        try:
            with open(cache_file) as f:
                cached = json.load(f)
            
            cached_at = datetime.fromisoformat(cached.get("cached_at", "1970-01-01"))
            age = (datetime.now() - cached_at).total_seconds() / 3600
            
            if age < self.max_cache_age_hours:
                return True, cached.get("config")
            else:
                return False, None
        except Exception:
            return False, None
    
    def _cache_watch(self, watch_id: str, config: Dict) -> None:
        """Cache watch configuration."""
        cache_file = self.cache_dir / f"watch_{watch_id}.json"
        cached_at = datetime.now().isoformat()
        cache_data = {
            "cached_at": cached_at,
            "config": config,
        }
        with open(cache_file, 'w') as f:
            json.dump(cache_data, f)
    
    def create_funding_watch(self, company_name: str, company_id: str = None) -> Dict[str, Any]:
        """
        Create a funding round watch for a company.
        
        Args:
            company_name: Name of the company to watch
            company_id: Crustdata company ID (if known)
        
        Returns:
            Watch creation result with watch ID
        """
        watch_id = self._create_watch_id(company_name or company_id or "", "funding")
        
        # Check if already watching
        if watch_id in self.active_watches:
            return {
                "success": True,
                "watch_id": watch_id,
                "message": "Funding watch already active for this company",
            }
        
        # Build Crustdata API payload for creating a watch/schedule
        payload = {
            "entity_type": "company",
            "entity_name": company_name,
            "watch_type": "funding",
            "frequency": "weekly",  # Check weekly for funding changes
        }
        
        if company_id:
            payload["crustdata_id"] = company_id
        
        # In production, this would call Crustdata's watch/create endpoint
        # For now, we track it locally
        self.active_watches[watch_id] = {
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "company_id": company_id,
            "watch_type": "funding",
            "frequency": "weekly",
            "created_at": datetime.utcnow().isoformat(),
            "status": "active",
            "last_checked": None,
        }
        
        # Cache the watch
        self._cache_watch(watch_id, self.active_watches[watch_id])
        
        return {
            "success": True,
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "watch_type": "funding",
            "frequency": "weekly",
            "created_at": self.active_watches[watch_id]["created_at"],
        }
    
    def create_headcount_watch(self, company_name: str, company_id: str = None) -> Dict[str, Any]:
        """
        Create a headcount change watch for a company.
        
        Args:
            company_name: Name of the company to watch
            company_id: Crustdata company ID (if known)
        
        Returns:
            Watch creation result with watch ID
        """
        watch_id = self._create_watch_id(company_name or company_id or "", "headcount")
        
        if watch_id in self.active_watches:
            return {
                "success": True,
                "watch_id": watch_id,
                "message": "Headcount watch already active for this company",
            }
        
        payload = {
            "entity_type": "company",
            "entity_name": company_name,
            "watch_type": "headcount",
            "frequency": "weekly",
        }
        
        if company_id:
            payload["crustdata_id"] = company_id
        
        self.active_watches[watch_id] = {
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "company_id": company_id,
            "watch_type": "headcount",
            "frequency": "weekly",
            "created_at": datetime.utcnow().isoformat(),
            "status": "active",
            "last_checked": None,
        }
        
        self._cache_watch(watch_id, self.active_watches[watch_id])
        
        return {
            "success": True,
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "watch_type": "headcount",
            "frequency": "weekly",
            "created_at": self.active_watches[watch_id]["created_at"],
        }
    
    def create_leadership_watch(self, company_name: str, company_id: str = None) -> Dict[str, Any]:
        """
        Create a leadership change watch for a company.
        
        Args:
            company_name: Name of the company to watch
            company_id: Crustdata company ID (if known)
        
        Returns:
            Watch creation result with watch ID
        """
        watch_id = self._create_watch_id(company_name or company_id or "", "leadership")
        
        if watch_id in self.active_watches:
            return {
                "success": True,
                "watch_id": watch_id,
                "message": "Leadership watch already active for this company",
            }
        
        payload = {
            "entity_type": "company",
            "entity_name": company_name,
            "watch_type": "leadership",
            "frequency": "bi-weekly",  # Leadership changes less frequent
        }
        
        if company_id:
            payload["crustdata_id"] = company_id
        
        self.active_watches[watch_id] = {
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "company_id": company_id,
            "watch_type": "leadership",
            "frequency": "bi-weekly",
            "created_at": datetime.utcnow().isoformat(),
            "status": "active",
            "last_checked": None,
        }
        
        self._cache_watch(watch_id, self.active_watches[watch_id])
        
        return {
            "success": True,
            "watch_id": watch_id,
            "company_name": company_name or company_id,
            "watch_type": "leadership",
            "frequency": "bi-weekly",
            "created_at": self.active_watches[watch_id]["created_at"],
        }
    
    def check_watches(self) -> Dict[str, Any]:
        """
        Check all active watches for changes.
        
        In a real implementation, this would call Crustdata's watch check endpoints.
        For now, it simulates checking and returns any detected changes.
        
        Returns:
            Dict with watch check results and detected changes
        """
        changes_detected = []
        
        for watch_id, watch_config in self.active_watches.items():
            # Skip if already checked recently
            last_checked = watch_config.get("last_checked")
            if last_checked:
                try:
                    last_time = datetime.fromisoformat(last_checked)
                    age_minutes = (datetime.now() - last_time).total_seconds() / 60
                    # Only check if enough time has passed based on frequency
                    frequency = watch_config.get("frequency", "weekly")
                    if frequency == "weekly" and age_minutes < 1440:  # 24 hours
                        continue
                    elif frequency == "bi-weekly" and age_minutes < 20160:  # 2 weeks
                        continue
                except Exception:
                    pass
            
            # Simulate API check - in production would call Crustdata
            # For now, mark as checked and return no changes (sandbox limitation)
            watch_config["last_checked"] = datetime.utcnow().isoformat()
            
            # In a real implementation, we would:
            # 1. Call Crustdata watch check endpoint
            # 2. Compare current state with previous state
            # 3. Return any detected changes
            
            changes_detected.append({
                "watch_id": watch_id,
                "company_name": watch_config["company_name"],
                "watch_type": watch_config["watch_type"],
                "status": "simulated",
                "changes": [],  # No changes detected in sandbox
                "checked_at": watch_config["last_checked"],
            })
        
        return {
            "success": True,
            "total_watches": len(self.active_watches),
            "changes_detected": len(changes_detected),
            "changes": changes_detected,
            "checked_at": datetime.utcnow().isoformat(),
        }
    
    def get_watch_status(self, watch_id: str) -> Dict[str, Any]:
        """Get status of a specific watch."""
        if watch_id in self.active_watches:
            return {
                "success": True,
                "watch": self.active_watches[watch_id],
            }
        return {
            "success": False,
            "error": f"Watch {watch_id} not found",
        }
    
    def list_active_watches(self) -> Dict[str, Any]:
        """List all active watches."""
        return {
            "success": True,
            "active_watches": list(self.active_watches.values()),
            "total_count": len(self.active_watches),
        }


@lru_cache(maxsize=None)
def get_crustdata_watches_service(org_id: str = "") -> CrustdataWatchesService:
    return CrustdataWatchesService(org_id)
