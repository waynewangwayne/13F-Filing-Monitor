"""
Report Generator
Creates comprehensive summary reports for 13F filing analysis
"""

import logging
import json
from typing import Dict, List, Optional
from datetime import datetime
from dataclasses import asdict
from position_comparator import ComparisonReport, PositionChange, ChangeType
from price_estimator import PriceEstimate
from filing_parser import FilingInfo


class ReportGenerator:
    """Generates comprehensive analysis reports for 13F filings"""
    
    def __init__(self, config: Dict = None):
        self.config = config or {
            'currency_format': 'USD',
            'large_position_threshold': 100_000_000,  # $100M
            'significant_change_threshold': 25.0,      # 25%
            'include_price_analysis': True
        }
        
        self.logger = logging.getLogger(__name__)
    
    def generate_comprehensive_report(self, comparison: ComparisonReport, 
                                    price_estimates: Dict[str, PriceEstimate] = None) -> Dict:
        """Generate a comprehensive analysis report"""
        
        self.logger.info(f"Generating report for {comparison.institution_name}")
        
        report = {
            "report_metadata": self._create_report_metadata(comparison),
            "executive_summary": self._create_executive_summary(comparison, price_estimates),
            "portfolio_overview": self._create_portfolio_overview(comparison),
            "position_changes": self._create_position_changes_section(comparison),
            "price_analysis": self._create_price_analysis_section(comparison, price_estimates),
            "key_insights": self._create_key_insights(comparison, price_estimates),
            "alerts": self._create_alerts(comparison, price_estimates)
        }
        
        return report
    
    def _create_report_metadata(self, comparison: ComparisonReport) -> Dict:
        """Create report metadata section"""
        return {
            "institution_name": comparison.institution_name,
            "cik": comparison.cik,
            "report_generated": datetime.now().isoformat(),
            "current_filing": {
                "filing_date": comparison.current_filing_date,
                "period_end": comparison.current_period_end
            },
            "previous_filing": {
                "filing_date": comparison.previous_filing_date,
                "period_end": comparison.previous_period_end
            },
            "analysis_version": "1.0"
        }
    
    def _create_executive_summary(self, comparison: ComparisonReport, 
                                price_estimates: Dict[str, PriceEstimate] = None) -> Dict:
        """Create executive summary with key metrics"""
        
        # Calculate key statistics
        new_positions_value = sum(pos.current_value for pos in comparison.new_positions)
        sold_positions_value = sum(pos.previous_value for pos in comparison.sold_positions)
        
        # Price analysis summary
        price_summary = {}
        if price_estimates:
            total_unrealized_pnl = sum(est.unrealized_pnl for est in price_estimates.values())
            avg_confidence = sum(est.confidence_score for est in price_estimates.values()) / len(price_estimates)
            
            price_summary = {
                "estimated_unrealized_pnl": self._format_currency(total_unrealized_pnl),
                "average_confidence_score": round(avg_confidence, 1),
                "positions_analyzed": len(price_estimates)
            }
        
        return {
            "portfolio_value": {
                "current": self._format_currency(comparison.current_summary.total_value),
                "previous": self._format_currency(comparison.previous_summary.total_value),
                "change": self._format_currency(comparison.total_value_change),
                "change_percent": round(comparison.total_value_change_percent, 2)
            },
            "holdings_count": {
                "current": comparison.current_summary.total_holdings,
                "previous": comparison.previous_summary.total_holdings,
                "change": comparison.holdings_count_change
            },
            "activity_summary": {
                "new_positions": {
                    "count": len(comparison.new_positions),
                    "total_value": self._format_currency(new_positions_value)
                },
                "sold_positions": {
                    "count": len(comparison.sold_positions),
                    "total_value": self._format_currency(sold_positions_value)
                },
                "increased_positions": len(comparison.increased_positions),
                "decreased_positions": len(comparison.decreased_positions)
            },
            "concentration": {
                "top_10_current": f"{comparison.current_summary.top_10_concentration:.1f}%",
                "top_10_previous": f"{comparison.previous_summary.top_10_concentration:.1f}%",
                "change": f"{comparison.current_summary.top_10_concentration - comparison.previous_summary.top_10_concentration:+.1f}%"
            },
            "price_analysis": price_summary
        }
    
    def _create_portfolio_overview(self, comparison: ComparisonReport) -> Dict:
        """Create portfolio overview section"""
        
        current_top_10 = comparison.current_summary.largest_positions[:10]
        previous_top_10 = comparison.previous_summary.largest_positions[:10]
        
        return {
            "current_portfolio": {
                "total_value": self._format_currency(comparison.current_summary.total_value),
                "total_holdings": comparison.current_summary.total_holdings,
                "top_10_concentration": f"{comparison.current_summary.top_10_concentration:.1f}%",
                "top_5_concentration": f"{comparison.current_summary.top_5_concentration:.1f}%",
                "largest_positions": [
                    {
                        "cusip": pos[0],
                        "name": pos[1],
                        "value": self._format_currency(pos[2]),
                        "percent_of_portfolio": f"{pos[3]:.2f}%"
                    }
                    for pos in current_top_10
                ]
            },
            "previous_portfolio": {
                "total_value": self._format_currency(comparison.previous_summary.total_value),
                "total_holdings": comparison.previous_summary.total_holdings,
                "top_10_concentration": f"{comparison.previous_summary.top_10_concentration:.1f}%",
                "top_5_concentration": f"{comparison.previous_summary.top_5_concentration:.1f}%"
            }
        }
    
    def _create_position_changes_section(self, comparison: ComparisonReport) -> Dict:
        """Create detailed position changes section"""
        
        return {
            "new_positions": self._format_position_changes(comparison.new_positions),
            "sold_positions": self._format_position_changes(comparison.sold_positions),
            "increased_positions": self._format_position_changes(comparison.increased_positions[:20]),  # Top 20
            "decreased_positions": self._format_position_changes(comparison.decreased_positions[:20]),  # Top 20
            "summary": {
                "largest_new_position": self._get_largest_position_change(comparison.new_positions),
                "largest_exit": self._get_largest_position_change(comparison.sold_positions),
                "largest_increase": self._get_largest_increase(comparison.increased_positions),
                "largest_decrease": self._get_largest_decrease(comparison.decreased_positions)
            }
        }
    
    def _create_price_analysis_section(self, comparison: ComparisonReport, 
                                     price_estimates: Dict[str, PriceEstimate] = None) -> Dict:
        """Create price analysis section"""
        
        if not price_estimates:
            return {"message": "Price analysis not available"}
        
        # Group estimates by performance
        winners = []
        losers = []
        neutral = []
        
        for cusip, estimate in price_estimates.items():
            if estimate.unrealized_pnl_percent > 5:
                winners.append(estimate)
            elif estimate.unrealized_pnl_percent < -5:
                losers.append(estimate)
            else:
                neutral.append(estimate)
        
        # Sort by unrealized P&L
        winners.sort(key=lambda x: x.unrealized_pnl, reverse=True)
        losers.sort(key=lambda x: x.unrealized_pnl)
        
        # Analyze buying patterns
        buying_patterns = self._analyze_buying_patterns(list(price_estimates.values()))
        
        return {
            "overview": {
                "total_positions_analyzed": len(price_estimates),
                "total_unrealized_pnl": self._format_currency(sum(est.unrealized_pnl for est in price_estimates.values())),
                "average_confidence_score": round(sum(est.confidence_score for est in price_estimates.values()) / len(price_estimates), 1),
                "winners": len(winners),
                "losers": len(losers),
                "neutral": len(neutral)
            },
            "top_performers": self._format_price_estimates(winners[:10]),
            "underperformers": self._format_price_estimates(losers[:10]),
            "buying_patterns": buying_patterns,
            "key_insights": self._generate_price_insights(price_estimates)
        }
    
    def _create_key_insights(self, comparison: ComparisonReport, 
                           price_estimates: Dict[str, PriceEstimate] = None) -> List[Dict]:
        """Generate key insights from the analysis"""
        
        insights = []
        
        # Portfolio size changes
        if abs(comparison.total_value_change_percent) > 10:
            insights.append({
                "type": "portfolio_size",
                "severity": "high" if abs(comparison.total_value_change_percent) > 20 else "medium",
                "message": f"Portfolio value changed by {comparison.total_value_change_percent:+.1f}% ({self._format_currency(comparison.total_value_change)})"
            })
        
        # New positions
        large_new_positions = [pos for pos in comparison.new_positions if pos.current_value > self.config['large_position_threshold']]
        if large_new_positions:
            insights.append({
                "type": "new_positions",
                "severity": "high",
                "message": f"Added {len(large_new_positions)} new positions over ${self.config['large_position_threshold']:,}",
                "details": [pos.name for pos in large_new_positions[:5]]
            })
        
        # Major exits
        large_exits = [pos for pos in comparison.sold_positions if pos.previous_value > self.config['large_position_threshold']]
        if large_exits:
            insights.append({
                "type": "exits",
                "severity": "high", 
                "message": f"Exited {len(large_exits)} positions over ${self.config['large_position_threshold']:,}",
                "details": [pos.name for pos in large_exits[:5]]
            })
        
        # Concentration changes
        concentration_change = comparison.current_summary.top_10_concentration - comparison.previous_summary.top_10_concentration
        if abs(concentration_change) > 5:
            direction = "increased" if concentration_change > 0 else "decreased"
            insights.append({
                "type": "concentration",
                "severity": "medium",
                "message": f"Portfolio concentration {direction} by {abs(concentration_change):.1f}% (top 10 holdings)"
            })
        
        # Price analysis insights
        if price_estimates:
            total_unrealized = sum(est.unrealized_pnl for est in price_estimates.values())
            if abs(total_unrealized) > 1_000_000_000:  # $1B
                performance = "outperforming" if total_unrealized > 0 else "underperforming"
                insights.append({
                    "type": "performance",
                    "severity": "high",
                    "message": f"New positions are {performance} with estimated unrealized P&L of {self._format_currency(total_unrealized)}"
                })
        
        return insights
    
    def _create_alerts(self, comparison: ComparisonReport, 
                      price_estimates: Dict[str, PriceEstimate] = None) -> List[Dict]:
        """Create alerts for significant changes"""
        
        alerts = []
        
        # Large new positions
        for pos in comparison.new_positions:
            if pos.current_value > self.config['large_position_threshold']:
                alerts.append({
                    "type": "new_large_position",
                    "severity": "high",
                    "symbol": pos.ticker or pos.cusip,
                    "name": pos.name,
                    "value": self._format_currency(pos.current_value),
                    "percent_of_portfolio": f"{pos.current_percent_of_portfolio:.2f}%"
                })
        
        # Large exits
        for pos in comparison.sold_positions:
            if pos.previous_value > self.config['large_position_threshold']:
                alerts.append({
                    "type": "large_exit",
                    "severity": "high",
                    "symbol": pos.ticker or pos.cusip,
                    "name": pos.name,
                    "value": self._format_currency(pos.previous_value),
                    "percent_of_portfolio": f"{pos.previous_percent_of_portfolio:.2f}%"
                })
        
        # Significant increases
        for pos in comparison.increased_positions:
            if abs(pos.shares_change_percent) > self.config['significant_change_threshold'] and pos.value_change > 50_000_000:
                alerts.append({
                    "type": "significant_increase",
                    "severity": "medium",
                    "symbol": pos.ticker or pos.cusip,
                    "name": pos.name,
                    "change_percent": f"{pos.shares_change_percent:+.1f}%",
                    "change_value": self._format_currency(pos.value_change)
                })
        
        return alerts
    
    def _format_position_changes(self, changes: List[PositionChange]) -> List[Dict]:
        """Format position changes for report"""
        return [
            {
                "cusip": change.cusip,
                "name": change.name,
                "ticker": change.ticker,
                "current_shares": change.current_shares,
                "previous_shares": change.previous_shares,
                "shares_change": change.shares_change,
                "shares_change_percent": f"{change.shares_change_percent:+.2f}%",
                "current_value": self._format_currency(change.current_value),
                "previous_value": self._format_currency(change.previous_value),
                "value_change": self._format_currency(change.value_change),
                "value_change_percent": f"{change.value_change_percent:+.2f}%",
                "current_portfolio_percent": f"{change.current_percent_of_portfolio:.2f}%"
            }
            for change in changes
        ]
    
    def _format_price_estimates(self, estimates: List[PriceEstimate]) -> List[Dict]:
        """Format price estimates for report"""
        return [
            {
                "cusip": est.cusip,
                "ticker": est.ticker,
                "estimated_avg_price": f"${est.estimated_avg_price:.2f}",
                "current_price": f"${est.current_price:.2f}",
                "unrealized_pnl": self._format_currency(est.unrealized_pnl),
                "unrealized_pnl_percent": f"{est.unrealized_pnl_percent:+.2f}%",
                "confidence_score": f"{est.confidence_score:.1f}/100",
                "price_momentum": est.price_momentum,
                "quarter_performance": f"{((est.quarter_end_price / est.quarter_start_price) - 1) * 100:+.1f}%"
            }
            for est in estimates
        ]
    
    def _analyze_buying_patterns(self, estimates: List[PriceEstimate]) -> Dict:
        """Analyze buying patterns from price estimates"""
        
        patterns = {"buying_dips": 0, "buying_momentum": 0, "accumulating": 0}
        
        for est in estimates:
            patterns[est.price_momentum] += 1
        
        total = len(estimates)
        
        return {
            "buying_dips": f"{patterns['buying_dips'] / total * 100:.1f}%" if total > 0 else "0%",
            "buying_momentum": f"{patterns['buying_momentum'] / total * 100:.1f}%" if total > 0 else "0%",
            "accumulating": f"{patterns['accumulating'] / total * 100:.1f}%" if total > 0 else "0%",
            "dominant_pattern": max(patterns.items(), key=lambda x: x[1])[0] if patterns else "unknown"
        }
    
    def _generate_price_insights(self, price_estimates: Dict[str, PriceEstimate]) -> List[str]:
        """Generate insights from price analysis"""
        
        insights = []
        estimates = list(price_estimates.values())
        
        if not estimates:
            return insights
        
        # Performance insights
        winners = [est for est in estimates if est.unrealized_pnl_percent > 10]
        if len(winners) > len(estimates) * 0.6:
            insights.append(f"Strong timing: {len(winners)} of {len(estimates)} new positions are up >10%")
        
        # Confidence insights
        high_confidence = [est for est in estimates if est.confidence_score > 70]
        if len(high_confidence) > len(estimates) * 0.8:
            insights.append(f"High confidence analysis: {len(high_confidence)} positions have >70% confidence scores")
        
        # Pattern insights
        dip_buyers = [est for est in estimates if est.price_momentum == "buying_dips"]
        if len(dip_buyers) > len(estimates) * 0.5:
            insights.append("Opportunistic strategy: majority of positions acquired during price weakness")
        
        return insights
    
    def _get_largest_position_change(self, changes: List[PositionChange]) -> Optional[Dict]:
        """Get the largest position change by value"""
        if not changes:
            return None
        
        largest = max(changes, key=lambda x: max(x.current_value, x.previous_value))
        return {
            "name": largest.name,
            "ticker": largest.ticker,
            "value": self._format_currency(max(largest.current_value, largest.previous_value))
        }
    
    def _get_largest_increase(self, changes: List[PositionChange]) -> Optional[Dict]:
        """Get the largest increase by value"""
        if not changes:
            return None
        
        largest = max(changes, key=lambda x: x.value_change)
        return {
            "name": largest.name,
            "ticker": largest.ticker,
            "change": self._format_currency(largest.value_change),
            "change_percent": f"{largest.shares_change_percent:+.1f}%"
        }
    
    def _get_largest_decrease(self, changes: List[PositionChange]) -> Optional[Dict]:
        """Get the largest decrease by value"""
        if not changes:
            return None
        
        largest = max(changes, key=lambda x: abs(x.value_change))
        return {
            "name": largest.name,
            "ticker": largest.ticker,
            "change": self._format_currency(largest.value_change),
            "change_percent": f"{largest.shares_change_percent:+.1f}%"
        }
    
    def _format_currency(self, value: float) -> str:
        """Format currency values"""
        if abs(value) >= 1_000_000_000:
            return f"${value / 1_000_000_000:.2f}B"
        elif abs(value) >= 1_000_000:
            return f"${value / 1_000_000:.1f}M"
        elif abs(value) >= 1_000:
            return f"${value / 1_000:.0f}K"
        else:
            return f"${value:.2f}"
    
    def save_report_to_file(self, report: Dict, filename: str, format_type: str = 'json'):
        """Save report to file"""
        
        try:
            if format_type.lower() == 'json':
                with open(filename, 'w') as f:
                    json.dump(report, f, indent=2)
            else:
                raise ValueError(f"Unsupported format: {format_type}")
            
            self.logger.info(f"Report saved to {filename}")
            
        except Exception as e:
            self.logger.error(f"Failed to save report: {e}")
            raise


def main():
    """Test the report generator"""
    logging.basicConfig(level=logging.INFO)
    
    generator = ReportGenerator()
    
    print("Testing Report Generator...")
    print("Generator initialized successfully")
    
    # In practice, this would be used with comparison data:
    # report = generator.generate_comprehensive_report(comparison, price_estimates)
    # generator.save_report_to_file(report, 'berkshire_q4_2023_report.json')


if __name__ == "__main__":
    main()