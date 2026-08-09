import { ShieldCheck, ShieldAlert, Leaf, Droplets, FlaskConical, ListChecks, AlertTriangle, Clock, UserRound, BookOpenCheck } from 'lucide-react';

const sectionOrder = [
  { key: 'immediate_actions', title: 'Immediate Action', icon: ListChecks, numbered: true },
  { key: 'plant_care', title: 'Plant Care', icon: Leaf },
  { key: 'environmental_management', title: 'Environmental Management', icon: Droplets },
  { key: 'preventive_measures', title: 'Prevention & Maintenance', icon: Leaf },
  { key: 'monitoring_schedule', title: 'Monitoring Schedule', icon: Clock },
];

function ChemicalCard({ record }) {
  const rows = [
    ['Active Ingredient', record.active_ingredient],
    ['Product Name', record.product_name],
    ['Registration Status', record.registration_status],
    ['Approved Countries', (record.approved_country || []).join(', ')],
    ['Approved Crops', (record.approved_crop || []).join(', ')],
    ['Approved Diseases', (record.approved_disease || []).join(', ')],
    ['Application Rate', record.application_rate],
    ['Water Volume', record.water_volume],
    ['Application Method', record.application_method],
    ['Spray Interval', record.spray_interval],
    ['Maximum Applications', record.maximum_applications],
    ['Pre-Harvest Interval', record.pre_harvest_interval],
    ['Re-Entry Interval', record.re_entry_interval],
  ].filter(([, value]) => value);

  const lists = [
    ['Protective Equipment', record.ppe_requirements],
    ['Mixing Restrictions', record.mixing_restrictions],
    ['Resistance Management', record.rotation_requirements],
  ].filter(([, value]) => value && value.length);

  return (
    <div className="verified-chemical">
      <div className="verified-chemical-header">
        <span className="verified-chemical-name">{record.active_ingredient}</span>
        {record.product_name && <span className="verified-chemical-product">{record.product_name}</span>}
      </div>
      <table className="verified-chemical-table">
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <td className="chemical-label">{label}</td>
              <td>{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {lists.map(([title, items]) => (
        <div key={title} className="treatment-subsection">
          <h5>{title}</h5>
          <ul>
            {items.map((item, i) => <li key={i}>{item}</li>)}
          </ul>
        </div>
      ))}
    </div>
  );
}

export default function TreatmentPlanCard({ treatment }) {
  const t = treatment || {};

  const chemicalRecords = Array.isArray(t.chemical_treatment) ? t.chemical_treatment : [];
  const chemicalVerified = Boolean(t.chemical_verified) && chemicalRecords.length > 0;
  const verificationMessage = t.verification_message || '';

  const contactExpertWhen = t.contact_expert_when || '';
  const sources = Array.isArray(t.treatment_sources) ? t.treatment_sources : [];

  const listSections = sectionOrder
    .map(({ key, title, icon: Icon, numbered }) => ({
      key, title, Icon, numbered,
      items: Array.isArray(t[key]) ? t[key] : [],
    }))
    .filter(({ items }) => items.length > 0);

  return (
    <div className="result-card treatment-plan-card">
      <h3>Recommended Treatment</h3>

      {chemicalVerified ? (
        <div className="verification-badge verified">
          <ShieldCheck size={18} />
          <span>Verified Treatment Information</span>
        </div>
      ) : (
        <div className="verification-badge unverified">
          <ShieldAlert size={18} />
          <span>Regulatory verification unavailable</span>
        </div>
      )}

      {verificationMessage && (
        <div className={`verification-message ${chemicalVerified ? 'verified' : 'unverified'}`}>
          <p>{verificationMessage}</p>
        </div>
      )}

      {listSections.map(({ key, title, Icon, numbered, items }) => (
        <div className="treatment-section" key={key}>
          <h4><Icon size={15} /> {title}</h4>
          {numbered ? (
            <ol className="treatment-list numbered">
              {items.map((item, i) => <li key={i}>{item}</li>)}
            </ol>
          ) : (
            <ul className="treatment-list">
              {items.map((item, i) => <li key={i}>{item}</li>)}
            </ul>
          )}
        </div>
      ))}

      {chemicalRecords.length > 0 && (
        <div className="treatment-section">
          <h4><FlaskConical size={15} /> Verified Chemical Treatment</h4>
          {chemicalRecords.map((record, i) => <ChemicalCard key={i} record={record} />)}
        </div>
      )}

      {(() => {
        const appInstructions = Array.isArray(t.application_instructions) ? t.application_instructions : [];
        const usageLimits = Array.isArray(t.usage_limits) ? t.usage_limits : [];
        const safety = Array.isArray(t.safety_precautions) ? t.safety_precautions : [];
        const extra = [
          ['Application Instructions', appInstructions],
          ['Usage Limits', usageLimits],
          ['Safety Precautions', safety],
        ].filter(([, items]) => items.length > 0);
        if (extra.length === 0) return null;
        return extra.map(([title, items]) => (
          <div className="treatment-section" key={title}>
            <h4><ListChecks size={15} /> {title}</h4>
            <ul className="treatment-list">
              {items.map((item, i) => <li key={i}>{item}</li>)}
            </ul>
          </div>
        ));
      })()}

      {contactExpertWhen && (
        <div className="treatment-section contact-expert">
          <h4><UserRound size={15} /> Contact an Expert When</h4>
          <p>{contactExpertWhen}</p>
        </div>
      )}

      {sources.length > 0 && (
        <div className="treatment-section">
          <h4><BookOpenCheck size={15} /> Sources</h4>
          <ul className="treatment-list sources">
            {sources.map((source, i) => <li key={i}>{source}</li>)}
          </ul>
        </div>
      )}

      {!chemicalVerified && !contactExpertWhen && !sources.length && !listSections.length && (
        <p className="no-treatment-note">
          <AlertTriangle size={14} /> No treatment recommendation is available for this situation. Consult a local agricultural extension officer.
        </p>
      )}
    </div>
  );
}
