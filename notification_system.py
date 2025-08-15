"""
Notification System
Handles alerts and notifications for new 13F filings and significant changes
"""

import logging
import smtplib
import json
import requests
from typing import Dict, List, Optional, Any
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
from dataclasses import dataclass
from position_comparator import ComparisonReport
from price_estimator import PriceEstimate


@dataclass
class NotificationConfig:
    """Configuration for notifications"""
    email_enabled: bool = False
    email_smtp_server: str = ""
    email_smtp_port: int = 587
    email_username: str = ""
    email_password: str = ""
    email_recipients: List[str] = None
    
    webhook_enabled: bool = False
    webhook_url: str = ""
    webhook_secret: str = ""
    
    slack_enabled: bool = False
    slack_webhook_url: str = ""
    
    discord_enabled: bool = False
    discord_webhook_url: str = ""
    
    file_output_enabled: bool = True
    file_output_directory: str = "./reports/"


class NotificationSystem:
    """Handles various types of notifications for 13F filing analysis"""
    
    def __init__(self, config: NotificationConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)
    
    def send_filing_alert(self, institution_name: str, filing_date: str, 
                         report: ComparisonReport, price_estimates: Dict[str, PriceEstimate] = None):
        """Send alert for new filing analysis"""
        
        self.logger.info(f"Sending filing alert for {institution_name}")
        
        # Create alert content
        alert_data = self._create_filing_alert_content(institution_name, filing_date, report, price_estimates)
        
        # Send through enabled channels
        if self.config.email_enabled:
            self._send_email_alert(alert_data)
        
        if self.config.webhook_enabled:
            self._send_webhook_alert(alert_data)
        
        if self.config.slack_enabled:
            self._send_slack_alert(alert_data)
        
        if self.config.discord_enabled:
            self._send_discord_alert(alert_data)
        
        if self.config.file_output_enabled:
            self._save_alert_to_file(alert_data)
    
    def send_summary_digest(self, reports: List[Dict], time_period: str = "daily"):
        """Send summary digest of multiple filings"""
        
        self.logger.info(f"Sending {time_period} summary digest")
        
        digest_data = self._create_summary_digest(reports, time_period)
        
        # Send through enabled channels
        if self.config.email_enabled:
            self._send_email_digest(digest_data)
        
        if self.config.slack_enabled:
            self._send_slack_digest(digest_data)
    
    def _create_filing_alert_content(self, institution_name: str, filing_date: str,
                                   report: ComparisonReport, price_estimates: Dict[str, PriceEstimate] = None) -> Dict:
        """Create content for filing alert"""
        
        # Key metrics
        key_metrics = {
            "portfolio_value_change": {
                "amount": report.total_value_change,
                "percent": report.total_value_change_percent
            },
            "new_positions": len(report.new_positions),
            "sold_positions": len(report.sold_positions),
            "holdings_count_change": report.holdings_count_change
        }
        
        # Significant changes
        significant_new = [pos for pos in report.new_positions if pos.current_value > 100_000_000]
        significant_sold = [pos for pos in report.sold_positions if pos.previous_value > 100_000_000]
        significant_increases = [pos for pos in report.increased_positions if abs(pos.value_change) > 100_000_000]
        significant_decreases = [pos for pos in report.decreased_positions if abs(pos.value_change) > 100_000_000]
        
        # Price analysis summary
        price_summary = {}
        if price_estimates:
            total_unrealized_pnl = sum(est.unrealized_pnl for est in price_estimates.values())
            winners = [est for est in price_estimates.values() if est.unrealized_pnl > 0]
            losers = [est for est in price_estimates.values() if est.unrealized_pnl < 0]
            
            price_summary = {
                "total_unrealized_pnl": total_unrealized_pnl,
                "winners_count": len(winners),
                "losers_count": len(losers),
                "best_performer": max(price_estimates.values(), key=lambda x: x.unrealized_pnl_percent) if price_estimates else None,
                "worst_performer": min(price_estimates.values(), key=lambda x: x.unrealized_pnl_percent) if price_estimates else None
            }
        
        return {
            "alert_type": "new_filing",
            "timestamp": datetime.now().isoformat(),
            "institution": {
                "name": institution_name,
                "cik": report.cik,
                "filing_date": filing_date,
                "period_end": report.current_period_end
            },
            "key_metrics": key_metrics,
            "significant_changes": {
                "large_new_positions": [
                    {"name": pos.name, "value": pos.current_value, "percent": pos.current_percent_of_portfolio}
                    for pos in significant_new[:10]
                ],
                "large_exits": [
                    {"name": pos.name, "value": pos.previous_value, "percent": pos.previous_percent_of_portfolio}
                    for pos in significant_sold[:10]
                ],
                "major_increases": [
                    {"name": pos.name, "change": pos.value_change, "change_percent": pos.value_change_percent}
                    for pos in significant_increases[:10]
                ],
                "major_decreases": [
                    {"name": pos.name, "change": pos.value_change, "change_percent": pos.value_change_percent}
                    for pos in significant_decreases[:10]
                ]
            },
            "price_analysis": price_summary,
            "alert_severity": self._calculate_alert_severity(report, price_estimates)
        }
    
    def _create_summary_digest(self, reports: List[Dict], time_period: str) -> Dict:
        """Create summary digest content"""
        
        total_filings = len(reports)
        institutions_with_activity = set()
        total_new_positions = 0
        total_exits = 0
        
        for report in reports:
            institutions_with_activity.add(report['institution']['name'])
            total_new_positions += report['key_metrics']['new_positions']
            total_exits += report['key_metrics']['sold_positions']
        
        return {
            "digest_type": f"{time_period}_summary",
            "timestamp": datetime.now().isoformat(),
            "time_period": time_period,
            "summary": {
                "total_filings": total_filings,
                "active_institutions": len(institutions_with_activity),
                "total_new_positions": total_new_positions,
                "total_exits": total_exits
            },
            "filings": reports
        }
    
    def _calculate_alert_severity(self, report: ComparisonReport, 
                                price_estimates: Dict[str, PriceEstimate] = None) -> str:
        """Calculate severity level for alert"""
        
        score = 0
        
        # Portfolio size change
        if abs(report.total_value_change_percent) > 20:
            score += 3
        elif abs(report.total_value_change_percent) > 10:
            score += 2
        elif abs(report.total_value_change_percent) > 5:
            score += 1
        
        # Large new positions
        large_new_positions = [pos for pos in report.new_positions if pos.current_value > 500_000_000]
        score += len(large_new_positions) * 2
        
        # Large exits
        large_exits = [pos for pos in report.sold_positions if pos.previous_value > 500_000_000]
        score += len(large_exits) * 2
        
        # Significant position changes
        significant_changes = [
            pos for pos in report.increased_positions + report.decreased_positions
            if abs(pos.value_change) > 200_000_000
        ]
        score += len(significant_changes)
        
        # Price performance impact
        if price_estimates:
            total_unrealized = sum(est.unrealized_pnl for est in price_estimates.values())
            if abs(total_unrealized) > 1_000_000_000:  # $1B+
                score += 3
            elif abs(total_unrealized) > 500_000_000:  # $500M+
                score += 2
        
        # Determine severity
        if score >= 8:
            return "critical"
        elif score >= 5:
            return "high"
        elif score >= 2:
            return "medium"
        else:
            return "low"
    
    def _send_email_alert(self, alert_data: Dict):
        """Send email alert"""
        try:
            # Create email content
            subject = f"🚨 13F Alert: {alert_data['institution']['name']} - {alert_data['alert_severity'].upper()}"
            
            # HTML email body
            html_body = self._create_html_email_body(alert_data)
            
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.config.email_username
            msg['To'] = ', '.join(self.config.email_recipients or [])
            
            # Add HTML content
            html_part = MIMEText(html_body, 'html')
            msg.attach(html_part)
            
            # Send email
            with smtplib.SMTP(self.config.email_smtp_server, self.config.email_smtp_port) as server:
                server.starttls()
                server.login(self.config.email_username, self.config.email_password)
                server.send_message(msg)
            
            self.logger.info("Email alert sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send email alert: {e}")
    
    def _send_webhook_alert(self, alert_data: Dict):
        """Send webhook alert"""
        try:
            headers = {'Content-Type': 'application/json'}
            
            if self.config.webhook_secret:
                headers['Authorization'] = f"Bearer {self.config.webhook_secret}"
            
            response = requests.post(
                self.config.webhook_url,
                json=alert_data,
                headers=headers,
                timeout=30
            )
            
            response.raise_for_status()
            self.logger.info("Webhook alert sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send webhook alert: {e}")
    
    def _send_slack_alert(self, alert_data: Dict):
        """Send Slack alert"""
        try:
            # Create Slack-formatted message
            slack_message = self._create_slack_message(alert_data)
            
            response = requests.post(
                self.config.slack_webhook_url,
                json=slack_message,
                timeout=30
            )
            
            response.raise_for_status()
            self.logger.info("Slack alert sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send Slack alert: {e}")
    
    def _send_discord_alert(self, alert_data: Dict):
        """Send Discord alert"""
        try:
            # Create Discord-formatted message
            discord_message = self._create_discord_message(alert_data)
            
            response = requests.post(
                self.config.discord_webhook_url,
                json=discord_message,
                timeout=30
            )
            
            response.raise_for_status()
            self.logger.info("Discord alert sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send Discord alert: {e}")
    
    def _save_alert_to_file(self, alert_data: Dict):
        """Save alert to file"""
        try:
            import os
            
            # Ensure directory exists
            os.makedirs(self.config.file_output_directory, exist_ok=True)
            
            # Create filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            institution = alert_data['institution']['name'].replace(' ', '_').replace('.', '')
            filename = f"{timestamp}_{institution}_alert.json"
            filepath = os.path.join(self.config.file_output_directory, filename)
            
            # Save to file
            with open(filepath, 'w') as f:
                json.dump(alert_data, f, indent=2, default=str)
            
            self.logger.info(f"Alert saved to file: {filepath}")
            
        except Exception as e:
            self.logger.error(f"Failed to save alert to file: {e}")
    
    def _create_html_email_body(self, alert_data: Dict) -> str:
        """Create HTML email body"""
        
        institution = alert_data['institution']
        metrics = alert_data['key_metrics']
        changes = alert_data['significant_changes']
        price_info = alert_data.get('price_analysis', {})
        
        severity_colors = {
            'critical': '#FF0000',
            'high': '#FF6600', 
            'medium': '#FFCC00',
            'low': '#00CC00'
        }
        
        color = severity_colors.get(alert_data['alert_severity'], '#CCCCCC')
        
        html = f"""
        <html>
        <head><title>13F Filing Alert</title></head>
        <body style="font-family: Arial, sans-serif; margin: 20px;">
            <div style="border-left: 5px solid {color}; padding-left: 20px;">
                <h2 style="color: {color};">📊 13F Filing Alert - {alert_data['alert_severity'].upper()}</h2>
                
                <h3>{institution['name']}</h3>
                <p><strong>Filing Date:</strong> {institution['filing_date']}<br>
                <strong>Period End:</strong> {institution['period_end']}<br>
                <strong>CIK:</strong> {institution['cik']}</p>
                
                <h4>Key Metrics</h4>
                <ul>
                    <li><strong>Portfolio Value Change:</strong> ${metrics['portfolio_value_change']['amount']:,.0f} ({metrics['portfolio_value_change']['percent']:+.2f}%)</li>
                    <li><strong>New Positions:</strong> {metrics['new_positions']}</li>
                    <li><strong>Positions Sold:</strong> {metrics['sold_positions']}</li>
                    <li><strong>Holdings Count Change:</strong> {metrics['holdings_count_change']:+d}</li>
                </ul>
        """
        
        # Add significant new positions
        if changes['large_new_positions']:
            html += "<h4>🟢 Major New Positions</h4><ul>"
            for pos in changes['large_new_positions'][:5]:
                html += f"<li><strong>{pos['name']}</strong>: ${pos['value']:,.0f} ({pos['percent']:.2f}% of portfolio)</li>"
            html += "</ul>"
        
        # Add significant exits
        if changes['large_exits']:
            html += "<h4>🔴 Major Exits</h4><ul>"
            for pos in changes['large_exits'][:5]:
                html += f"<li><strong>{pos['name']}</strong>: ${pos['value']:,.0f} ({pos['percent']:.2f}% of portfolio)</li>"
            html += "</ul>"
        
        # Add price analysis if available
        if price_info:
            html += f"""
                <h4>💰 Price Analysis</h4>
                <ul>
                    <li><strong>Estimated Unrealized P&L:</strong> ${price_info['total_unrealized_pnl']:,.0f}</li>
                    <li><strong>Winning Positions:</strong> {price_info['winners_count']}</li>
                    <li><strong>Losing Positions:</strong> {price_info['losers_count']}</li>
                </ul>
            """
        
        html += """
                <hr>
                <p style="color: #666; font-size: 12px;">
                    Generated by 13F Filing Monitor<br>
                    """ + datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC") + """
                </p>
            </div>
        </body>
        </html>
        """
        
        return html
    
    def _create_slack_message(self, alert_data: Dict) -> Dict:
        """Create Slack-formatted message"""
        
        institution = alert_data['institution']
        metrics = alert_data['key_metrics']
        severity = alert_data['alert_severity']
        
        # Severity emojis
        severity_emojis = {
            'critical': '🚨',
            'high': '⚠️',
            'medium': '📊',
            'low': 'ℹ️'
        }
        
        emoji = severity_emojis.get(severity, '📊')
        
        text = f"{emoji} *13F Alert: {institution['name']}* ({severity.upper()})\n"
        text += f"*Period:* {institution['period_end']} | *Filed:* {institution['filing_date']}\n\n"
        
        text += "*Key Changes:*\n"
        text += f"• Portfolio Value: ${metrics['portfolio_value_change']['amount']:,.0f} ({metrics['portfolio_value_change']['percent']:+.1f}%)\n"
        text += f"• New Positions: {metrics['new_positions']}\n"
        text += f"• Exits: {metrics['sold_positions']}\n"
        
        # Add top changes
        changes = alert_data['significant_changes']
        if changes['large_new_positions']:
            text += f"\n*🟢 Top New Position:* {changes['large_new_positions'][0]['name']} (${changes['large_new_positions'][0]['value']:,.0f})"
        
        if changes['large_exits']:
            text += f"\n*🔴 Top Exit:* {changes['large_exits'][0]['name']} (${changes['large_exits'][0]['value']:,.0f})"
        
        return {"text": text}
    
    def _create_discord_message(self, alert_data: Dict) -> Dict:
        """Create Discord-formatted message"""
        
        institution = alert_data['institution']
        metrics = alert_data['key_metrics']
        severity = alert_data['alert_severity']
        
        # Discord embed colors
        colors = {
            'critical': 16711680,  # Red
            'high': 16753920,      # Orange
            'medium': 16776960,    # Yellow
            'low': 65280          # Green
        }
        
        embed = {
            "title": f"📊 13F Filing Alert: {institution['name']}",
            "color": colors.get(severity, 8421504),  # Default gray
            "fields": [
                {
                    "name": "Institution",
                    "value": f"{institution['name']} (CIK: {institution['cik']})",
                    "inline": False
                },
                {
                    "name": "Filing Info",
                    "value": f"Period: {institution['period_end']}\nFiled: {institution['filing_date']}",
                    "inline": True
                },
                {
                    "name": "Portfolio Change",
                    "value": f"${metrics['portfolio_value_change']['amount']:,.0f}\n({metrics['portfolio_value_change']['percent']:+.2f}%)",
                    "inline": True
                },
                {
                    "name": "Activity",
                    "value": f"New: {metrics['new_positions']}\nExits: {metrics['sold_positions']}",
                    "inline": True
                }
            ],
            "footer": {
                "text": f"Alert Severity: {severity.upper()} • {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}"
            }
        }
        
        return {"embeds": [embed]}
    
    def _send_email_digest(self, digest_data: Dict):
        """Send email digest"""
        try:
            subject = f"📈 13F {digest_data['time_period'].title()} Digest - {digest_data['summary']['total_filings']} Filings"
            
            # Create digest email body
            body = self._create_digest_email_body(digest_data)
            
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.config.email_username
            msg['To'] = ', '.join(self.config.email_recipients or [])
            
            html_part = MIMEText(body, 'html')
            msg.attach(html_part)
            
            with smtplib.SMTP(self.config.email_smtp_server, self.config.email_smtp_port) as server:
                server.starttls()
                server.login(self.config.email_username, self.config.email_password)
                server.send_message(msg)
            
            self.logger.info("Email digest sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send email digest: {e}")
    
    def _send_slack_digest(self, digest_data: Dict):
        """Send Slack digest"""
        try:
            summary = digest_data['summary']
            
            text = f"📈 *{digest_data['time_period'].title()} 13F Digest*\n\n"
            text += f"*Summary:*\n"
            text += f"• Total Filings: {summary['total_filings']}\n"
            text += f"• Active Institutions: {summary['active_institutions']}\n"
            text += f"• New Positions: {summary['total_new_positions']}\n"
            text += f"• Exits: {summary['total_exits']}\n"
            
            response = requests.post(
                self.config.slack_webhook_url,
                json={"text": text},
                timeout=30
            )
            
            response.raise_for_status()
            self.logger.info("Slack digest sent successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to send Slack digest: {e}")
    
    def _create_digest_email_body(self, digest_data: Dict) -> str:
        """Create HTML email body for digest"""
        
        summary = digest_data['summary']
        
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; margin: 20px;">
            <h2>📈 {digest_data['time_period'].title()} 13F Filing Digest</h2>
            
            <h3>Summary</h3>
            <ul>
                <li><strong>Total Filings:</strong> {summary['total_filings']}</li>
                <li><strong>Active Institutions:</strong> {summary['active_institutions']}</li>
                <li><strong>Total New Positions:</strong> {summary['total_new_positions']}</li>
                <li><strong>Total Exits:</strong> {summary['total_exits']}</li>
            </ul>
            
            <h3>Recent Filings</h3>
        """
        
        # Add filing summaries
        for filing in digest_data['filings'][:10]:  # Top 10 filings
            institution = filing['institution']
            metrics = filing['key_metrics']
            
            html += f"""
            <div style="border: 1px solid #ccc; margin: 10px 0; padding: 15px;">
                <h4>{institution['name']}</h4>
                <p><strong>Portfolio Change:</strong> ${metrics['portfolio_value_change']['amount']:,.0f} ({metrics['portfolio_value_change']['percent']:+.2f}%)</p>
                <p><strong>Activity:</strong> {metrics['new_positions']} new positions, {metrics['sold_positions']} exits</p>
            </div>
            """
        
        html += """
            <hr>
            <p style="color: #666; font-size: 12px;">
                Generated by 13F Filing Monitor<br>
                """ + datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC") + """
            </p>
        </body>
        </html>
        """
        
        return html


def main():
    """Test the notification system"""
    logging.basicConfig(level=logging.INFO)
    
    # Example configuration
    config = NotificationConfig(
        file_output_enabled=True,
        file_output_directory="./test_reports/"
    )
    
    notification_system = NotificationSystem(config)
    
    print("Testing Notification System...")
    print("System initialized successfully")
    
    # In practice, this would be used with real report data:
    # notification_system.send_filing_alert(institution_name, filing_date, report, price_estimates)


if __name__ == "__main__":
    main()