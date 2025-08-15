"""
SEC EDGAR Data Fetcher with Rate Limiting
Handles fetching 13F filings from SEC EDGAR database
"""

import requests
import time
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


class SECRateLimiter:
    """Rate limiter for SEC EDGAR API (10 requests per second)"""
    
    def __init__(self, max_requests_per_second: int = 10):
        self.max_requests = max_requests_per_second
        self.requests = []
    
    def wait_if_needed(self):
        """Wait if we've hit the rate limit"""
        now = time.time()
        # Remove requests older than 1 second
        self.requests = [req_time for req_time in self.requests if now - req_time < 1.0]
        
        if len(self.requests) >= self.max_requests:
            sleep_time = 1.0 - (now - self.requests[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
                self.requests = []
        
        self.requests.append(now)


class SECFetcher:
    """Fetches 13F filings from SEC EDGAR database"""
    
    def __init__(self, config: Dict = None):
        self.config = config or {
            'base_url': 'https://data.sec.gov',
            'user_agent': '13F-Monitor contact@example.com',
            'rate_limit_per_second': 10
        }
        
        self.rate_limiter = SECRateLimiter(self.config['rate_limit_per_second'])
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': self.config['user_agent'],
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip, deflate'
        })
        
        self.logger = logging.getLogger(__name__)
    
    def _make_request(self, url: str, params: Dict = None) -> requests.Response:
        """Make rate-limited request to SEC EDGAR"""
        self.rate_limiter.wait_if_needed()
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request failed for {url}: {e}")
            raise
    
    def get_company_filings(self, cik: str, form_type: str = '13F-HR', 
                          date_from: str = None, date_to: str = None) -> Dict:
        """
        Get filings for a specific company
        
        Args:
            cik: Central Index Key (10 digits, zero-padded)
            form_type: Type of filing (default: 13F-HR)
            date_from: Start date (YYYY-MM-DD)
            date_to: End date (YYYY-MM-DD)
        """
        # Ensure CIK is properly formatted (10 digits, zero-padded)
        cik_formatted = cik.zfill(10)
        
        url = f"{self.config['base_url']}/submissions/CIK{cik_formatted}.json"
        
        self.logger.info(f"Fetching filings for CIK {cik_formatted}")
        
        try:
            response = self._make_request(url)
            data = response.json()
            
            # Filter filings by form type and date range
            filtered_filings = self._filter_filings(
                data, form_type, date_from, date_to
            )
            
            return {
                'company_info': {
                    'name': data.get('name'),
                    'cik': data.get('cik'),
                    'ticker': data.get('tickers', [None])[0] if data.get('tickers') else None
                },
                'filings': filtered_filings
            }
            
        except Exception as e:
            self.logger.error(f"Failed to fetch filings for CIK {cik}: {e}")
            return {'company_info': {}, 'filings': []}
    
    def _filter_filings(self, data: Dict, form_type: str, 
                       date_from: str = None, date_to: str = None) -> List[Dict]:
        """Filter filings by type and date range"""
        filings = []
        recent_filings = data.get('filings', {}).get('recent', {})
        
        if not recent_filings:
            return filings
        
        forms = recent_filings.get('form', [])
        filing_dates = recent_filings.get('filingDate', [])
        accession_numbers = recent_filings.get('accessionNumber', [])
        primary_docs = recent_filings.get('primaryDocument', [])
        
        for i, (form, filing_date, accession, primary_doc) in enumerate(
            zip(forms, filing_dates, accession_numbers, primary_docs)
        ):
            if form != form_type:
                continue
            
            # Date filtering
            if date_from and filing_date < date_from:
                continue
            if date_to and filing_date > date_to:
                continue
            
            filing_info = {
                'form_type': form,
                'filing_date': filing_date,
                'accession_number': accession,
                'primary_document': primary_doc,
                'filing_url': self._build_filing_url(accession, primary_doc)
            }
            
            filings.append(filing_info)
        
        # Sort by filing date (most recent first)
        filings.sort(key=lambda x: x['filing_date'], reverse=True)
        return filings
    
    def _build_filing_url(self, accession_number: str, primary_document: str) -> str:
        """Build URL to access the filing document"""
        # Remove hyphens from accession number for URL
        accession_clean = accession_number.replace('-', '')
        return f"{self.config['base_url']}/Archives/edgar/data/{accession_clean}/{accession_number}/{primary_document}"
    
    def get_filing_content(self, filing_url: str) -> str:
        """Download the actual filing document content"""
        try:
            response = self._make_request(filing_url)
            return response.text
        except Exception as e:
            self.logger.error(f"Failed to fetch filing content from {filing_url}: {e}")
            return ""
    
    def check_for_new_filings(self, institutions: List[Dict], 
                            last_check_date: str = None) -> Dict[str, List[Dict]]:
        """
        Check for new 13F filings across multiple institutions
        
        Args:
            institutions: List of institution dicts with 'cik' and 'name'
            last_check_date: ISO date string (YYYY-MM-DD)
        
        Returns:
            Dict mapping CIK to list of new filings
        """
        if not last_check_date:
            # Default to 7 days ago
            last_check_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        new_filings = {}
        
        for institution in institutions:
            cik = institution['cik']
            name = institution['name']
            
            self.logger.info(f"Checking for new filings: {name} (CIK: {cik})")
            
            try:
                result = self.get_company_filings(
                    cik=cik,
                    form_type='13F-HR',
                    date_from=last_check_date
                )
                
                if result['filings']:
                    new_filings[cik] = {
                        'company_info': result['company_info'],
                        'filings': result['filings']
                    }
                    self.logger.info(f"Found {len(result['filings'])} new filings for {name}")
                
            except Exception as e:
                self.logger.error(f"Error checking filings for {name}: {e}")
                continue
        
        return new_filings
    
    def get_latest_filing_for_institution(self, cik: str) -> Optional[Dict]:
        """Get the most recent 13F filing for an institution"""
        result = self.get_company_filings(cik=cik, form_type='13F-HR')
        
        if result['filings']:
            latest_filing = result['filings'][0]  # Already sorted by date
            return {
                'company_info': result['company_info'],
                'filing': latest_filing
            }
        
        return None


def main():
    """Test the SEC fetcher with Berkshire Hathaway"""
    logging.basicConfig(level=logging.INFO)
    
    fetcher = SECFetcher()
    
    # Test with Berkshire Hathaway
    berkshire_cik = "0001067983"
    
    print("Testing SEC Fetcher...")
    print(f"Fetching recent 13F filings for Berkshire Hathaway (CIK: {berkshire_cik})")
    
    result = fetcher.get_company_filings(berkshire_cik, form_type='13F-HR')
    
    print(f"\nCompany: {result['company_info']['name']}")
    print(f"Recent 13F filings found: {len(result['filings'])}")
    
    for filing in result['filings'][:3]:  # Show first 3 filings
        print(f"  - {filing['filing_date']}: {filing['form_type']}")
        print(f"    URL: {filing['filing_url']}")


if __name__ == "__main__":
    main()