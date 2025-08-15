# 13F Filing Monitor Architecture

## System Overview
A real-time monitoring system that tracks 13F filings from major institutional investors, compares position changes, and estimates buying prices.

## Core Components

### 1. Data Sources
- **Primary**: SEC EDGAR database (data.sec.gov)
- **Rate Limit**: 10 requests/second
- **Secondary**: SEC-API.io for enhanced JSON formatting
- **Price Data**: Yahoo Finance API for historical OHLCV data

### 2. Main Modules

#### FileMonitor
- Polls SEC EDGAR for new 13F filings
- Maintains filing history to detect new submissions
- Handles RSS feeds and direct API calls
- Respects rate limiting (10 req/sec)

#### FilingParser
- Parses 13F XML/HTML documents
- Extracts holdings data (CUSIP, shares, value)
- Handles different 13F formats (primary doc + info table)
- Normalizes data to standard format

#### PositionComparator
- Compares current vs previous quarter holdings
- Identifies new positions, exits, and changes
- Calculates percentage changes and dollar amounts
- Categorizes changes by significance

#### PriceEstimator  
- Fetches historical price data for relevant quarters
- Calculates volume-weighted average prices (VWAP)
- Estimates likely purchase prices for new/increased positions
- Handles stock splits and other corporate actions

#### NotificationSystem
- Generates alerts for new filings and significant changes
- Creates summary reports with key insights
- Supports email, webhook, and file outputs
- Configurable alert thresholds

### 3. Data Storage

#### SQLite Database Schema
```sql
-- Institutions being monitored
CREATE TABLE institutions (
    cik TEXT PRIMARY KEY,
    name TEXT,
    ticker TEXT,
    description TEXT
);

-- Filing metadata
CREATE TABLE filings (
    id INTEGER PRIMARY KEY,
    cik TEXT,
    filing_date DATE,
    period_end DATE,
    filing_url TEXT,
    processed BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (cik) REFERENCES institutions(cik)
);

-- Holdings data
CREATE TABLE holdings (
    filing_id INTEGER,
    cusip TEXT,
    ticker TEXT,
    shares INTEGER,
    value INTEGER,
    percent_of_portfolio REAL,
    FOREIGN KEY (filing_id) REFERENCES filings(id)
);

-- Position changes
CREATE TABLE position_changes (
    filing_id INTEGER,
    cusip TEXT,
    change_type TEXT, -- 'NEW', 'SOLD', 'INCREASED', 'DECREASED'
    previous_shares INTEGER,
    current_shares INTEGER,
    change_percent REAL,
    estimated_buy_price REAL,
    FOREIGN KEY (filing_id) REFERENCES filings(id)
);
```

### 4. Processing Pipeline

```
1. FileMonitor polls SEC EDGAR (every 30 minutes)
   ↓
2. New filings detected → FilingParser extracts holdings
   ↓  
3. PositionComparator analyzes changes vs previous quarter
   ↓
4. PriceEstimator calculates likely purchase prices
   ↓
5. NotificationSystem generates alerts and summaries
```

### 5. Configuration

#### Settings (config.json)
```json
{
    "sec_edgar": {
        "base_url": "https://data.sec.gov",
        "rate_limit_per_second": 10,
        "user_agent": "13F-Monitor contact@example.com"
    },
    "monitoring": {
        "check_frequency_minutes": 30,
        "institutions_file": "institutions.json"
    },
    "alerts": {
        "min_position_value": 10000000,
        "significant_change_threshold": 0.25,
        "new_position_threshold": 100000000
    },
    "price_data": {
        "source": "yahoo_finance",
        "lookback_days": 90
    }
}
```

### 6. Output Formats

#### Summary Report Structure
```json
{
    "filing_info": {
        "institution": "Berkshire Hathaway Inc",
        "filing_date": "2024-02-14",
        "period_end": "2023-12-31"
    },
    "portfolio_summary": {
        "total_value": 259000000000,
        "total_holdings": 36,
        "top_10_concentration": 0.85
    },
    "position_changes": {
        "new_positions": [...],
        "sold_positions": [...],
        "increased_positions": [...],
        "decreased_positions": [...]
    },
    "price_analysis": {
        "estimated_performance": {...},
        "buying_opportunities": {...}
    }
}
```

### 7. Error Handling & Logging

- Comprehensive logging for all API calls and processing steps
- Retry mechanisms for failed requests
- Graceful handling of rate limits and timeouts
- Data validation at each pipeline stage
- Alert system for critical failures

### 8. Deployment Considerations

- Run as scheduled service (cron job or Windows Task Scheduler)
- Monitor disk space for SQLite database growth
- Backup filing data and analysis results
- Consider containerization for easy deployment