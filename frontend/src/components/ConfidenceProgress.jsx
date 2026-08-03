import { CheckCircle, AlertCircle } from 'lucide-react';

export default function ConfidenceProgress({ confidence, explanation }) {
  const percentage = Math.round((confidence || 0) * 100);
  const circumference = 2 * Math.PI * 40;
  const offset = circumference - (percentage / 100) * circumference;
  
  const getColor = () => {
    if (percentage >= 90) return '#2e7d32';
    if (percentage >= 70) return '#f57c00';
    return '#c62828';
  };

  return (
    <div className="confidence-progress">
      <div className="progress-circle">
        <svg width="100" height="100" viewBox="0 0 100 100">
          <circle
            cx="50"
            cy="50"
            r="40"
            fill="none"
            stroke="#e8f5e9"
            strokeWidth="8"
          />
          <circle
            cx="50"
            cy="50"
            r="40"
            fill="none"
            stroke={getColor()}
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{ transform: 'rotate(-90deg)', transformOrigin: '50% 50%' }}
          />
        </svg>
        <div className="progress-text">
          <span className="percentage">{percentage}%</span>
          <span className="label">Confidence</span>
        </div>
      </div>
      
      {explanation && (
        <div className="confidence-explanation">
          {percentage >= 90 && <CheckCircle size={16} className="icon-success" />}
          {percentage < 70 && <AlertCircle size={16} className="icon-warning" />}
          <p>{explanation}</p>
        </div>
      )}
    </div>
  );
}
