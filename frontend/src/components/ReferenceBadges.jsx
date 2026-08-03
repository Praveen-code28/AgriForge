import { Cpu, CloudSun, Database, Bot, Search } from 'lucide-react';

export default function ReferenceBadges({ references }) {
  const refConfig = {
    'Deep Learning': { icon: Cpu, color: '#1976d2', bgColor: '#e3f2fd' },
    'Weather Analysis': { icon: CloudSun, color: '#0288d1', bgColor: '#e1f5fe' },
    'Knowledge Base': { icon: Database, color: '#388e3c', bgColor: '#e8f5e9' },
    'CrewAI': { icon: Bot, color: '#7b1fa2', bgColor: '#f3e5f5' },
    'Trusted Search': { icon: Search, color: '#f57c00', bgColor: '#fff3e0' }
  };

  if (!references || references.length === 0) {
    return null;
  }

  return (
    <div className="reference-badges">
      <h3>Sources</h3>
      <div className="badges">
        {references.map((ref, index) => {
          const config = refConfig[ref.source] || { icon: Database, color: '#666', bgColor: '#f5f5f5' };
          const Icon = config.icon;
          
          return (
            <div
              key={index}
              className="badge"
              style={{ backgroundColor: config.bgColor, color: config.color }}
            >
              <Icon size={14} />
              <span>{ref.source}</span>
              <span className="badge-field">{ref.field}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
