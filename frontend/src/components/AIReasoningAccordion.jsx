import { useState } from 'react';
import { ChevronDown, ChevronUp, Bot, CloudSun, Leaf, User } from 'lucide-react';

export default function AIReasoningAccordion({ reasoning }) {
  const [openSection, setOpenSection] = useState(null);

  const sections = [
    {
      key: 'agronomist',
      title: 'Agronomist',
      icon: CloudSun,
      description: 'Weather analysis',
      content: reasoning?.agronomist || 'Weather analysis not available'
    },
    {
      key: 'plant_pathologist',
      title: 'Plant Pathologist',
      icon: Leaf,
      description: 'Disease biology',
      content: reasoning?.plant_pathologist || 'Disease analysis not available'
    },
    {
      key: 'farmer_advisor',
      title: 'Farmer Advisor',
      icon: User,
      description: 'Final recommendations',
      content: reasoning?.farmer_advisor || 'Recommendations compiled'
    }
  ];

  return (
    <div className="ai-reasoning-accordion">
      <h3>AI Reasoning</h3>
      <div className="accordion">
        {sections.map((section) => {
          const Icon = section.icon;
          const isOpen = openSection === section.key;
          
          return (
            <div key={section.key} className="accordion-item">
              <button
                className="accordion-header"
                onClick={() => setOpenSection(isOpen ? null : section.key)}
              >
                <div className="accordion-title">
                  <Icon size={18} />
                  <div>
                    <span className="title-text">{section.title}</span>
                    <span className="title-desc">{section.description}</span>
                  </div>
                </div>
                {isOpen ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
              </button>
              {isOpen && (
                <div className="accordion-content">
                  <p>{section.content}</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
