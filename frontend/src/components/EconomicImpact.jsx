import { TrendingDown, DollarSign, AlertTriangle, Clock } from 'lucide-react';

export default function EconomicImpact({ yieldImpact, economicImpact, severity, urgency, actionPriority }) {
  return (
    <div className="economic-impact">
      <h3>Economic Impact</h3>
      
      <div className="impact-grid">
        <div className="impact-card">
          <TrendingDown size={20} className="impact-icon loss" />
          <div>
            <div className="impact-value">{yieldImpact || '--'}</div>
            <div className="impact-label">Yield Reduction</div>
          </div>
        </div>
        
        <div className="impact-card">
          <DollarSign size={20} className="impact-icon money" />
          <div>
            <div className="impact-value">{economicImpact || '--'}</div>
            <div className="impact-label">Estimated Loss</div>
          </div>
        </div>
      </div>
      
      <div className="impact-metrics">
        <div className="metric-row">
          <span className="metric-label">Severity:</span>
          <span className="metric-value">{severity || '--'}</span>
        </div>
        <div className="metric-row">
          <span className="metric-label">Urgency:</span>
          <span className="metric-value urgency">{urgency || '--'}</span>
        </div>
        <div className="metric-row">
          <span className="metric-label">Priority:</span>
          <span className="metric-value priority">{actionPriority || '--'}</span>
        </div>
      </div>
    </div>
  );
}
