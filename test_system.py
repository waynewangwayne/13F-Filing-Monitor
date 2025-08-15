"""
System Test Script
Tests the 13F monitoring system with sample data
"""

import logging
import json
import os
from datetime import datetime, timedelta

# Import our modules
from sec_fetcher import SECFetcher
from filing_parser import Filing13FParser
from position_comparator import PositionComparator
from price_estimator import PriceEstimator
from report_generator import ReportGenerator
from notification_system import NotificationSystem, NotificationConfig
from database import Database


def test_sec_fetcher():
    """Test SEC data fetching"""
    print("Testing SEC Fetcher...")
    
    fetcher = SECFetcher()
    
    # Test with Berkshire Hathaway
    berkshire_cik = "0001067983"
    
    try:
        result = fetcher.get_company_filings(berkshire_cik, form_type='13F-HR')
        
        if result['filings']:
            print(f"[OK] Found {len(result['filings'])} filings for {result['company_info']['name']}")
            
            # Test fetching filing content
            latest_filing = result['filings'][0]
            print(f"Testing content fetch for: {latest_filing['filing_date']}")
            
            content = fetcher.get_filing_content(latest_filing['filing_url'])
            if content:
                print(f"[OK] Successfully fetched filing content ({len(content)} characters)")
                return True, result, content
            else:
                print("[ERROR] Failed to fetch filing content")
                return False, None, None
        else:
            print("[WARNING] No filings found")
            return False, None, None
            
    except Exception as e:
        print(f"[ERROR] SEC Fetcher error: {e}")
        return False, None, None


def test_filing_parser(filing_content):
    """Test filing parsing"""
    print("\nTesting Filing Parser...")
    
    parser = Filing13FParser()
    
    try:
        metadata = {
            'institution_name': 'Berkshire Hathaway Inc',
            'cik': '0001067983',
            'filing_date': '2023-11-14'
        }
        
        parsed_filing = parser.parse_filing_content(filing_content, metadata)
        
        if parsed_filing:
            print(f"[OK] Successfully parsed filing:")
            print(f"   Institution: {parsed_filing.institution_name}")
            print(f"   Period End: {parsed_filing.period_end}")
            print(f"   Total Value: ${parsed_filing.total_value:,}")
            print(f"   Holdings: {parsed_filing.total_holdings}")
            
            if parsed_filing.holdings:
                print(f"   Top 5 holdings:")
                for i, holding in enumerate(parsed_filing.holdings[:5], 1):
                    print(f"     {i}. {holding.name}: ${holding.value:,}")
            
            return True, parsed_filing
        else:
            print("[ERROR] Failed to parse filing")
            return False, None
            
    except Exception as e:
        print(f"[ERROR] Filing Parser error: {e}")
        return False, None


def test_price_estimator():
    """Test price estimation"""
    print("\nTesting Price Estimator...")
    
    estimator = PriceEstimator()
    
    try:
        # Test with Apple (AAPL) for Q4 2023
        price_data = estimator._get_quarterly_price_data('AAPL', '2023-10-01', '2023-12-31')
        
        if price_data:
            print(f"[OK] Successfully fetched price data for AAPL Q4 2023:")
            print(f"   VWAP: ${price_data.vwap:.2f}")
            print(f"   Range: ${price_data.low_price:.2f} - ${price_data.high_price:.2f}")
            print(f"   Quarter Performance: {((price_data.end_price / price_data.start_price) - 1) * 100:+.1f}%")
            print(f"   Volume: {price_data.total_volume:,}")
            
            return True, price_data
        else:
            print("[ERROR] Failed to fetch price data")
            return False, None
            
    except Exception as e:
        print(f"[ERROR] Price Estimator error: {e}")
        return False, None


def test_database():
    """Test database operations"""
    print("\nTesting Database...")
    
    # Use test database
    db = Database("test_13f_monitor.db")
    
    try:
        # Test adding institution
        success = db.add_institution(
            cik="0001067983",
            name="Berkshire Hathaway Inc",
            ticker="BRK.B",
            description="Warren Buffett's investment company",
            aum_billions=259.0
        )
        
        if success:
            print("[OK] Successfully added institution")
            
            # Test getting institutions
            institutions = db.get_institutions()
            print(f"[OK] Retrieved {len(institutions)} institutions")
            
            # Test monitoring log
            db.log_monitoring_run(
                institutions_checked=1,
                new_filings_found=1,
                filings_processed=1,
                alerts_sent=1,
                errors_encountered=0,
                duration_seconds=15.5,
                notes="Test run successful"
            )
            
            print("[OK] Successfully logged monitoring run")
            
            # Get stats
            stats = db.get_monitoring_stats()
            print(f"[OK] Retrieved monitoring stats: {stats}")
            
            return True
        else:
            print("[ERROR] Failed to add institution")
            return False
            
    except Exception as e:
        print(f"[ERROR] Database error: {e}")
        return False
    finally:
        # Clean up test database
        if os.path.exists("test_13f_monitor.db"):
            os.remove("test_13f_monitor.db")


def test_notification_system():
    """Test notification system"""
    print("\nTesting Notification System...")
    
    try:
        # Create test configuration
        config = NotificationConfig(
            file_output_enabled=True,
            file_output_directory="./test_reports/"
        )
        
        notification_system = NotificationSystem(config)
        
        # Create test alert data
        test_alert_data = {
            "alert_type": "new_filing",
            "timestamp": datetime.now().isoformat(),
            "institution": {
                "name": "Test Institution",
                "cik": "0001234567",
                "filing_date": "2023-11-14",
                "period_end": "2023-09-30"
            },
            "key_metrics": {
                "portfolio_value_change": {
                    "amount": 1000000000,
                    "percent": 5.2
                },
                "new_positions": 3,
                "sold_positions": 2,
                "holdings_count_change": 1
            },
            "significant_changes": {
                "large_new_positions": [
                    {"name": "Apple Inc", "value": 500000000, "percent": 2.1}
                ],
                "large_exits": [
                    {"name": "Microsoft Corp", "value": 300000000, "percent": 1.2}
                ],
                "major_increases": [],
                "major_decreases": []
            },
            "price_analysis": {
                "total_unrealized_pnl": 50000000,
                "winners_count": 2,
                "losers_count": 1
            },
            "alert_severity": "high"
        }
        
        # Test file output
        notification_system._save_alert_to_file(test_alert_data)
        
        print("[OK] Successfully created test notification")
        
        # Check if file was created
        if os.path.exists("./test_reports/"):
            files = os.listdir("./test_reports/")
            if files:
                print(f"[OK] Alert file created: {files[0]}")
                # Clean up
                for file in files:
                    os.remove(os.path.join("./test_reports/", file))
                os.rmdir("./test_reports/")
                return True
            
        return False
        
    except Exception as e:
        print(f"[ERROR] Notification System error: {e}")
        return False


def test_report_generation():
    """Test report generation"""
    print("\nTesting Report Generator...")
    
    try:
        generator = ReportGenerator()
        
        # Create test report data structure
        test_report = {
            "report_metadata": {
                "institution_name": "Test Institution",
                "cik": "0001234567",
                "report_generated": datetime.now().isoformat(),
                "current_filing": {
                    "filing_date": "2023-11-14",
                    "period_end": "2023-09-30"
                }
            },
            "executive_summary": {
                "portfolio_value": {
                    "current": "$25.9B",
                    "previous": "$24.6B", 
                    "change": "+$1.3B",
                    "change_percent": 5.28
                },
                "activity_summary": {
                    "new_positions": {"count": 3, "total_value": "$800M"},
                    "sold_positions": {"count": 2, "total_value": "$500M"}
                }
            },
            "alerts": [
                {"severity": "high", "type": "new_large_position"}
            ]
        }
        
        # Test saving report
        generator.save_report_to_file(test_report, "test_report.json")
        
        if os.path.exists("test_report.json"):
            print("[OK] Successfully generated and saved test report")
            
            # Verify content
            with open("test_report.json", 'r') as f:
                loaded_report = json.load(f)
                
            if loaded_report['report_metadata']['institution_name'] == "Test Institution":
                print("[OK] Report content verified")
                
                # Clean up
                os.remove("test_report.json")
                return True
        
        return False
        
    except Exception as e:
        print(f"[ERROR] Report Generator error: {e}")
        return False


def run_integration_test():
    """Run integration test with real data"""
    print("\nRunning Integration Test...")
    
    try:
        # Test SEC fetching
        fetcher_success, filing_result, filing_content = test_sec_fetcher()
        
        if not fetcher_success:
            print("[ERROR] Integration test stopped - SEC fetcher failed")
            return False
        
        # Test parsing
        parser_success, parsed_filing = test_filing_parser(filing_content)
        
        if not parser_success:
            print("[ERROR] Integration test stopped - filing parser failed")
            return False
        
        print("[OK] Integration test: Successfully fetched and parsed SEC filing")
        print(f"   Parsed {parsed_filing.total_holdings} holdings worth ${parsed_filing.total_value:,}")
        
        return True
        
    except Exception as e:
        print(f"[ERROR] Integration test error: {e}")
        return False


def main():
    """Run all tests"""
    logging.basicConfig(level=logging.WARNING)  # Reduce log noise during testing
    
    print("13F Filing Monitor - System Test")
    print("=" * 50)
    
    tests_passed = 0
    total_tests = 6
    
    # Individual component tests
    if test_database():
        tests_passed += 1
    
    if test_notification_system():
        tests_passed += 1
    
    if test_report_generation():
        tests_passed += 1
    
    price_test_success, _ = test_price_estimator()
    if price_test_success:
        tests_passed += 1
    
    # Integration test (requires internet)
    print("\n" + "=" * 50)
    if run_integration_test():
        tests_passed += 2  # Count as 2 tests (fetcher + parser)
    
    # Final results
    print("\n" + "=" * 50)
    print(f"Test Results: {tests_passed}/{total_tests} tests passed")
    
    if tests_passed == total_tests:
        print("All tests passed! System is ready for deployment.")
    elif tests_passed >= total_tests - 1:
        print("Most tests passed. System should work with minor issues.")
    else:
        print("Several tests failed. Please review the errors above.")
    
    print("\nNext Steps:")
    print("1. Install required packages: pip install -r requirements.txt")
    print("2. Configure notifications in config.json")
    print("3. Run the system: python main_monitor.py")
    print("4. Check logs in 13f_monitor.log")


if __name__ == "__main__":
    main()