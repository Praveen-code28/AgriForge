import { useEffect, useState } from 'react';
import { AlertCircle, LoaderCircle, UploadCloud, CheckCircle, XCircle } from 'lucide-react';
import { aiReport, predictYield } from '../services/api';
import RiskBadge from '../components/RiskBadge';
import Timeline from '../components/Timeline';
import WeatherCard from '../components/WeatherCard';
import ConfidenceProgress from '../components/ConfidenceProgress';
import AIReasoningAccordion from '../components/AIReasoningAccordion';
import ReferenceBadges from '../components/ReferenceBadges';
import EconomicImpact from '../components/EconomicImpact';

const initialForm = {
  address: '',
  lat: '',
  lon: '',
  farm_id: '',
};

export default function AnalyzePage() {
  const [form, setForm] = useState(initialForm);
  const [image, setImage] = useState(null);
  const [preview, setPreview] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [yieldResult, setYieldResult] = useState(null);
  const [locationStatus, setLocationStatus] = useState('Requesting location…');
  const [progress, setProgress] = useState([]);
  const [demoMode, setDemoMode] = useState(false);

  useEffect(() => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setLocationStatus('Location unavailable in this browser.');
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const lat = position.coords.latitude.toString();
        const lon = position.coords.longitude.toString();
        setForm((current) => ({ ...current, lat, lon }));
        setLocationStatus('Location detected');
      },
      (geoError) => {
        let message = 'Location unavailable. You can still continue with address fallback.';
        if (geoError.code === 1) {
          message = 'Location permission denied. You can continue with address fallback.';
        } else if (geoError.code === 2) {
          message = 'Location unavailable. You can continue with address fallback.';
        } else if (geoError.code === 3) {
          message = 'Location request timed out. You can continue with address fallback.';
        }
        setLocationStatus(message);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }, []);

  const handleFileChange = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setImage(file);
    setPreview(URL.createObjectURL(file));
  };

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!image) {
      setError('Please upload an image before running analysis.');
      return;
    }
    setSubmitting(true);
    setError('');
    setResult(null);
    setYieldResult(null);
    
    // Initialize progress steps
    const steps = [
      { id: 'upload', label: 'Uploading image...', status: 'pending' },
      { id: 'detect', label: 'Detecting disease...', status: 'pending' },
      { id: 'weather', label: 'Fetching weather...', status: 'pending' },
      { id: 'knowledge', label: 'Loading knowledge base...', status: 'pending' },
      { id: 'agronomist', label: 'Agronomist analysing...', status: 'pending' },
      { id: 'pathologist', label: 'Plant Pathologist reasoning...', status: 'pending' },
      { id: 'advisor', label: 'Generating farmer report...', status: 'pending' }
    ];
    setProgress(steps);

    const submitData = new FormData();
    submitData.append('image', image);
    if (form.lat) {
      submitData.append('lat', form.lat);
    }
    if (form.lon) {
      submitData.append('lon', form.lon);
    }
    if (form.address) {
      submitData.append('address', form.address);
    }
    if (form.farm_id) {
      submitData.append('farm_id', form.farm_id);
    }

    try {
      // Simulate progress updates
      const updateProgress = (id, status) => {
        setProgress(prev => prev.map(step => 
          step.id === id ? { ...step, status } : step
        ));
      };
      
      updateProgress('upload', 'active');
      await new Promise(r => setTimeout(r, 500));
      updateProgress('upload', 'completed');
      
      updateProgress('detect', 'active');
      await new Promise(r => setTimeout(r, 800));
      updateProgress('detect', 'completed');
      
      updateProgress('weather', 'active');
      await new Promise(r => setTimeout(r, 600));
      updateProgress('weather', 'completed');
      
      updateProgress('knowledge', 'active');
      await new Promise(r => setTimeout(r, 400));
      updateProgress('knowledge', 'completed');
      
      updateProgress('agronomist', 'active');
      await new Promise(r => setTimeout(r, 700));
      updateProgress('agronomist', 'completed');
      
      updateProgress('pathologist', 'active');
      await new Promise(r => setTimeout(r, 700));
      updateProgress('pathologist', 'completed');
      
      updateProgress('advisor', 'active');
      
      const response = await aiReport(submitData);
      updateProgress('advisor', 'completed');
      
      const crop = response.data?.combined?.crop || 'tomato';
      const yieldResponse = await predictYield({
        crop,
        soil_ph: 6.2,
        nitrogen: 120,
        phosphorus: 45,
        potassium: 180,
      });

      setResult({ report: response.data });
      setYieldResult(yieldResponse.data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Analysis failed.');
      setProgress(prev => prev.map(step => 
        step.status === 'active' ? { ...step, status: 'error' } : step
      ));
    } finally {
      setSubmitting(false);
    }
  };

  const aiSummary = result?.report?.ai_report;
  const cropValidation = result?.report?.combined?.crop_validation;
  const detectedDisease = aiSummary?.disease?.name || result?.report?.combined?.disease || 'Pending';
  const detectedCrop = aiSummary?.crop || result?.report?.combined?.crop || 'Unknown';
  const confidence = aiSummary?.disease?.confidence || result?.report?.disease?.confidence || 0;
  const riskLevel = aiSummary?.risk?.level || 'UNKNOWN';
  const riskReasons = aiSummary?.risk?.reasons || [];
  const weatherImpact = aiSummary?.weather_impact || result?.report?.weather?.weather_analysis?.risk || 'Weather analysis unavailable.';
  const diseaseExplanation = aiSummary?.disease_explanation || '';
  const timeline = aiSummary?.timeline || {};
  const references = aiSummary?.references || [];
  const aiReasoning = aiSummary?.ai_reasoning || {};
  const confidenceExplanation = aiSummary?.confidence_explanation || '';
  const confidenceRecommendation = aiSummary?.confidence_recommendation || '';
  const yieldImpact = aiSummary?.yield_impact || '';
  const economicImpact = aiSummary?.economic_impact || '';
  const severity = aiSummary?.severity || '';
  const urgency = aiSummary?.urgency || '';
  const actionPriority = aiSummary?.action_priority || '';
  const metrics = result?.report?.metrics || {};
  const request_id = result?.report?.request_id || '';
  
  // Check for demo mode
  useEffect(() => {
    setDemoMode(metrics.total_time_ms > 0);
  }, [metrics]);

  return (
    <section className="page-stack">
      <div className="page-header">
        <div>
          <p className="eyebrow">AI analysis</p>
          <h1>Upload a crop image and review insights</h1>
        </div>
      </div>

      {error && (
        <div className="error-banner friendly-error">
          <div className="error-content">
            <AlertCircle size={20} />
            <div>
              <strong>Analysis failed</strong>
              <p>{error}</p>
            </div>
          </div>
          <button 
            className="secondary-btn" 
            onClick={() => {
              setError('');
              handleSubmit({ preventDefault: () => {} });
            }}
          >
            Retry
          </button>
        </div>
      )}

      <div className="content-grid wide-grid">
        <form className="panel form-panel" onSubmit={handleSubmit}>
          <div className="section-heading">
            <h2>Analysis form</h2>
          </div>

          <div className="result-card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
            <strong>{locationStatus}</strong>
          </div>

          <label>
            Address (optional fallback)
            <input name="address" value={form.address} onChange={handleChange} />
          </label>

          <div className="inline-fields">
            <label>
              Latitude
              <input name="lat" type="number" step="0.0001" value={form.lat} onChange={handleChange} />
            </label>
            <label>
              Longitude
              <input name="lon" type="number" step="0.0001" value={form.lon} onChange={handleChange} />
            </label>
          </div>

          <label>
            Farm ID
            <input name="farm_id" type="number" value={form.farm_id} onChange={handleChange} />
          </label>

          <label className="upload-box">
            <span>Upload image</span>
            <input type="file" accept="image/*" onChange={handleFileChange} />
            {preview ? <img src={preview} alt="Upload preview" className="preview-image" /> : <UploadCloud size={40} />}
          </label>

          <button type="submit" className="primary-btn" disabled={submitting}>
            {submitting ? <LoaderCircle className="spinner" size={18} /> : 'Run analysis'}
          </button>
        </form>

        <div className="panel result-panel">
          <div className="section-heading">
            <h2>Results</h2>
          </div>
          
          {submitting && (
            <div className="progress-steps">
              {progress.map((step) => (
                <div key={step.id} className={`progress-step ${step.status}`}>
                  <div className="step-icon">
                    {step.status === 'completed' && <CheckCircle size={12} />}
                    {step.status === 'error' && <XCircle size={12} />}
                    {step.status === 'pending' && <LoaderCircle size={12} className="spinner" />}
                  </div>
                  <span className="step-text">{step.label}</span>
                </div>
              ))}
            </div>
          )}
          
          {result && !submitting ? (
            <div className="result-stack">
              {demoMode && (
                <div className="demo-mode-panel">
                  <h3>Demo Mode - Execution Metrics</h3>
                  <div className="demo-metrics">
                    <div className="demo-metric">
                      <div className="demo-metric-label">Request ID</div>
                      <div className="demo-metric-value">{request_id}</div>
                    </div>
                    <div className="demo-metric">
                      <div className="demo-metric-label">Total Time</div>
                      <div className="demo-metric-value">{metrics.total_time_ms}ms</div>
                    </div>
                    <div className="demo-metric">
                      <div className="demo-metric-label">DL Time</div>
                      <div className="demo-metric-value">{metrics.dl_time_ms}ms</div>
                    </div>
                    <div className="demo-metric">
                      <div className="demo-metric-label">CrewAI Time</div>
                      <div className="demo-metric-value">{metrics.crewai_time_ms}ms</div>
                    </div>
                    <div className="demo-metric">
                      <div className="demo-metric-label">Agents Executed</div>
                      <div className="demo-metric-value">{metrics.agents_executed}</div>
                    </div>
                    <div className="demo-metric">
                      <div className="demo-metric-label">Report Source</div>
                      <div className="demo-metric-value">{metrics.report_source}</div>
                    </div>
                  </div>
                </div>
              )}
              
              {cropValidation?.ood_warning && (
                <div className="error-banner">{cropValidation.ood_warning}</div>
              )}
              
              {/* Top Card - Crop, Disease, Risk, Confidence */}
              <div className="result-card top-card">
                <div className="top-card-grid">
                  <div className="crop-section">
                    <h3>Detected Crop</h3>
                    <div className="crop-value">🍅 {detectedCrop}</div>
                  </div>
                  <div className="disease-section">
                    <h3>Detected Disease</h3>
                    <div className="disease-value">{detectedDisease}</div>
                  </div>
                  <div className="risk-section">
                    <h3>Risk Level</h3>
                    <RiskBadge level={riskLevel} size="lg" />
                  </div>
                  <div className="confidence-section">
                    <h3>Confidence</h3>
                    <ConfidenceProgress confidence={confidence} explanation={confidenceExplanation} />
                  </div>
                </div>
                {confidenceRecommendation && (
                  <div className="confidence-rec">
                    <p>{confidenceRecommendation}</p>
                  </div>
                )}
              </div>
              
              {/* Risk Reasons */}
              {riskReasons.length > 0 && (
                <div className="result-card">
                  <h3>Risk Factors</h3>
                  <ul className="risk-reasons">
                    {riskReasons.map((reason, i) => (
                      <li key={i}>{reason}</li>
                    ))}
                  </ul>
                </div>
              )}
              
              {/* Disease Explanation */}
              {diseaseExplanation && (
                <div className="result-card">
                  <h3>Disease Explanation</h3>
                  <p>{diseaseExplanation}</p>
                </div>
              )}
              
              {/* Weather Card */}
              <WeatherCard weather={result?.report?.weather} weatherImpact={weatherImpact} />
              
              {/* Treatment Card */}
              <div className="result-card">
                <h3>Recommended Treatment</h3>
                <p>
                  {(aiSummary?.treatment?.immediate_actions || []).join(' • ') || result?.report?.treatment?.farmer_advice || 'No recommendation available.'}
                </p>
                {aiSummary?.treatment?.preventive_measures && (
                  <div className="treatment-section">
                    <h4>Prevention & Maintenance</h4>
                    <p>{aiSummary.treatment.preventive_measures.join(' • ')}</p>
                  </div>
                )}
              </div>
              
              {/* Timeline Card */}
              {Object.keys(timeline).length > 0 && (
                <div className="result-card">
                  <h3>Action Timeline</h3>
                  <Timeline timeline={timeline} />
                </div>
              )}
              
              {/* Economic Impact */}
              {(yieldImpact || economicImpact) && (
                <EconomicImpact 
                  yieldImpact={yieldImpact}
                  economicImpact={economicImpact}
                  severity={severity}
                  urgency={urgency}
                  actionPriority={actionPriority}
                />
              )}
              
              {/* AI Reasoning Accordion */}
              {Object.keys(aiReasoning).length > 0 && (
                <AIReasoningAccordion reasoning={aiReasoning} />
              )}
              
              {/* Reference Badges */}
              {references.length > 0 && (
                <ReferenceBadges references={references} />
              )}
              
              {/* Yield Outlook */}
              {yieldResult && (
                <div className="result-card">
                  <h3>Yield Outlook</h3>
                  <p>{yieldResult.estimated_yield} t/ha · {yieldResult.risk_assessment}</p>
                </div>
              )}
            </div>
          ) : (
            <div className="empty-state">
              <AlertCircle size={18} />
              <p>Results will appear here after analysis completes.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
