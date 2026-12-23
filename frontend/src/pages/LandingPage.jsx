import { Link } from 'react-router-dom';
import { Activity, CloudSun, Leaf, ShieldCheck, Sparkles, UploadCloud, Zap, Database, Bot, CheckCircle, TrendingUp } from 'lucide-react';

const features = [
  {
    title: 'Fast disease detection',
    description: 'Upload a crop image and get instant disease insights backed by the AgriForge model.',
    icon: UploadCloud,
  },
  {
    title: 'Weather-aware guidance',
    description: 'Review spray timing, plant stress, and weather risk in one place.',
    icon: CloudSun,
  },
  {
    title: 'Actionable recommendations',
    description: 'Receive treatment guidance and keep a living history of every analysis.',
    icon: ShieldCheck,
  },
];

const benefits = [
  {
    title: 'Save Time',
    description: 'Get instant disease diagnosis instead of waiting days for expert consultation.',
    icon: Zap,
  },
  {
    title: 'Reduce Loss',
    description: 'Early detection prevents crop loss and saves thousands per acre.',
    icon: TrendingUp,
  },
  {
    title: 'Expert Knowledge',
    description: 'Access agricultural knowledge base with treatment recommendations.',
    icon: Database,
  },
  {
    title: 'AI-Powered',
    description: 'Multi-agent AI system provides comprehensive agricultural insights.',
    icon: Bot,
  },
];

const supportedCrops = [
  {
    name: 'Tomato',
    icon: '🍅',
    diseases: 'Bacterial Spot, Early Blight, Late Blight, Leaf Mold, Mosaic Virus, Septoria Leaf Spot, Spider Mites, Target Spot, Yellow Leaf Curl Virus, Healthy',
  },
  {
    name: 'Potato',
    icon: '🥔',
    diseases: 'Early Blight, Late Blight, Healthy',
  },
];

const pipelineSteps = [
  { step: '1', title: 'Upload Image', description: 'Take or upload a photo of your crop' },
  { step: '2', title: 'AI Analysis', description: 'Deep learning detects disease instantly' },
  { step: '3', title: 'Weather Check', description: 'Local weather conditions analyzed' },
  { step: '4', title: 'Expert Report', description: 'Multi-agent AI generates farmer-friendly report' },
];

export default function LandingPage() {
  return (
    <section className="landing-page">
      {/* Hero Section */}
      <div className="hero-section">
        <div className="hero-content">
          <div className="hero-badge">
            <Sparkles size={16} />
            <span>AI-Powered Crop Intelligence</span>
          </div>
          <p className="eyebrow">AI-powered precision agriculture</p>
          <h1>Turn field observations into fast, reliable farm decisions.</h1>
          <p className="hero-description">
            AgriForge helps farmers detect crop disease, review treatment options, and understand weather risks from a single dashboard. Powered by multi-agent AI with deterministic accuracy.
          </p>
          <div className="hero-actions">
            <Link to="/register" className="primary-btn large">Get started free</Link>
            <Link to="/login" className="secondary-btn large">Sign in</Link>
          </div>
          <div className="hero-stats">
            <div className="stat">
              <span className="stat-value">13</span>
              <span className="stat-label">Disease Classes</span>
            </div>
            <div className="stat">
              <span className="stat-value">2</span>
              <span className="stat-label">Supported Crops</span>
            </div>
            <div className="stat">
              <span className="stat-value">3</span>
              <span className="stat-label">AI Agents</span>
            </div>
          </div>
        </div>
        <div className="hero-visual">
          <div className="hero-card">
            <div className="hero-card-header">
              <Sparkles size={18} />
              <span>Live Analysis Demo</span>
            </div>
            <div className="hero-metrics">
              <div className="metric-card">
                <Activity size={20} />
                <strong>Analysis</strong>
                <span>Upload images and get instant results.</span>
              </div>
              <div className="metric-card">
                <Leaf size={20} />
                <strong>Farm records</strong>
                <span>Organize farms and keep every prediction together.</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Features Section */}
      <div className="section features-section">
        <div className="section-header">
          <p className="eyebrow">Features</p>
          <h2>Everything you need for smart farming</h2>
        </div>
        <div className="feature-grid">
          {features.map(({ title, description, icon: Icon }) => (
            <article key={title} className="panel feature-card">
              <div className="feature-icon">
                <Icon size={24} />
              </div>
              <h3>{title}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </div>

      {/* Benefits Section */}
      <div className="section benefits-section">
        <div className="section-header">
          <p className="eyebrow">Benefits</p>
          <h2>Why farmers choose AgriForge</h2>
        </div>
        <div className="benefits-grid">
          {benefits.map(({ title, description, icon: Icon }) => (
            <div key={title} className="benefit-item">
              <div className="benefit-icon">
                <Icon size={20} />
              </div>
              <div>
                <h3>{title}</h3>
                <p>{description}</p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* AI Pipeline Section */}
      <div className="section pipeline-section">
        <div className="section-header">
          <p className="eyebrow">How It Works</p>
          <h2>AI-powered analysis pipeline</h2>
        </div>
        <div className="pipeline-steps">
          {pipelineSteps.map((step) => (
            <div key={step.step} className="pipeline-step">
              <div className="step-number">{step.step}</div>
              <div className="step-content">
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </div>
              {step.step !== '4' && <div className="step-arrow">→</div>}
            </div>
          ))}
        </div>
      </div>

      {/* Supported Crops Section */}
      <div className="section crops-section">
        <div className="section-header">
          <p className="eyebrow">Supported Crops</p>
          <h2>Crop disease detection</h2>
        </div>
        <div className="crops-grid">
          {supportedCrops.map((crop) => (
            <div key={crop.name} className="crop-card">
              <div className="crop-icon">{crop.icon}</div>
              <h3>{crop.name}</h3>
              <p>{crop.diseases}</p>
            </div>
          ))}
        </div>
      </div>

      {/* CTA Section */}
      <div className="section cta-section">
        <div className="cta-content">
          <CheckCircle size={48} className="cta-icon" />
          <h2>Ready to analyze your crops?</h2>
          <p>Upload a tomato or potato leaf photo to receive disease detection, weather risk analysis, and actionable treatment guidance.</p>
          <Link to="/register" className="primary-btn large">Get started now</Link>
        </div>
      </div>
    </section>
  );
}
