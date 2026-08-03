import { ShieldAlert, ShieldCheck, AlertTriangle } from 'lucide-react';

export default function RiskBadge({ level, size = 'md' }) {
  const config = {
    LOW: {
      color: '#2e7d32',
      bgColor: '#e8f5e9',
      icon: ShieldCheck,
      label: 'LOW'
    },
    MODERATE: {
      color: '#f57c00',
      bgColor: '#fff3e0',
      icon: AlertTriangle,
      label: 'MODERATE'
    },
    HIGH: {
      color: '#e65100',
      bgColor: '#ffe0b2',
      icon: AlertTriangle,
      label: 'HIGH'
    },
    CRITICAL: {
      color: '#c62828',
      bgColor: '#ffebee',
      icon: ShieldAlert,
      label: 'CRITICAL'
    }
  };

  const { color, bgColor, icon: Icon, label } = config[level] || config.LOW;

  const sizeClasses = {
    sm: 'px-2 py-1 text-xs',
    md: 'px-3 py-1.5 text-sm',
    lg: 'px-4 py-2 text-base'
  };

  return (
    <div
      className={`inline-flex items-center gap-1.5 rounded-full font-semibold ${sizeClasses[size]}`}
      style={{ backgroundColor: bgColor, color }}
    >
      <Icon size={size === 'sm' ? 14 : size === 'lg' ? 20 : 16} />
      {label}
    </div>
  );
}
