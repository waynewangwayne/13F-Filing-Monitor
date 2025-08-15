"""
Position Comparator
Compares 13F filings across quarters to identify position changes
"""

import logging
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass
from enum import Enum
from filing_parser import FilingInfo, Holding


class ChangeType(Enum):
    """Types of position changes"""
    NEW = "NEW"
    SOLD = "SOLD"
    INCREASED = "INCREASED"
    DECREASED = "DECREASED"
    UNCHANGED = "UNCHANGED"


@dataclass
class PositionChange:
    """Represents a change in position between quarters"""
    cusip: str
    name: str
    ticker: Optional[str]
    change_type: ChangeType
    previous_shares: int
    current_shares: int
    previous_value: int
    current_value: int
    shares_change: int
    shares_change_percent: float
    value_change: int
    value_change_percent: float
    current_percent_of_portfolio: float
    previous_percent_of_portfolio: float
    
    @property
    def is_significant(self) -> bool:
        """Check if this is a significant change (>25% by default)"""
        return abs(self.shares_change_percent) >= 25.0


@dataclass
class PortfolioSummary:
    """Summary statistics for a portfolio"""
    total_value: int
    total_holdings: int
    top_10_concentration: float
    top_5_concentration: float
    sector_breakdown: Dict[str, float]
    largest_positions: List[Tuple[str, str, int, float]]  # (cusip, name, value, percent)


@dataclass
class ComparisonReport:
    """Complete comparison report between two filings"""
    institution_name: str
    cik: str
    current_filing_date: str
    previous_filing_date: str
    current_period_end: str
    previous_period_end: str
    
    # Portfolio summaries
    current_summary: PortfolioSummary
    previous_summary: PortfolioSummary
    
    # Position changes categorized
    new_positions: List[PositionChange]
    sold_positions: List[PositionChange]
    increased_positions: List[PositionChange]
    decreased_positions: List[PositionChange]
    unchanged_positions: List[PositionChange]
    
    # Key metrics
    total_value_change: int
    total_value_change_percent: float
    holdings_count_change: int
    
    @property
    def significant_changes(self) -> List[PositionChange]:
        """Get all significant position changes"""
        significant = []
        for changes in [self.new_positions, self.increased_positions, self.decreased_positions]:
            significant.extend([change for change in changes if change.is_significant])
        return significant
    
    @property
    def top_increases_by_value(self) -> List[PositionChange]:
        """Top 10 position increases by dollar value"""
        increases = [change for change in self.increased_positions + self.new_positions]
        return sorted(increases, key=lambda x: x.value_change, reverse=True)[:10]
    
    @property
    def top_decreases_by_value(self) -> List[PositionChange]:
        """Top 10 position decreases by dollar value"""
        decreases = [change for change in self.decreased_positions + self.sold_positions]
        return sorted(decreases, key=lambda x: abs(x.value_change), reverse=True)[:10]


class PositionComparator:
    """Compares 13F filings to identify position changes"""
    
    def __init__(self, significant_change_threshold: float = 25.0):
        self.logger = logging.getLogger(__name__)
        self.significant_change_threshold = significant_change_threshold
    
    def compare_filings(self, current_filing: FilingInfo, 
                       previous_filing: FilingInfo) -> ComparisonReport:
        """
        Compare two filings and generate a comprehensive comparison report
        
        Args:
            current_filing: Most recent filing
            previous_filing: Previous quarter filing
        
        Returns:
            ComparisonReport with detailed analysis
        """
        self.logger.info(f"Comparing filings for {current_filing.institution_name}")
        self.logger.info(f"Current: {current_filing.period_end}, Previous: {previous_filing.period_end}")
        
        # Create holdings maps for easy lookup
        current_holdings = {holding.cusip: holding for holding in current_filing.holdings}
        previous_holdings = {holding.cusip: holding for holding in previous_filing.holdings}
        
        # Identify all CUSIPs across both filings
        all_cusips = set(current_holdings.keys()) | set(previous_holdings.keys())
        
        # Categorize position changes
        new_positions = []
        sold_positions = []
        increased_positions = []
        decreased_positions = []
        unchanged_positions = []
        
        for cusip in all_cusips:
            current_holding = current_holdings.get(cusip)
            previous_holding = previous_holdings.get(cusip)
            
            change = self._analyze_position_change(current_holding, previous_holding, 
                                                 current_filing.total_value, previous_filing.total_value)
            
            if change.change_type == ChangeType.NEW:
                new_positions.append(change)
            elif change.change_type == ChangeType.SOLD:
                sold_positions.append(change)
            elif change.change_type == ChangeType.INCREASED:
                increased_positions.append(change)
            elif change.change_type == ChangeType.DECREASED:
                decreased_positions.append(change)
            else:
                unchanged_positions.append(change)
        
        # Sort position changes by value
        new_positions.sort(key=lambda x: x.current_value, reverse=True)
        sold_positions.sort(key=lambda x: x.previous_value, reverse=True)
        increased_positions.sort(key=lambda x: x.value_change, reverse=True)
        decreased_positions.sort(key=lambda x: abs(x.value_change), reverse=True)
        
        # Create portfolio summaries
        current_summary = self._create_portfolio_summary(current_filing)
        previous_summary = self._create_portfolio_summary(previous_filing)
        
        # Calculate overall portfolio changes
        total_value_change = current_filing.total_value - previous_filing.total_value
        total_value_change_percent = (total_value_change / previous_filing.total_value * 100) if previous_filing.total_value > 0 else 0
        holdings_count_change = current_filing.total_holdings - previous_filing.total_holdings
        
        return ComparisonReport(
            institution_name=current_filing.institution_name,
            cik=current_filing.cik,
            current_filing_date=current_filing.filing_date,
            previous_filing_date=previous_filing.filing_date,
            current_period_end=current_filing.period_end,
            previous_period_end=previous_filing.period_end,
            current_summary=current_summary,
            previous_summary=previous_summary,
            new_positions=new_positions,
            sold_positions=sold_positions,
            increased_positions=increased_positions,
            decreased_positions=decreased_positions,
            unchanged_positions=unchanged_positions,
            total_value_change=total_value_change,
            total_value_change_percent=total_value_change_percent,
            holdings_count_change=holdings_count_change
        )
    
    def _analyze_position_change(self, current_holding: Optional[Holding], 
                               previous_holding: Optional[Holding],
                               current_total_value: int, 
                               previous_total_value: int) -> PositionChange:
        """Analyze the change between two holdings"""
        
        if current_holding and not previous_holding:
            # New position
            return PositionChange(
                cusip=current_holding.cusip,
                name=current_holding.name,
                ticker=current_holding.ticker,
                change_type=ChangeType.NEW,
                previous_shares=0,
                current_shares=current_holding.shares,
                previous_value=0,
                current_value=current_holding.value,
                shares_change=current_holding.shares,
                shares_change_percent=float('inf'),  # Infinite increase
                value_change=current_holding.value,
                value_change_percent=float('inf'),  # Infinite increase
                current_percent_of_portfolio=current_holding.percent_of_portfolio,
                previous_percent_of_portfolio=0.0
            )
        
        elif previous_holding and not current_holding:
            # Sold position
            return PositionChange(
                cusip=previous_holding.cusip,
                name=previous_holding.name,
                ticker=previous_holding.ticker,
                change_type=ChangeType.SOLD,
                previous_shares=previous_holding.shares,
                current_shares=0,
                previous_value=previous_holding.value,
                current_value=0,
                shares_change=-previous_holding.shares,
                shares_change_percent=-100.0,
                value_change=-previous_holding.value,
                value_change_percent=-100.0,
                current_percent_of_portfolio=0.0,
                previous_percent_of_portfolio=previous_holding.percent_of_portfolio
            )
        
        elif current_holding and previous_holding:
            # Position exists in both filings
            shares_change = current_holding.shares - previous_holding.shares
            shares_change_percent = (shares_change / previous_holding.shares * 100) if previous_holding.shares > 0 else 0
            
            value_change = current_holding.value - previous_holding.value
            value_change_percent = (value_change / previous_holding.value * 100) if previous_holding.value > 0 else 0
            
            # Determine change type based on shares change
            if abs(shares_change_percent) < 1.0:  # Less than 1% change considered unchanged
                change_type = ChangeType.UNCHANGED
            elif shares_change > 0:
                change_type = ChangeType.INCREASED
            else:
                change_type = ChangeType.DECREASED
            
            return PositionChange(
                cusip=current_holding.cusip,
                name=current_holding.name,
                ticker=current_holding.ticker,
                change_type=change_type,
                previous_shares=previous_holding.shares,
                current_shares=current_holding.shares,
                previous_value=previous_holding.value,
                current_value=current_holding.value,
                shares_change=shares_change,
                shares_change_percent=shares_change_percent,
                value_change=value_change,
                value_change_percent=value_change_percent,
                current_percent_of_portfolio=current_holding.percent_of_portfolio,
                previous_percent_of_portfolio=previous_holding.percent_of_portfolio
            )
        
        else:
            # This shouldn't happen, but handle it gracefully
            raise ValueError("Invalid position change analysis: both holdings are None")
    
    def _create_portfolio_summary(self, filing: FilingInfo) -> PortfolioSummary:
        """Create summary statistics for a portfolio"""
        
        # Sort holdings by value
        sorted_holdings = sorted(filing.holdings, key=lambda x: x.value, reverse=True)
        
        # Calculate concentration ratios
        top_5_value = sum(h.value for h in sorted_holdings[:5])
        top_10_value = sum(h.value for h in sorted_holdings[:10])
        
        top_5_concentration = (top_5_value / filing.total_value * 100) if filing.total_value > 0 else 0
        top_10_concentration = (top_10_value / filing.total_value * 100) if filing.total_value > 0 else 0
        
        # Create largest positions list
        largest_positions = [
            (h.cusip, h.name, h.value, h.percent_of_portfolio) 
            for h in sorted_holdings[:20]
        ]
        
        # Basic sector breakdown (would need external data for accurate sector mapping)
        # For now, just create placeholder
        sector_breakdown = {"Technology": 0.0, "Healthcare": 0.0, "Finance": 0.0, "Other": 100.0}
        
        return PortfolioSummary(
            total_value=filing.total_value,
            total_holdings=filing.total_holdings,
            top_5_concentration=top_5_concentration,
            top_10_concentration=top_10_concentration,
            sector_breakdown=sector_breakdown,
            largest_positions=largest_positions
        )
    
    def get_key_insights(self, report: ComparisonReport) -> Dict[str, any]:
        """Extract key insights from comparison report"""
        insights = {
            "summary": {
                "institution": report.institution_name,
                "total_value_change": report.total_value_change,
                "total_value_change_percent": report.total_value_change_percent,
                "holdings_count_change": report.holdings_count_change
            },
            "new_positions": {
                "count": len(report.new_positions),
                "total_value": sum(pos.current_value for pos in report.new_positions),
                "largest": report.new_positions[:5] if report.new_positions else []
            },
            "sold_positions": {
                "count": len(report.sold_positions),
                "total_value": sum(pos.previous_value for pos in report.sold_positions),
                "largest": report.sold_positions[:5] if report.sold_positions else []
            },
            "significant_increases": [
                pos for pos in report.increased_positions 
                if pos.value_change >= 100_000_000  # $100M+ increases
            ],
            "significant_decreases": [
                pos for pos in report.decreased_positions 
                if abs(pos.value_change) >= 100_000_000  # $100M+ decreases
            ],
            "concentration_change": {
                "top_10_current": report.current_summary.top_10_concentration,
                "top_10_previous": report.previous_summary.top_10_concentration,
                "change": report.current_summary.top_10_concentration - report.previous_summary.top_10_concentration
            }
        }
        
        return insights


def main():
    """Test the position comparator"""
    logging.basicConfig(level=logging.INFO)
    
    comparator = PositionComparator()
    
    print("Testing Position Comparator...")
    print("Comparator initialized successfully")
    
    # In practice, this would be used with parsed filings from filing_parser.py:
    # current_filing = parser.parse_filing_content(current_content)
    # previous_filing = parser.parse_filing_content(previous_content)
    # report = comparator.compare_filings(current_filing, previous_filing)


if __name__ == "__main__":
    main()