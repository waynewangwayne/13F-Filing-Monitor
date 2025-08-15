"""
Price Estimator
Estimates likely buying prices for institutional positions based on historical data
"""

import logging
import yfinance as yf
import requests
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from position_comparator import PositionChange, ChangeType


@dataclass
class PriceEstimate:
    """Estimated buying price information for a position"""
    cusip: str
    ticker: str
    estimated_avg_price: float
    current_price: float
    quarter_start_price: float
    quarter_end_price: float
    quarter_high: float
    quarter_low: float
    volume_weighted_avg_price: float
    unrealized_pnl: float
    unrealized_pnl_percent: float
    confidence_score: float  # 0-100, based on data quality
    estimation_method: str
    price_momentum: str  # "buying_dips", "buying_momentum", "accumulating"


@dataclass
class QuarterlyPriceData:
    """Price and volume data for a quarter"""
    ticker: str
    start_date: str
    end_date: str
    start_price: float
    end_price: float
    high_price: float
    low_price: float
    avg_price: float
    vwap: float  # Volume-weighted average price
    total_volume: int
    daily_data: pd.DataFrame


class PriceEstimator:
    """Estimates institutional buying prices using historical market data"""
    
    def __init__(self, config: Dict = None):
        self.config = config or {
            'primary_source': 'yahoo_finance',
            'fallback_sources': ['alpha_vantage'],
            'api_keys': {
                'alpha_vantage': None  # Set if using Alpha Vantage
            }
        }
        
        self.logger = logging.getLogger(__name__)
        self.cusip_to_ticker_cache = {}
        
    def estimate_buying_prices(self, position_changes: List[PositionChange], 
                             quarter_start: str, quarter_end: str) -> Dict[str, PriceEstimate]:
        """
        Estimate buying prices for position changes
        
        Args:
            position_changes: List of position changes to analyze
            quarter_start: Quarter start date (YYYY-MM-DD)
            quarter_end: Quarter end date (YYYY-MM-DD)
        
        Returns:
            Dict mapping CUSIP to PriceEstimate
        """
        estimates = {}
        
        for change in position_changes:
            # Only estimate prices for new positions and increases
            if change.change_type not in [ChangeType.NEW, ChangeType.INCREASED]:
                continue
            
            ticker = self._resolve_ticker(change.cusip, change.name)
            if not ticker:
                self.logger.warning(f"Could not resolve ticker for {change.name} ({change.cusip})")
                continue
            
            try:
                estimate = self._estimate_position_price(change, ticker, quarter_start, quarter_end)
                if estimate:
                    estimates[change.cusip] = estimate
                    
            except Exception as e:
                self.logger.error(f"Failed to estimate price for {ticker}: {e}")
                continue
        
        return estimates
    
    def _estimate_position_price(self, change: PositionChange, ticker: str, 
                               quarter_start: str, quarter_end: str) -> Optional[PriceEstimate]:
        """Estimate buying price for a single position change"""
        
        # Get quarterly price data
        price_data = self._get_quarterly_price_data(ticker, quarter_start, quarter_end)
        if not price_data:
            return None
        
        # Calculate estimated average buying price based on change type
        if change.change_type == ChangeType.NEW:
            # For new positions, assume spread across the quarter
            estimated_price = self._estimate_new_position_price(price_data, change)
            method = "new_position_vwap"
        else:
            # For increased positions, focus on incremental shares
            estimated_price = self._estimate_incremental_price(price_data, change)
            method = "incremental_vwap"
        
        # Get current price for P&L calculation
        current_price = self._get_current_price(ticker)
        if not current_price:
            current_price = price_data.end_price
        
        # Calculate unrealized P&L
        shares_for_calculation = change.current_shares if change.change_type == ChangeType.NEW else change.shares_change
        unrealized_pnl = (current_price - estimated_price) * shares_for_calculation
        unrealized_pnl_percent = ((current_price - estimated_price) / estimated_price * 100) if estimated_price > 0 else 0
        
        # Determine price momentum pattern
        momentum = self._analyze_price_momentum(price_data, estimated_price)
        
        # Calculate confidence score
        confidence = self._calculate_confidence_score(price_data, change)
        
        return PriceEstimate(
            cusip=change.cusip,
            ticker=ticker,
            estimated_avg_price=estimated_price,
            current_price=current_price,
            quarter_start_price=price_data.start_price,
            quarter_end_price=price_data.end_price,
            quarter_high=price_data.high_price,
            quarter_low=price_data.low_price,
            volume_weighted_avg_price=price_data.vwap,
            unrealized_pnl=unrealized_pnl,
            unrealized_pnl_percent=unrealized_pnl_percent,
            confidence_score=confidence,
            estimation_method=method,
            price_momentum=momentum
        )
    
    def _get_quarterly_price_data(self, ticker: str, start_date: str, end_date: str) -> Optional[QuarterlyPriceData]:
        """Get price and volume data for the specified quarter"""
        try:
            # Use yfinance as primary data source
            stock = yf.Ticker(ticker)
            
            # Get daily data for the quarter
            hist = stock.history(start=start_date, end=end_date)
            
            if hist.empty:
                self.logger.warning(f"No price data found for {ticker} in period {start_date} to {end_date}")
                return None
            
            # Calculate summary statistics
            start_price = hist['Close'].iloc[0]
            end_price = hist['Close'].iloc[-1]
            high_price = hist['High'].max()
            low_price = hist['Low'].min()
            avg_price = hist['Close'].mean()
            
            # Calculate VWAP (Volume-Weighted Average Price)
            if 'Volume' in hist.columns and hist['Volume'].sum() > 0:
                vwap = (hist['Close'] * hist['Volume']).sum() / hist['Volume'].sum()
                total_volume = hist['Volume'].sum()
            else:
                vwap = avg_price
                total_volume = 0
            
            return QuarterlyPriceData(
                ticker=ticker,
                start_date=start_date,
                end_date=end_date,
                start_price=start_price,
                end_price=end_price,
                high_price=high_price,
                low_price=low_price,
                avg_price=avg_price,
                vwap=vwap,
                total_volume=total_volume,
                daily_data=hist
            )
            
        except Exception as e:
            self.logger.error(f"Error fetching price data for {ticker}: {e}")
            return None
    
    def _estimate_new_position_price(self, price_data: QuarterlyPriceData, change: PositionChange) -> float:
        """Estimate average buying price for a completely new position"""
        
        # For new positions, institutions typically accumulate over time
        # Use VWAP as the best estimate, with adjustments for position size
        
        base_estimate = price_data.vwap
        
        # Large positions (>$100M) might get better pricing through block trades
        if change.current_value > 100_000_000:
            # Assume slight discount for large block trades
            base_estimate *= 0.995
        
        # Consider if they were likely accumulating during dips
        price_range = price_data.high_price - price_data.low_price
        if price_range > 0:
            price_volatility = price_range / price_data.avg_price
            
            # If high volatility, assume some dip buying
            if price_volatility > 0.15:  # 15% volatility
                # Weight towards the lower half of the range
                base_estimate = price_data.low_price * 0.3 + price_data.vwap * 0.7
        
        return base_estimate
    
    def _estimate_incremental_price(self, price_data: QuarterlyPriceData, change: PositionChange) -> float:
        """Estimate average buying price for incremental shares added to existing position"""
        
        # For position increases, focus on when the incremental buying likely occurred
        # This is more challenging and relies on patterns
        
        # Use VWAP as baseline
        base_estimate = price_data.vwap
        
        # If it's a large increase, might be accumulating on weakness
        increase_percent = (change.shares_change / change.previous_shares * 100) if change.previous_shares > 0 else 0
        
        if increase_percent > 50:  # Large increase (>50%)
            # Assume some opportunistic buying during the quarter
            # Weight towards lower prices
            base_estimate = price_data.low_price * 0.4 + price_data.vwap * 0.6
        
        elif increase_percent > 25:  # Moderate increase (25-50%)
            # Balanced accumulation
            base_estimate = price_data.vwap
        
        else:  # Small increase (<25%)
            # Might be routine rebalancing, use VWAP
            base_estimate = price_data.vwap
        
        return base_estimate
    
    def _get_current_price(self, ticker: str) -> Optional[float]:
        """Get current stock price"""
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            return info.get('currentPrice') or info.get('regularMarketPrice')
        except:
            try:
                # Fallback to recent close price
                hist = stock.history(period='1d')
                if not hist.empty:
                    return hist['Close'].iloc[-1]
            except:
                return None
        return None
    
    def _analyze_price_momentum(self, price_data: QuarterlyPriceData, estimated_price: float) -> str:
        """Analyze the price momentum pattern during accumulation"""
        
        start_price = price_data.start_price
        end_price = price_data.end_price
        low_price = price_data.low_price
        high_price = price_data.high_price
        
        # Determine if they were buying dips, momentum, or accumulating steadily
        if estimated_price <= (low_price + (high_price - low_price) * 0.3):
            return "buying_dips"
        elif estimated_price >= (low_price + (high_price - low_price) * 0.7):
            return "buying_momentum"
        else:
            return "accumulating"
    
    def _calculate_confidence_score(self, price_data: QuarterlyPriceData, change: PositionChange) -> float:
        """Calculate confidence score for the price estimate (0-100)"""
        
        score = 50.0  # Base score
        
        # Higher confidence for higher volume stocks
        if price_data.total_volume > 1000000:  # 1M+ average daily volume
            score += 20
        elif price_data.total_volume > 100000:  # 100K+ average daily volume
            score += 10
        
        # Higher confidence for larger positions (more data points)
        if change.current_value > 1000000000:  # $1B+ position
            score += 15
        elif change.current_value > 100000000:  # $100M+ position
            score += 10
        elif change.current_value > 10000000:  # $10M+ position
            score += 5
        
        # Lower confidence for very volatile stocks
        if price_data.daily_data is not None and len(price_data.daily_data) > 5:
            volatility = price_data.daily_data['Close'].pct_change().std()
            if volatility > 0.05:  # >5% daily volatility
                score -= 10
            elif volatility > 0.03:  # >3% daily volatility
                score -= 5
        
        # Ensure score is within bounds
        return max(0, min(100, score))
    
    def _resolve_ticker(self, cusip: str, company_name: str) -> Optional[str]:
        """Resolve CUSIP to ticker symbol"""
        
        # Check cache first
        if cusip in self.cusip_to_ticker_cache:
            return self.cusip_to_ticker_cache[cusip]
        
        # Try to resolve using company name patterns
        ticker = self._guess_ticker_from_name(company_name)
        
        if ticker:
            self.cusip_to_ticker_cache[cusip] = ticker
            return ticker
        
        # In a production system, you would use a CUSIP-to-ticker mapping service
        # For now, return None for unmapped securities
        return None
    
    def _guess_ticker_from_name(self, company_name: str) -> Optional[str]:
        """Attempt to guess ticker from company name"""
        
        # Common patterns for major stocks
        name_to_ticker = {
            'APPLE': 'AAPL',
            'MICROSOFT': 'MSFT',
            'AMAZON': 'AMZN',
            'GOOGLE': 'GOOGL',
            'ALPHABET': 'GOOGL',
            'TESLA': 'TSLA',
            'META': 'META',
            'FACEBOOK': 'META',
            'NVIDIA': 'NVDA',
            'BERKSHIRE HATHAWAY': 'BRK.B',
            'JOHNSON & JOHNSON': 'JNJ',
            'PROCTER & GAMBLE': 'PG',
            'WALMART': 'WMT',
            'COCA COLA': 'KO',
            'MASTERCARD': 'MA',
            'VISA': 'V',
            'JPMORGAN': 'JPM',
            'BANK OF AMERICA': 'BAC'
        }
        
        name_upper = company_name.upper()
        
        for pattern, ticker in name_to_ticker.items():
            if pattern in name_upper:
                return ticker
        
        return None


def main():
    """Test the price estimator"""
    logging.basicConfig(level=logging.INFO)
    
    estimator = PriceEstimator()
    
    print("Testing Price Estimator...")
    
    # Test getting quarterly price data
    price_data = estimator._get_quarterly_price_data('AAPL', '2023-10-01', '2023-12-31')
    
    if price_data:
        print(f"AAPL Q4 2023 Data:")
        print(f"  VWAP: ${price_data.vwap:.2f}")
        print(f"  Range: ${price_data.low_price:.2f} - ${price_data.high_price:.2f}")
        print(f"  Quarter return: {(price_data.end_price / price_data.start_price - 1) * 100:.1f}%")
    
    print("Price Estimator test completed")


if __name__ == "__main__":
    main()