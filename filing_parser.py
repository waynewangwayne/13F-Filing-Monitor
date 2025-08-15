"""
13F Filing Parser
Parses SEC 13F-HR filing documents (XML/HTML) to extract holdings data
"""

import re
import logging
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import html
from bs4 import BeautifulSoup
import requests


@dataclass
class Holding:
    """Represents a single holding from a 13F filing"""
    cusip: str
    name: str
    ticker: Optional[str]
    shares: int
    value: int  # Value in dollars
    percent_of_portfolio: float
    investment_discretion: Optional[str] = None
    voting_authority_sole: Optional[int] = None
    voting_authority_shared: Optional[int] = None
    voting_authority_none: Optional[int] = None


@dataclass
class FilingInfo:
    """Metadata about a 13F filing"""
    institution_name: str
    cik: str
    filing_date: str
    period_end: str
    total_value: int
    total_holdings: int
    holdings: List[Holding]


class Filing13FParser:
    """Parser for 13F-HR filing documents"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Common patterns for parsing
        self.cusip_pattern = re.compile(r'[0-9A-Z]{9}')
        self.dollar_pattern = re.compile(r'\$?([0-9,]+(?:\.[0-9]{2})?)')
        self.shares_pattern = re.compile(r'([0-9,]+(?:\.[0-9]*)?)')
    
    def parse_filing_content(self, content: str, filing_metadata: Dict = None) -> Optional[FilingInfo]:
        """
        Parse 13F filing content (XML or HTML)
        
        Args:
            content: Raw filing content from SEC
            filing_metadata: Optional metadata about the filing
        
        Returns:
            FilingInfo object with parsed holdings data
        """
        try:
            # Detect if content is XML or HTML
            if content.strip().startswith('<?xml') or '<informationTable>' in content:
                return self._parse_xml_filing(content, filing_metadata)
            else:
                return self._parse_html_filing(content, filing_metadata)
                
        except Exception as e:
            self.logger.error(f"Failed to parse filing content: {e}")
            return None
    
    def _parse_xml_filing(self, xml_content: str, metadata: Dict = None) -> Optional[FilingInfo]:
        """Parse XML format 13F filing"""
        try:
            # Clean up common XML issues
            xml_content = self._clean_xml_content(xml_content)
            
            root = ET.fromstring(xml_content)
            
            # Extract filing metadata
            filing_info = self._extract_filing_metadata(root, metadata)
            
            # Find and parse the information table
            holdings = self._parse_information_table(root)
            
            if not holdings:
                self.logger.warning("No holdings found in XML filing")
                return None
            
            # Calculate portfolio statistics
            total_value = sum(holding.value for holding in holdings)
            
            # Update percentage of portfolio for each holding
            for holding in holdings:
                holding.percent_of_portfolio = (holding.value / total_value * 100) if total_value > 0 else 0
            
            return FilingInfo(
                institution_name=filing_info.get('institution_name', ''),
                cik=filing_info.get('cik', ''),
                filing_date=filing_info.get('filing_date', ''),
                period_end=filing_info.get('period_end', ''),
                total_value=total_value,
                total_holdings=len(holdings),
                holdings=holdings
            )
            
        except ET.ParseError as e:
            self.logger.error(f"XML parsing error: {e}")
            return None
        except Exception as e:
            self.logger.error(f"Error parsing XML filing: {e}")
            return None
    
    def _parse_html_filing(self, html_content: str, metadata: Dict = None) -> Optional[FilingInfo]:
        """Parse HTML format 13F filing"""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Extract filing metadata from HTML
            filing_info = self._extract_html_metadata(soup, metadata)
            
            # Find holdings table in HTML
            holdings = self._parse_html_holdings_table(soup)
            
            if not holdings:
                self.logger.warning("No holdings found in HTML filing")
                return None
            
            # Calculate portfolio statistics
            total_value = sum(holding.value for holding in holdings)
            
            # Update percentage of portfolio for each holding
            for holding in holdings:
                holding.percent_of_portfolio = (holding.value / total_value * 100) if total_value > 0 else 0
            
            return FilingInfo(
                institution_name=filing_info.get('institution_name', ''),
                cik=filing_info.get('cik', ''),
                filing_date=filing_info.get('filing_date', ''),
                period_end=filing_info.get('period_end', ''),
                total_value=total_value,
                total_holdings=len(holdings),
                holdings=holdings
            )
            
        except Exception as e:
            self.logger.error(f"Error parsing HTML filing: {e}")
            return None
    
    def _clean_xml_content(self, xml_content: str) -> str:
        """Clean and fix common XML issues"""
        # Remove BOM if present
        if xml_content.startswith('\ufeff'):
            xml_content = xml_content[1:]
        
        # Fix common namespace issues
        xml_content = xml_content.replace('xmlns=""', '')
        
        # Handle HTML entities
        xml_content = html.unescape(xml_content)
        
        return xml_content
    
    def _extract_filing_metadata(self, root: ET.Element, metadata: Dict = None) -> Dict:
        """Extract metadata from XML filing"""
        info = metadata or {}
        
        try:
            # Try to find header information
            header = root.find('.//headerData') or root.find('.//ns1:headerData', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            
            if header is not None:
                # Extract filer info
                filer_info = header.find('.//filerInfo') or header.find('.//ns1:filerInfo', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
                if filer_info is not None:
                    name_elem = filer_info.find('.//liveTestFlag') or filer_info.find('.//ns1:liveTestFlag', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
                    if name_elem is not None and name_elem.text:
                        info['institution_name'] = name_elem.text.strip()
                
                # Extract period info
                period_elem = header.find('.//reportCalendarOrQuarter') or header.find('.//ns1:reportCalendarOrQuarter', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
                if period_elem is not None and period_elem.text:
                    info['period_end'] = period_elem.text.strip()
            
        except Exception as e:
            self.logger.debug(f"Could not extract XML metadata: {e}")
        
        return info
    
    def _extract_html_metadata(self, soup: BeautifulSoup, metadata: Dict = None) -> Dict:
        """Extract metadata from HTML filing"""
        info = metadata or {}
        
        try:
            # Look for common metadata patterns in HTML
            
            # Institution name
            name_patterns = [
                soup.find('span', string=re.compile(r'COMPANY CONFORMED NAME:', re.I)),
                soup.find(string=re.compile(r'COMPANY CONFORMED NAME:', re.I))
            ]
            
            for pattern in name_patterns:
                if pattern:
                    # Try to find the name after the pattern
                    parent = pattern.parent if hasattr(pattern, 'parent') else pattern
                    text = parent.get_text() if parent else str(pattern)
                    match = re.search(r'COMPANY CONFORMED NAME:\s*(.+?)(?:\n|$)', text, re.I)
                    if match:
                        info['institution_name'] = match.group(1).strip()
                        break
            
            # Period end date
            period_patterns = [
                soup.find(string=re.compile(r'CONFORMED PERIOD OF REPORT:', re.I)),
                soup.find(string=re.compile(r'Period of Report:', re.I))
            ]
            
            for pattern in period_patterns:
                if pattern:
                    parent = pattern.parent if hasattr(pattern, 'parent') else pattern
                    text = parent.get_text() if parent else str(pattern)
                    match = re.search(r'PERIOD OF REPORT:\s*(\d{8})', text, re.I)
                    if match:
                        date_str = match.group(1)
                        # Convert YYYYMMDD to YYYY-MM-DD
                        if len(date_str) == 8:
                            info['period_end'] = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
                        break
            
        except Exception as e:
            self.logger.debug(f"Could not extract HTML metadata: {e}")
        
        return info
    
    def _parse_information_table(self, root: ET.Element) -> List[Holding]:
        """Parse holdings from XML information table"""
        holdings = []
        
        try:
            # Find information table
            info_table = root.find('.//informationTable') or root.find('.//ns1:informationTable', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            
            if info_table is None:
                self.logger.warning("Could not find informationTable in XML")
                return holdings
            
            # Parse each holding (infoTable entry)
            for info_entry in info_table.findall('.//infoTable') or info_table.findall('.//ns1:infoTable', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'}):
                holding = self._parse_xml_holding(info_entry)
                if holding:
                    holdings.append(holding)
            
        except Exception as e:
            self.logger.error(f"Error parsing information table: {e}")
        
        return holdings
    
    def _parse_xml_holding(self, info_entry: ET.Element) -> Optional[Holding]:
        """Parse a single holding from XML infoTable entry"""
        try:
            # Extract basic security info
            cusip_elem = info_entry.find('.//cusip') or info_entry.find('.//ns1:cusip', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            cusip = cusip_elem.text.strip() if cusip_elem is not None and cusip_elem.text else ""
            
            name_elem = info_entry.find('.//nameOfIssuer') or info_entry.find('.//ns1:nameOfIssuer', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            name = name_elem.text.strip() if name_elem is not None and name_elem.text else ""
            
            # Extract share and value data
            shares_elem = info_entry.find('.//sshPrnamt') or info_entry.find('.//ns1:sshPrnamt', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            shares = int(shares_elem.text.replace(',', '')) if shares_elem is not None and shares_elem.text else 0
            
            value_elem = info_entry.find('.//value') or info_entry.find('.//ns1:value', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            value = int(value_elem.text.replace(',', '')) * 1000 if value_elem is not None and value_elem.text else 0  # SEC values are in thousands
            
            # Extract voting authority data
            voting_sole = info_entry.find('.//votingAuthoritySole') or info_entry.find('.//ns1:votingAuthoritySole', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            voting_shared = info_entry.find('.//votingAuthorityShared') or info_entry.find('.//ns1:votingAuthorityShared', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            voting_none = info_entry.find('.//votingAuthorityNone') or info_entry.find('.//ns1:votingAuthorityNone', {'ns1': 'http://www.sec.gov/edgar/thirteenffiler'})
            
            if not cusip or not name or shares <= 0 or value <= 0:
                return None
            
            return Holding(
                cusip=cusip,
                name=name,
                ticker=None,  # Will be resolved later
                shares=shares,
                value=value,
                percent_of_portfolio=0.0,  # Will be calculated later
                voting_authority_sole=int(voting_sole.text.replace(',', '')) if voting_sole is not None and voting_sole.text else None,
                voting_authority_shared=int(voting_shared.text.replace(',', '')) if voting_shared is not None and voting_shared.text else None,
                voting_authority_none=int(voting_none.text.replace(',', '')) if voting_none is not None and voting_none.text else None
            )
            
        except Exception as e:
            self.logger.debug(f"Error parsing XML holding: {e}")
            return None
    
    def _parse_html_holdings_table(self, soup: BeautifulSoup) -> List[Holding]:
        """Parse holdings from HTML table"""
        holdings = []
        
        try:
            # Find the main holdings table
            # Look for table with headers like "NAME OF ISSUER", "CUSIP", etc.
            tables = soup.find_all('table')
            
            for table in tables:
                # Check if this looks like a holdings table
                header_text = table.get_text().upper()
                if 'CUSIP' in header_text and 'NAME OF ISSUER' in header_text and 'VALUE' in header_text:
                    holdings.extend(self._parse_html_table_rows(table))
                    break
            
        except Exception as e:
            self.logger.error(f"Error parsing HTML holdings table: {e}")
        
        return holdings
    
    def _parse_html_table_rows(self, table) -> List[Holding]:
        """Parse individual rows from HTML holdings table"""
        holdings = []
        
        try:
            rows = table.find_all('tr')
            
            # Find header row to identify column positions
            header_row = None
            for row in rows:
                text = row.get_text().upper()
                if 'CUSIP' in text and 'NAME OF ISSUER' in text:
                    header_row = row
                    break
            
            if not header_row:
                return holdings
            
            # Map column positions
            headers = [cell.get_text().strip().upper() for cell in header_row.find_all(['th', 'td'])]
            col_map = {}
            
            for i, header in enumerate(headers):
                if 'CUSIP' in header:
                    col_map['cusip'] = i
                elif 'NAME OF ISSUER' in header or 'ISSUER' in header:
                    col_map['name'] = i
                elif 'SHARES' in header or 'AMOUNT' in header:
                    col_map['shares'] = i
                elif 'VALUE' in header and 'MARKET' in header:
                    col_map['value'] = i
            
            # Parse data rows
            for row in rows:
                cells = row.find_all(['td', 'th'])
                if len(cells) < max(col_map.values()) + 1:
                    continue
                
                holding = self._parse_html_row_cells(cells, col_map)
                if holding:
                    holdings.append(holding)
        
        except Exception as e:
            self.logger.debug(f"Error parsing HTML table rows: {e}")
        
        return holdings
    
    def _parse_html_row_cells(self, cells, col_map: Dict) -> Optional[Holding]:
        """Parse a single HTML table row into a Holding"""
        try:
            if 'cusip' not in col_map or 'name' not in col_map:
                return None
            
            cusip = cells[col_map['cusip']].get_text().strip()
            name = cells[col_map['name']].get_text().strip()
            
            # Parse shares
            shares = 0
            if 'shares' in col_map and col_map['shares'] < len(cells):
                shares_text = cells[col_map['shares']].get_text().strip().replace(',', '')
                shares_match = self.shares_pattern.search(shares_text)
                if shares_match:
                    shares = int(float(shares_match.group(1)))
            
            # Parse value
            value = 0
            if 'value' in col_map and col_map['value'] < len(cells):
                value_text = cells[col_map['value']].get_text().strip().replace(',', '').replace('$', '')
                value_match = self.dollar_pattern.search(value_text)
                if value_match:
                    value = int(float(value_match.group(1)) * 1000)  # Convert to dollars if in thousands
            
            if not cusip or not name or shares <= 0 or value <= 0:
                return None
            
            return Holding(
                cusip=cusip,
                name=name,
                ticker=None,
                shares=shares,
                value=value,
                percent_of_portfolio=0.0
            )
            
        except Exception as e:
            self.logger.debug(f"Error parsing HTML row: {e}")
            return None


def main():
    """Test the filing parser"""
    logging.basicConfig(level=logging.INFO)
    
    parser = Filing13FParser()
    
    # Test with sample XML content (would normally come from SEC fetcher)
    print("Testing 13F Filing Parser...")
    print("Parser initialized successfully")
    
    # In practice, this would be used with content from sec_fetcher.py:
    # fetcher = SECFetcher()
    # filing_url = "..."
    # content = fetcher.get_filing_content(filing_url)
    # parsed_filing = parser.parse_filing_content(content)


if __name__ == "__main__":
    main()