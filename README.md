# 13F Filing Monitor

A comprehensive system that monitors SEC 13F filings from major institutional investors, analyzes position changes, estimates buying prices, and provides real-time alerts.

## Features

### 🔍 **Real-time Monitoring**
- Automatically tracks new 13F filings from major institutions
- Respects SEC EDGAR rate limits (10 requests/second)
- Configurable check frequency (default: every 30 minutes)

### 📊 **Position Analysis**
- **Position Changes**: Identifies new positions, exits, increases, and decreases
- **Portfolio Comparison**: Compares current vs previous quarter holdings
- **Change Categorization**: Highlights significant changes (>25% by default)
- **Value Tracking**: Monitors both share count and dollar value changes

### 💰 **Price Estimation**
- **Buying Price Analysis**: Estimates likely purchase prices for new positions
- **VWAP Calculations**: Uses volume-weighted average prices during accumulation periods
- **Performance Tracking**: Calculates unrealized P&L for institutional positions
- **Pattern Recognition**: Identifies if institutions bought on dips, momentum, or steady accumulation

### 📈 **Comprehensive Reports**
- **Executive Summaries**: Key metrics and portfolio changes at a glance
- **Detailed Analysis**: Position-by-position breakdowns with price insights
- **Alert System**: Configurable notifications for significant changes
- **Historical Tracking**: Maintains database of all filings and analysis

### 🚨 **Smart Notifications**
- **Multi-channel Alerts**: Email, Slack, Discord, webhooks, and file outputs
- **Severity-based Alerts**: Critical, high, medium, and low severity levels
- **Customizable Thresholds**: Configure what constitutes a significant change
- **Digest Reports**: Weekly/monthly summary emails

## Quick Start

### Installation

1. **Clone and Setup**
   ```bash
   git clone <repository>
   cd 13F
   pip install -r requirements.txt
   ```

2. **Configuration**
   - Copy `config.json` and modify settings as needed
   - Set up notification preferences (email, Slack, etc.)
   - Configure alert thresholds

3. **Run the Monitor**
   ```bash
   python main_monitor.py
   ```

### Basic Usage

The system will automatically:
1. Monitor configured institutions for new 13F filings
2. Parse and analyze filing data when found
3. Compare with previous quarters to identify changes
4. Estimate buying prices for new/increased positions
5. Generate comprehensive reports
6. Send alerts based on configured thresholds

## Architecture

### Core Components

1. **SEC Fetcher** (`sec_fetcher.py`)
   - Interfaces with SEC EDGAR database
   - Handles rate limiting and data retrieval
   - Tracks filing metadata and URLs

2. **Filing Parser** (`filing_parser.py`)
   - Parses 13F XML/HTML documents
   - Extracts holdings data and metadata
   - Handles various filing formats

3. **Position Comparator** (`position_comparator.py`)
   - Compares filings across quarters
   - Identifies position changes and trends
   - Calculates portfolio metrics

4. **Price Estimator** (`price_estimator.py`)
   - Estimates institutional buying prices
   - Uses historical market data (Yahoo Finance)
   - Calculates performance metrics

5. **Report Generator** (`report_generator.py`)
   - Creates comprehensive analysis reports
   - Generates executive summaries
   - Formats data for various outputs

6. **Notification System** (`notification_system.py`)
   - Handles multi-channel alerts
   - Manages notification preferences
   - Creates formatted messages

7. **Database** (`database.py`)
   - SQLite-based data storage
   - Tracks filings, holdings, and analysis
   - Maintains historical records

## Configuration

### Key Settings (`config.json`)

```json
{
  \"analysis\": {
    \"significant_change_threshold\": 25.0,
    \"new_position_alert_threshold\": 100000000
  },
  \"notifications\": {
    \"email_enabled\": true,
    \"email_recipients\": [\"your-email@example.com\"],
    \"slack_enabled\": true,
    \"slack_webhook_url\": \"your-slack-webhook\"
  },
  \"monitoring\": {
    \"check_frequency_minutes\": 30
  }
}
```

### Monitored Institutions

The system monitors major institutional investors including:
- **Berkshire Hathaway** (Warren Buffett)
- **BlackRock** (World's largest asset manager)
- **Vanguard Group** (Index fund giant)
- **State Street**, **JPMorgan**, **Goldman Sachs**, and others

Add or remove institutions by modifying `institutions.json`.

## Example Output

### Alert Example
```
🚨 13F Alert: Berkshire Hathaway Inc - HIGH

Key Changes:
• Portfolio Value: +$2.1B (+3.2%)
• New Positions: 2
• Exits: 1

🟢 Major New Position: Apple Inc ($1.8B, 4.2% of portfolio)
🔴 Major Exit: Wells Fargo ($950M, 2.1% of portfolio)

💰 Price Analysis:
• Estimated Unrealized P&L: +$125M
• Apple estimated buy price: $165.50 vs current $178.25 (+7.7%)
```

### Position Comparison Summary
```json
{
  \"new_positions\": [
    {
      \"name\": \"Apple Inc\",
      \"ticker\": \"AAPL\",
      \"value\": \"$1.8B\",
      \"shares\": 10500000,
      \"portfolio_percent\": \"4.2%\"
    }
  ],
  \"price_analysis\": {
    \"estimated_avg_price\": \"$165.50\",
    \"current_price\": \"$178.25\",
    \"unrealized_pnl\": \"+$133M (+7.7%)\",
    \"price_momentum\": \"buying_dips\"
  }
}
```

## Advanced Features

### Price Estimation Methods
- **New Positions**: Uses VWAP with position size adjustments
- **Increased Positions**: Estimates incremental purchase prices
- **Pattern Analysis**: Identifies dip-buying vs momentum strategies
- **Confidence Scoring**: Rates estimation accuracy (0-100)

### Alert Severity Levels
- **Critical**: >$1B portfolio changes, major position shifts
- **High**: >$500M changes, significant new positions
- **Medium**: Notable increases/decreases
- **Low**: Minor portfolio adjustments

### Data Retention
- **Permanent**: All filing data and holdings
- **Configurable**: Monitoring logs (default 90 days)
- **Automatic Cleanup**: Removes old temporary data

## API Integration

The system can integrate with external services:
- **SEC EDGAR**: Official filing data
- **Yahoo Finance**: Price and volume data
- **Slack/Discord**: Real-time notifications
- **Custom Webhooks**: Integration with other systems

## Monitoring Dashboard

Key metrics tracked:
- Institutions monitored: 10 major funds
- Average filings per quarter: ~40
- Processing time: <30 seconds per filing
- Alert response time: <5 minutes
- Data retention: Permanent filing history

## Legal and Compliance

- **Data Source**: Uses only public SEC filings
- **Rate Limiting**: Complies with SEC EDGAR guidelines
- **No Trading Advice**: System provides analysis only
- **Data Privacy**: No personal information collected

## Troubleshooting

### Common Issues

1. **Rate Limiting Errors**
   - Ensure user-agent is properly configured
   - Verify rate limits in config.json

2. **Parsing Failures**
   - Check filing format compatibility
   - Review parser logs for specific errors

3. **Price Data Issues**
   - Verify Yahoo Finance API access
   - Check ticker symbol mappings

4. **Database Errors**
   - Ensure SQLite file permissions
   - Check disk space availability

### Logs and Debugging

- **Log File**: `13f_monitor.log`
- **Log Level**: Configurable (DEBUG, INFO, WARNING, ERROR)
- **Rotation**: Automatic with size limits
- **Database Logs**: All operations tracked

## License

This project is for educational and analytical purposes only. Please ensure compliance with all applicable regulations when using this system.

---

**⚠️ Disclaimer**: This system provides analysis of public SEC filings and does not constitute investment advice. All data is sourced from public SEC filings and market data providers.