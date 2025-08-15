"""
Main 13F Filing Monitor
Orchestrates the entire monitoring system with scheduling and coordination
"""

import logging
import time
import json
import schedule
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import asdict

# Import our modules
from sec_fetcher import SECFetcher
from filing_parser import Filing13FParser
from position_comparator import PositionComparator
from price_estimator import PriceEstimator
from report_generator import ReportGenerator
from notification_system import NotificationSystem, NotificationConfig
from database import Database


class Filing13FMonitor:
    """Main orchestrator for 13F filing monitoring system"""
    
    def __init__(self, config_file: str = "config.json"):
        self.config = self._load_config(config_file)
        
        # Initialize logging
        self._setup_logging()
        self.logger = logging.getLogger(__name__)
        
        # Initialize components
        self.sec_fetcher = SECFetcher(self.config.get('sec_edgar', {}))
        self.filing_parser = Filing13FParser()
        self.position_comparator = PositionComparator(
            significant_change_threshold=self.config.get('analysis', {}).get('significant_change_threshold', 25.0)
        )
        self.price_estimator = PriceEstimator(self.config.get('price_data', {}))
        self.report_generator = ReportGenerator(self.config.get('reporting', {}))
        
        # Initialize notification system
        notification_config = NotificationConfig(**self.config.get('notifications', {}))
        self.notification_system = NotificationSystem(notification_config)
        
        # Initialize database
        self.database = Database(self.config.get('database', {}).get('path', '13f_monitor.db'))
        
        self.logger.info("13F Filing Monitor initialized successfully")
    
    def _load_config(self, config_file: str) -> Dict:
        """Load configuration from file"""
        try:
            with open(config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            # Return default configuration
            return {
                "sec_edgar": {
                    "base_url": "https://data.sec.gov",
                    "rate_limit_per_second": 10,
                    "user_agent": "13F-Monitor contact@example.com"
                },
                "monitoring": {
                    "check_frequency_minutes": 30,
                    "institutions_file": "institutions.json",
                    "max_concurrent_requests": 5
                },
                "analysis": {
                    "significant_change_threshold": 25.0,
                    "min_position_value": 10000000,
                    "new_position_alert_threshold": 100000000
                },
                "notifications": {
                    "file_output_enabled": True,
                    "file_output_directory": "./reports/"
                },
                "database": {
                    "path": "13f_monitor.db",
                    "cleanup_days": 90
                },
                "logging": {
                    "level": "INFO",
                    "file": "13f_monitor.log",
                    "max_bytes": 10485760,
                    "backup_count": 5
                }
            }
    
    def _setup_logging(self):
        """Setup logging configuration"""
        log_config = self.config.get('logging', {})
        
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # Configure root logger
        logger = logging.getLogger()
        logger.setLevel(getattr(logging, log_config.get('level', 'INFO')))
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        # File handler
        if log_config.get('file'):
            from logging.handlers import RotatingFileHandler
            file_handler = RotatingFileHandler(
                log_config['file'],
                maxBytes=log_config.get('max_bytes', 10485760),
                backupCount=log_config.get('backup_count', 5)
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
    
    def start_monitoring(self):
        """Start the monitoring system with scheduled checks"""
        self.logger.info("Starting 13F Filing Monitor...")
        
        # Initialize institutions from file/database
        self._initialize_institutions()
        
        # Schedule regular monitoring
        check_frequency = self.config.get('monitoring', {}).get('check_frequency_minutes', 30)
        schedule.every(check_frequency).minutes.do(self.run_monitoring_cycle)
        
        # Schedule daily cleanup
        schedule.every().day.at("02:00").do(self.run_daily_cleanup)
        
        # Schedule weekly summary digest
        schedule.every().sunday.at("09:00").do(self.send_weekly_digest)
        
        # Run initial check
        self.logger.info(f"Scheduled monitoring every {check_frequency} minutes")
        self.run_monitoring_cycle()
        
        # Main monitoring loop
        try:
            while True:
                schedule.run_pending()
                time.sleep(60)  # Check every minute for scheduled tasks
                
        except KeyboardInterrupt:
            self.logger.info("Monitoring stopped by user")
        except Exception as e:
            self.logger.error(f"Monitoring loop error: {e}")
            raise
    
    def run_monitoring_cycle(self):
        """Run a complete monitoring cycle"""
        start_time = time.time()
        self.logger.info("Starting monitoring cycle...")
        
        # Statistics tracking
        institutions_checked = 0
        new_filings_found = 0
        filings_processed = 0
        alerts_sent = 0
        errors_encountered = 0
        
        try:
            # Get institutions to monitor
            institutions = self.database.get_institutions(active_only=True)
            institutions_checked = len(institutions)
            
            if not institutions:
                self.logger.warning("No active institutions to monitor")
                return
            
            self.logger.info(f"Monitoring {institutions_checked} institutions")
            
            # Check for new filings
            last_check_date = self._get_last_check_date()
            new_filings = self.sec_fetcher.check_for_new_filings(institutions, last_check_date)
            
            # Process each new filing
            for cik, filing_data in new_filings.items():
                try:
                    institution_name = filing_data['company_info']['name']
                    self.logger.info(f"Processing filings for {institution_name}")
                    
                    for filing in filing_data['filings']:
                        try:
                            new_filings_found += 1
                            
                            # Process the filing
                            result = self._process_single_filing(cik, filing, institution_name)
                            
                            if result:
                                filings_processed += 1
                                if result.get('alert_sent', False):
                                    alerts_sent += 1
                            
                        except Exception as e:
                            self.logger.error(f"Error processing filing {filing.get('accession_number', 'unknown')}: {e}")
                            errors_encountered += 1
                
                except Exception as e:
                    self.logger.error(f"Error processing filings for CIK {cik}: {e}")
                    errors_encountered += 1
            
            # Update last check timestamp
            self._update_last_check_timestamp()
            
        except Exception as e:
            self.logger.error(f"Error in monitoring cycle: {e}")
            errors_encountered += 1
        
        # Log monitoring run statistics
        duration = time.time() - start_time
        self.database.log_monitoring_run(
            institutions_checked=institutions_checked,
            new_filings_found=new_filings_found,
            filings_processed=filings_processed,
            alerts_sent=alerts_sent,
            errors_encountered=errors_encountered,
            duration_seconds=duration,
            notes=f"Cycle completed successfully" if errors_encountered == 0 else f"{errors_encountered} errors encountered"
        )
        
        self.logger.info(f"Monitoring cycle completed in {duration:.2f}s - "
                        f"Found: {new_filings_found}, Processed: {filings_processed}, "
                        f"Alerts: {alerts_sent}, Errors: {errors_encountered}")
    
    def _process_single_filing(self, cik: str, filing: Dict, institution_name: str) -> Optional[Dict]:
        """Process a single 13F filing"""
        
        self.logger.info(f"Processing filing: {filing['filing_date']} for {institution_name}")
        
        try:
            # Download filing content
            filing_content = self.sec_fetcher.get_filing_content(filing['filing_url'])
            if not filing_content:
                self.logger.warning(f"Could not download filing content: {filing['filing_url']}")
                return None
            
            # Parse filing
            parsed_filing = self.filing_parser.parse_filing_content(filing_content, {
                'institution_name': institution_name,
                'cik': cik,
                'filing_date': filing['filing_date']
            })
            
            if not parsed_filing:
                self.logger.warning(f"Could not parse filing content")
                return None
            
            # Save filing to database
            filing_id = self.database.save_filing(
                parsed_filing, 
                filing['filing_url'], 
                filing['accession_number']
            )
            
            if not filing_id:
                self.logger.error("Failed to save filing to database")
                return None
            
            # Get previous filing for comparison
            previous_filing_data = self._get_previous_filing_for_comparison(cik, parsed_filing.period_end)
            
            if not previous_filing_data:
                self.logger.info("No previous filing found for comparison - skipping analysis")
                return {"filing_id": filing_id, "alert_sent": False}
            
            # Perform comparison analysis
            comparison_report = self.position_comparator.compare_filings(
                parsed_filing, previous_filing_data['filing']
            )
            
            # Estimate buying prices for new/increased positions
            price_estimates = {}
            try:
                quarter_start, quarter_end = self._get_quarter_dates(parsed_filing.period_end)
                price_estimates = self.price_estimator.estimate_buying_prices(
                    comparison_report.new_positions + comparison_report.increased_positions,
                    quarter_start, quarter_end
                )
            except Exception as e:
                self.logger.warning(f"Price estimation failed: {e}")
            
            # Save position changes and price estimates
            change_ids = self.database.save_position_changes(
                comparison_report, filing_id, previous_filing_data.get('filing_id')
            )
            
            if price_estimates:
                self.database.save_price_estimates(price_estimates, change_ids)
            
            # Generate comprehensive report
            report = self.report_generator.generate_comprehensive_report(
                comparison_report, price_estimates
            )
            
            # Save analysis report
            report_id = self.database.save_analysis_report(
                report, filing_id, previous_filing_data.get('filing_id')
            )
            
            # Send notifications if significant changes detected
            alert_sent = self._send_alerts_if_needed(comparison_report, report, price_estimates)
            
            return {
                "filing_id": filing_id,
                "report_id": report_id,
                "alert_sent": alert_sent,
                "new_positions": len(comparison_report.new_positions),
                "sold_positions": len(comparison_report.sold_positions)
            }
            
        except Exception as e:
            self.logger.error(f"Error processing filing: {e}")
            return None
    
    def _get_previous_filing_for_comparison(self, cik: str, current_period_end: str) -> Optional[Dict]:
        """Get the previous filing for comparison"""
        
        # Get the previous filing from database
        try:
            with self.database._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM filings 
                    WHERE cik = ? AND period_end < ? AND processed = 1
                    ORDER BY period_end DESC 
                    LIMIT 1
                """, (cik, current_period_end))
                
                previous_filing_row = cursor.fetchone()
                if not previous_filing_row:
                    return None
                
                previous_filing_dict = dict(previous_filing_row)
                
                # Get holdings for the previous filing
                holdings = self.database.get_filing_holdings(previous_filing_dict['id'])
                
                # Reconstruct FilingInfo object
                from filing_parser import FilingInfo, Holding
                
                holdings_objects = []
                for h in holdings:
                    holding = Holding(
                        cusip=h['cusip'],
                        name=h['name'],
                        ticker=h['ticker'],
                        shares=h['shares'],
                        value=h['value'],
                        percent_of_portfolio=h['percent_of_portfolio'],
                        investment_discretion=h['investment_discretion'],
                        voting_authority_sole=h['voting_authority_sole'],
                        voting_authority_shared=h['voting_authority_shared'],
                        voting_authority_none=h['voting_authority_none']
                    )
                    holdings_objects.append(holding)
                
                filing_info = FilingInfo(
                    institution_name=previous_filing_dict.get('institution_name', ''),
                    cik=previous_filing_dict['cik'],
                    filing_date=previous_filing_dict['filing_date'],
                    period_end=previous_filing_dict['period_end'],
                    total_value=previous_filing_dict['total_value'],
                    total_holdings=previous_filing_dict['total_holdings'],
                    holdings=holdings_objects
                )
                
                return {
                    "filing_id": previous_filing_dict['id'],
                    "filing": filing_info
                }
                
        except Exception as e:
            self.logger.error(f"Error getting previous filing: {e}")
            return None
    
    def _send_alerts_if_needed(self, comparison_report, report, price_estimates) -> bool:
        """Send alerts if significant changes are detected"""
        
        try:
            # Determine if we should send an alert
            should_alert = (
                len(comparison_report.new_positions) > 0 or
                len(comparison_report.sold_positions) > 0 or
                abs(comparison_report.total_value_change_percent) > 10 or
                len([pos for pos in comparison_report.increased_positions + comparison_report.decreased_positions 
                     if abs(pos.value_change) > 100_000_000]) > 0
            )
            
            if should_alert:
                self.notification_system.send_filing_alert(
                    comparison_report.institution_name,
                    comparison_report.current_filing_date,
                    comparison_report,
                    price_estimates
                )
                return True
            
            return False
            
        except Exception as e:
            self.logger.error(f"Error sending alerts: {e}")
            return False
    
    def _get_quarter_dates(self, period_end: str) -> tuple[str, str]:
        """Get quarter start and end dates"""
        try:
            from datetime import datetime
            end_date = datetime.strptime(period_end, '%Y-%m-%d')
            
            # Determine quarter start
            if end_date.month in [1, 2, 3]:
                start_date = end_date.replace(month=1, day=1)
            elif end_date.month in [4, 5, 6]:
                start_date = end_date.replace(month=4, day=1)
            elif end_date.month in [7, 8, 9]:
                start_date = end_date.replace(month=7, day=1)
            else:
                start_date = end_date.replace(month=10, day=1)
            
            return start_date.strftime('%Y-%m-%d'), period_end
            
        except Exception:
            # Fallback to 90 days before period end
            end_date = datetime.strptime(period_end, '%Y-%m-%d')
            start_date = end_date - timedelta(days=90)
            return start_date.strftime('%Y-%m-%d'), period_end
    
    def _initialize_institutions(self):
        """Initialize institutions from configuration file"""
        try:
            institutions_file = self.config.get('monitoring', {}).get('institutions_file', 'institutions.json')
            
            with open(institutions_file, 'r') as f:
                data = json.load(f)
            
            for institution in data.get('major_institutions', []):
                self.database.add_institution(
                    cik=institution['cik'],
                    name=institution['name'],
                    ticker=institution.get('ticker'),
                    description=institution.get('description'),
                    aum_billions=institution.get('aum_billions')
                )
            
            self.logger.info(f"Initialized {len(data.get('major_institutions', []))} institutions")
            
        except FileNotFoundError:
            self.logger.warning(f"Institutions file not found: {institutions_file}")
        except Exception as e:
            self.logger.error(f"Error initializing institutions: {e}")
    
    def _get_last_check_date(self) -> str:
        """Get the date of the last successful check"""
        try:
            # Get the last successful monitoring run
            with self.database._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT check_timestamp FROM monitoring_log 
                    WHERE errors_encountered = 0
                    ORDER BY check_timestamp DESC 
                    LIMIT 1
                """)
                
                row = cursor.fetchone()
                if row:
                    last_check = datetime.fromisoformat(row['check_timestamp'])
                    return last_check.strftime('%Y-%m-%d')
            
        except Exception as e:
            self.logger.debug(f"Could not get last check date: {e}")
        
        # Default to 7 days ago
        return (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    
    def _update_last_check_timestamp(self):
        """Update the last check timestamp for institutions"""
        try:
            institutions = self.database.get_institutions()
            for institution in institutions:
                with self.database._get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE institutions 
                        SET last_checked = ? 
                        WHERE cik = ?
                    """, (datetime.now(), institution['cik']))
                    conn.commit()
        except Exception as e:
            self.logger.error(f"Error updating last check timestamp: {e}")
    
    def run_daily_cleanup(self):
        """Run daily cleanup tasks"""
        try:
            self.logger.info("Running daily cleanup...")
            
            cleanup_days = self.config.get('database', {}).get('cleanup_days', 90)
            self.database.cleanup_old_data(cleanup_days)
            
            # Get and log monitoring statistics
            stats = self.database.get_monitoring_stats(30)  # Last 30 days
            self.logger.info(f"Monitoring stats (30 days): {stats}")
            
        except Exception as e:
            self.logger.error(f"Error in daily cleanup: {e}")
    
    def send_weekly_digest(self):
        """Send weekly summary digest"""
        try:
            self.logger.info("Generating weekly digest...")
            
            # Get reports from the last 7 days
            reports = self.database.get_analysis_reports(days=7)
            
            if reports:
                # Convert to the format expected by notification system
                digest_reports = []
                for report in reports:
                    report_data = report['report_data']
                    digest_reports.append({
                        'institution': {
                            'name': report['institution_name'],
                            'cik': report['cik']
                        },
                        'key_metrics': {
                            'portfolio_value_change': {
                                'amount': report['total_value_change'],
                                'percent': report['total_value_change_percent']
                            },
                            'new_positions': report['new_positions_count'],
                            'sold_positions': report['sold_positions_count']
                        }
                    })
                
                self.notification_system.send_summary_digest(digest_reports, "weekly")
            
        except Exception as e:
            self.logger.error(f"Error sending weekly digest: {e}")
    
    def run_single_check(self, institution_cik: str = None):
        """Run a single check for testing purposes"""
        self.logger.info("Running single check...")
        
        if institution_cik:
            # Check specific institution
            institutions = [inst for inst in self.database.get_institutions() if inst['cik'] == institution_cik]
        else:
            # Check all institutions
            institutions = self.database.get_institutions()[:1]  # Just first one for testing
        
        if institutions:
            last_check_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
            new_filings = self.sec_fetcher.check_for_new_filings(institutions, last_check_date)
            
            for cik, filing_data in new_filings.items():
                self.logger.info(f"Found {len(filing_data['filings'])} filings for {filing_data['company_info']['name']}")


def main():
    """Main entry point"""
    logging.basicConfig(level=logging.INFO)
    
    # Create the monitor
    monitor = Filing13FMonitor()
    
    # For testing, run a single check
    # monitor.run_single_check("0001067983")  # Berkshire Hathaway
    
    # Start continuous monitoring
    monitor.start_monitoring()


if __name__ == "__main__":
    main()