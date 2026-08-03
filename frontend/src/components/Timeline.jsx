import { Calendar, Clock, AlertCircle, TrendingDown } from 'lucide-react';

export default function Timeline({ timeline }) {
  const steps = [
    { key: 'today', icon: Calendar, label: 'Today' },
    { key: 'tomorrow', icon: Clock, label: 'Tomorrow' },
    { key: 'within_3_days', icon: Clock, label: 'Within 3 Days' },
    { key: 'within_7_days', icon: Calendar, label: 'Within 7 Days' },
    { key: 'if_ignored', icon: AlertCircle, label: 'If Ignored', warning: true }
  ];

  return (
    <div className="timeline">
      {steps.map((step, index) => {
        const Icon = step.icon;
        const content = timeline?.[step.key] || '';
        
        return (
          <div key={step.key} className="timeline-item">
            <div className={`timeline-marker ${step.warning ? 'warning' : ''}`}>
              <Icon size={18} />
            </div>
            <div className="timeline-content">
              <div className="timeline-label">{step.label}</div>
              <div className="timeline-text">{content}</div>
            </div>
            {index < steps.length - 1 && <div className="timeline-line" />}
          </div>
        );
      })}
    </div>
  );
}
