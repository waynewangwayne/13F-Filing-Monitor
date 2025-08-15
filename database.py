"""
Database Storage System
Handles persistent storage of 13F filing data, analysis results, and tracking
"""

import sqlite3
import logging
import json
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from dataclasses import asdict
from contextlib import contextmanager
from filing_parser import FilingInfo, Holding
from position_comparator import ComparisonReport, PositionChange
from price_estimator import PriceEstimate


class Database:
    """SQLite database for storing 13F filing data and analysis results"""
    
    def __init__(self, db_path: str = "13f_monitor.db"):
        self.db_path = db_path
        self.logger = logging.getLogger(__name__)
        self._initialize_database()
    
    def _initialize_database(self):
        """Create database tables if they don't exist"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Institutions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS institutions (
                    cik TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    ticker TEXT,
                    description TEXT,
                    aum_billions REAL,
                    last_checked TIMESTAMP,
                    active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Filings metadata table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS filings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cik TEXT NOT NULL,
                    filing_date DATE NOT NULL,
                    period_end DATE NOT NULL,
                    filing_url TEXT,
                    accession_number TEXT UNIQUE,
                    total_value INTEGER,
                    total_holdings INTEGER,
                    processed BOOLEAN DEFAULT 0,
                    analysis_completed BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (cik) REFERENCES institutions(cik),
                    UNIQUE(cik, period_end)
                )
            """)
            
            # Holdings table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS holdings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filing_id INTEGER NOT NULL,
                    cusip TEXT NOT NULL,
                    name TEXT NOT NULL,
                    ticker TEXT,
                    shares INTEGER NOT NULL,
                    value INTEGER NOT NULL,
                    percent_of_portfolio REAL,
                    investment_discretion TEXT,
                    voting_authority_sole INTEGER,
                    voting_authority_shared INTEGER,
                    voting_authority_none INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (filing_id) REFERENCES filings(id),
                    UNIQUE(filing_id, cusip)
                )
            """)
            
            # Position changes table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS position_changes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    current_filing_id INTEGER NOT NULL,
                    previous_filing_id INTEGER,
                    cusip TEXT NOT NULL,
                    name TEXT NOT NULL,
                    ticker TEXT,
                    change_type TEXT NOT NULL,
                    previous_shares INTEGER DEFAULT 0,
                    current_shares INTEGER DEFAULT 0,
                    shares_change INTEGER,
                    shares_change_percent REAL,
                    previous_value INTEGER DEFAULT 0,
                    current_value INTEGER DEFAULT 0,
                    value_change INTEGER,
                    value_change_percent REAL,
                    current_portfolio_percent REAL,
                    previous_portfolio_percent REAL,
                    is_significant BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (current_filing_id) REFERENCES filings(id),
                    FOREIGN KEY (previous_filing_id) REFERENCES filings(id)
                )
            """)
            
            # Price estimates table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS price_estimates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    position_change_id INTEGER NOT NULL,
                    cusip TEXT NOT NULL,
                    ticker TEXT NOT NULL,
                    estimated_avg_price REAL NOT NULL,
                    current_price REAL,
                    quarter_start_price REAL,
                    quarter_end_price REAL,
                    quarter_high REAL,
                    quarter_low REAL,
                    volume_weighted_avg_price REAL,
                    unrealized_pnl REAL,
                    unrealized_pnl_percent REAL,
                    confidence_score REAL,
                    estimation_method TEXT,
                    price_momentum TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (position_change_id) REFERENCES position_changes(id),
                    UNIQUE(position_change_id, cusip)
                )
            """)
            
            # Analysis reports table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS analysis_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    current_filing_id INTEGER NOT NULL,
                    previous_filing_id INTEGER,
                    institution_name TEXT NOT NULL,
                    cik TEXT NOT NULL,
                    report_data TEXT NOT NULL,  -- JSON blob
                    alert_severity TEXT,
                    total_value_change INTEGER,
                    total_value_change_percent REAL,
                    holdings_count_change INTEGER,
                    new_positions_count INTEGER,
                    sold_positions_count INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (current_filing_id) REFERENCES filings(id),
                    FOREIGN KEY (previous_filing_id) REFERENCES filings(id)
                )
            """)
            
            # Monitoring log table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS monitoring_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    check_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    institutions_checked INTEGER,
                    new_filings_found INTEGER,
                    filings_processed INTEGER,
                    alerts_sent INTEGER,
                    errors_encountered INTEGER,
                    duration_seconds REAL,
                    notes TEXT
                )
            """)
            
            # Create indexes for better query performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_filings_cik_period ON filings(cik, period_end)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_holdings_filing_id ON holdings(filing_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_holdings_cusip ON holdings(cusip)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_position_changes_filing ON position_changes(current_filing_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_price_estimates_cusip ON price_estimates(cusip)")
            
            conn.commit()
            self.logger.info("Database initialized successfully")
    
    @contextmanager
    def _get_connection(self):
        """Get database connection with proper error handling"""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row  # Enable column access by name
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            self.logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def add_institution(self, cik: str, name: str, ticker: str = None, 
                       description: str = None, aum_billions: float = None) -> bool:
        """Add or update an institution to monitor"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO institutions 
                    (cik, name, ticker, description, aum_billions, last_checked)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (cik, name, ticker, description, aum_billions, datetime.now()))
                conn.commit()
                self.logger.info(f"Added/updated institution: {name} (CIK: {cik})")
                return True
        except Exception as e:
            self.logger.error(f"Failed to add institution {name}: {e}")
            return False
    
    def get_institutions(self, active_only: bool = True) -> List[Dict]:
        """Get list of institutions to monitor"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = "SELECT * FROM institutions"
                if active_only:
                    query += " WHERE active = 1"
                query += " ORDER BY name"
                
                cursor.execute(query)
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            self.logger.error(f"Failed to get institutions: {e}")
            return []
    
    def save_filing(self, filing_info: FilingInfo, filing_url: str = "", 
                   accession_number: str = "") -> Optional[int]:
        """Save filing information and return filing ID"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Insert filing metadata
                cursor.execute("""
                    INSERT OR REPLACE INTO filings 
                    (cik, filing_date, period_end, filing_url, accession_number, 
                     total_value, total_holdings, processed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """, (filing_info.cik, filing_info.filing_date, filing_info.period_end,
                      filing_url, accession_number, filing_info.total_value, 
                      filing_info.total_holdings))
                
                filing_id = cursor.lastrowid
                
                # Save holdings
                for holding in filing_info.holdings:
                    cursor.execute("""
                        INSERT OR REPLACE INTO holdings 
                        (filing_id, cusip, name, ticker, shares, value, percent_of_portfolio,
                         investment_discretion, voting_authority_sole, voting_authority_shared,
                         voting_authority_none)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (filing_id, holding.cusip, holding.name, holding.ticker,
                          holding.shares, holding.value, holding.percent_of_portfolio,
                          holding.investment_discretion, holding.voting_authority_sole,
                          holding.voting_authority_shared, holding.voting_authority_none))
                
                conn.commit()
                self.logger.info(f"Saved filing for {filing_info.institution_name}: {filing_info.period_end}")
                return filing_id
                
        except Exception as e:
            self.logger.error(f"Failed to save filing: {e}")
            return None
    
    def get_latest_filing(self, cik: str) -> Optional[Dict]:
        """Get the most recent filing for an institution"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM filings 
                    WHERE cik = ? AND processed = 1
                    ORDER BY period_end DESC 
                    LIMIT 1
                """, (cik,))
                
                row = cursor.fetchone()
                return dict(row) if row else None
                
        except Exception as e:
            self.logger.error(f"Failed to get latest filing for CIK {cik}: {e}")
            return None
    
    def get_filing_holdings(self, filing_id: int) -> List[Dict]:
        """Get holdings for a specific filing"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM holdings 
                    WHERE filing_id = ?
                    ORDER BY value DESC
                """, (filing_id,))
                
                return [dict(row) for row in cursor.fetchall()]
                
        except Exception as e:
            self.logger.error(f"Failed to get holdings for filing {filing_id}: {e}")
            return []
    
    def save_position_changes(self, comparison_report: ComparisonReport, 
                            current_filing_id: int, previous_filing_id: int = None) -> List[int]:
        """Save position changes and return list of change IDs"""
        try:
            change_ids = []
            
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Save all position changes
                all_changes = (
                    comparison_report.new_positions + 
                    comparison_report.sold_positions +
                    comparison_report.increased_positions +
                    comparison_report.decreased_positions +
                    comparison_report.unchanged_positions
                )
                
                for change in all_changes:
                    cursor.execute("""
                        INSERT INTO position_changes 
                        (current_filing_id, previous_filing_id, cusip, name, ticker,
                         change_type, previous_shares, current_shares, shares_change,
                         shares_change_percent, previous_value, current_value, value_change,
                         value_change_percent, current_portfolio_percent, previous_portfolio_percent,
                         is_significant)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        current_filing_id, previous_filing_id, change.cusip, change.name,
                        change.ticker, change.change_type.value, change.previous_shares,
                        change.current_shares, change.shares_change, change.shares_change_percent,
                        change.previous_value, change.current_value, change.value_change,
                        change.value_change_percent, change.current_percent_of_portfolio,
                        change.previous_percent_of_portfolio, change.is_significant
                    ))
                    
                    change_ids.append(cursor.lastrowid)
                
                conn.commit()
                self.logger.info(f"Saved {len(all_changes)} position changes")
                return change_ids
                
        except Exception as e:
            self.logger.error(f"Failed to save position changes: {e}")
            return []
    
    def save_price_estimates(self, price_estimates: Dict[str, PriceEstimate], 
                           position_change_ids: List[int]) -> bool:
        """Save price estimates linked to position changes"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Create a mapping from CUSIP to position change ID
                cursor.execute("""
                    SELECT id, cusip FROM position_changes 
                    WHERE id IN ({})
                """.format(','.join('?' * len(position_change_ids))), position_change_ids)
                
                cusip_to_change_id = {row['cusip']: row['id'] for row in cursor.fetchall()}
                
                # Save price estimates
                for cusip, estimate in price_estimates.items():
                    if cusip in cusip_to_change_id:
                        cursor.execute("""
                            INSERT OR REPLACE INTO price_estimates 
                            (position_change_id, cusip, ticker, estimated_avg_price, current_price,
                             quarter_start_price, quarter_end_price, quarter_high, quarter_low,
                             volume_weighted_avg_price, unrealized_pnl, unrealized_pnl_percent,
                             confidence_score, estimation_method, price_momentum)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            cusip_to_change_id[cusip], estimate.cusip, estimate.ticker,
                            estimate.estimated_avg_price, estimate.current_price,
                            estimate.quarter_start_price, estimate.quarter_end_price,
                            estimate.quarter_high, estimate.quarter_low,
                            estimate.volume_weighted_avg_price, estimate.unrealized_pnl,
                            estimate.unrealized_pnl_percent, estimate.confidence_score,
                            estimate.estimation_method, estimate.price_momentum
                        ))
                
                conn.commit()
                self.logger.info(f"Saved {len(price_estimates)} price estimates")
                return True
                
        except Exception as e:
            self.logger.error(f"Failed to save price estimates: {e}")
            return False
    
    def save_analysis_report(self, report_data: Dict, current_filing_id: int, 
                           previous_filing_id: int = None) -> Optional[int]:
        """Save complete analysis report"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Extract key metrics from report
                exec_summary = report_data.get('executive_summary', {})
                portfolio_change = exec_summary.get('portfolio_value', {})
                activity = exec_summary.get('activity_summary', {})
                
                cursor.execute("""
                    INSERT INTO analysis_reports 
                    (current_filing_id, previous_filing_id, institution_name, cik,
                     report_data, alert_severity, total_value_change, total_value_change_percent,
                     holdings_count_change, new_positions_count, sold_positions_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    current_filing_id, previous_filing_id, 
                    report_data['report_metadata']['institution_name'],
                    report_data['report_metadata']['cik'],
                    json.dumps(report_data), 
                    report_data.get('alerts', [{}])[0].get('severity', 'low') if report_data.get('alerts') else 'low',
                    self._parse_currency_value(portfolio_change.get('change', '0')),
                    portfolio_change.get('change_percent', 0),
                    exec_summary.get('holdings_count', {}).get('change', 0),
                    activity.get('new_positions', {}).get('count', 0),
                    activity.get('sold_positions', {}).get('count', 0)
                ))
                
                report_id = cursor.lastrowid
                conn.commit()
                
                self.logger.info(f"Saved analysis report (ID: {report_id})")
                return report_id
                
        except Exception as e:
            self.logger.error(f"Failed to save analysis report: {e}")
            return None
    
    def log_monitoring_run(self, institutions_checked: int, new_filings_found: int,
                         filings_processed: int, alerts_sent: int, errors_encountered: int,
                         duration_seconds: float, notes: str = ""):
        """Log a monitoring run"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO monitoring_log 
                    (institutions_checked, new_filings_found, filings_processed, alerts_sent,
                     errors_encountered, duration_seconds, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (institutions_checked, new_filings_found, filings_processed, 
                      alerts_sent, errors_encountered, duration_seconds, notes))
                conn.commit()
                
        except Exception as e:
            self.logger.error(f"Failed to log monitoring run: {e}")
    
    def get_recent_filings(self, days: int = 7, institution_cik: str = None) -> List[Dict]:
        """Get recent filings within specified days"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                query = """
                    SELECT f.*, i.name as institution_name 
                    FROM filings f
                    JOIN institutions i ON f.cik = i.cik
                    WHERE f.filing_date >= date('now', '-{} days')
                    AND f.processed = 1
                """.format(days)
                
                params = []
                if institution_cik:
                    query += " AND f.cik = ?"
                    params.append(institution_cik)
                
                query += " ORDER BY f.filing_date DESC"
                
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
                
        except Exception as e:
            self.logger.error(f"Failed to get recent filings: {e}")
            return []
    
    def get_analysis_reports(self, days: int = 30, limit: int = 100) -> List[Dict]:
        """Get recent analysis reports"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM analysis_reports 
                    WHERE created_at >= date('now', '-{} days')
                    ORDER BY created_at DESC
                    LIMIT {}
                """.format(days, limit))
                
                reports = []
                for row in cursor.fetchall():
                    report = dict(row)
                    report['report_data'] = json.loads(report['report_data'])
                    reports.append(report)
                
                return reports
                
        except Exception as e:
            self.logger.error(f"Failed to get analysis reports: {e}")
            return []
    
    def get_monitoring_stats(self, days: int = 30) -> Dict:
        """Get monitoring statistics"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT 
                        COUNT(*) as total_runs,
                        SUM(new_filings_found) as total_new_filings,
                        SUM(filings_processed) as total_processed,
                        SUM(alerts_sent) as total_alerts,
                        SUM(errors_encountered) as total_errors,
                        AVG(duration_seconds) as avg_duration
                    FROM monitoring_log 
                    WHERE check_timestamp >= date('now', '-{} days')
                """.format(days))
                
                row = cursor.fetchone()
                return dict(row) if row else {}
                
        except Exception as e:
            self.logger.error(f"Failed to get monitoring stats: {e}")
            return {}
    
    def cleanup_old_data(self, days_to_keep: int = 90):
        """Clean up old data to manage database size"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Delete old monitoring logs
                cursor.execute("""
                    DELETE FROM monitoring_log 
                    WHERE check_timestamp < date('now', '-{} days')
                """.format(days_to_keep))
                
                self.logger.info(f"Cleaned up monitoring logs older than {days_to_keep} days")
                
                # Note: Keep filing data permanently for historical analysis
                # Only clean up temporary/processing data if needed
                
                conn.commit()
                
        except Exception as e:
            self.logger.error(f"Failed to cleanup old data: {e}")
    
    def _parse_currency_value(self, currency_str: str) -> int:
        """Parse currency string like '$1.2B' to integer value"""
        try:
            if not currency_str or currency_str == '0':
                return 0
            
            # Remove currency symbol and spaces
            clean_str = currency_str.replace('$', '').replace(',', '').strip()
            
            # Handle suffixes
            if clean_str.endswith('B'):
                return int(float(clean_str[:-1]) * 1_000_000_000)
            elif clean_str.endswith('M'):
                return int(float(clean_str[:-1]) * 1_000_000)
            elif clean_str.endswith('K'):
                return int(float(clean_str[:-1]) * 1_000)
            else:
                return int(float(clean_str))
                
        except (ValueError, AttributeError):
            return 0


def main():
    """Test the database system"""
    logging.basicConfig(level=logging.INFO)
    
    # Create test database
    db = Database("test_13f_monitor.db")
    
    print("Testing Database System...")
    
    # Add test institution
    db.add_institution("0001067983", "Berkshire Hathaway Inc", "BRK.B", 
                      "Warren Buffett's investment company", 259.0)
    
    # Get institutions
    institutions = db.get_institutions()
    print(f"Found {len(institutions)} institutions")
    
    # Get monitoring stats
    stats = db.get_monitoring_stats()
    print(f"Monitoring stats: {stats}")
    
    print("Database test completed successfully")


if __name__ == "__main__":
    main()