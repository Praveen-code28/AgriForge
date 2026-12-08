import { Cloud, Droplets, Wind, Thermometer, CloudRain } from 'lucide-react';

export default function WeatherCard({ weather, weatherImpact }) {
  const current = weather?.current_weather || {};
  const temp = current.temperature;
  const humidity = current.humidity;
  const rainfall = current.rainfall;
  const condition = current.condition;
  const wind = current.wind_speed;

  return (
    <div className="weather-card">
      <div className="weather-header">
        <h3>Weather Conditions</h3>
        <div className="weather-condition">
          <Cloud size={20} />
          <span>{condition || 'Unknown'}</span>
        </div>
      </div>
      
      <div className="weather-grid">
        <div className="weather-metric">
          <Thermometer size={18} className="metric-icon" />
          <div>
            <div className="metric-value">{temp != null ? `${temp}°C` : '--'}</div>
            <div className="metric-label">Temperature</div>
          </div>
        </div>
        
        <div className="weather-metric">
          <Droplets size={18} className="metric-icon" />
          <div>
            <div className="metric-value">{humidity != null ? `${humidity}%` : '--'}</div>
            <div className="metric-label">Humidity</div>
          </div>
        </div>
        
        <div className="weather-metric">
          <CloudRain size={18} className="metric-icon" />
          <div>
            <div className="metric-value">{rainfall != null ? `${rainfall}mm` : '--'}</div>
            <div className="metric-label">Rainfall</div>
          </div>
        </div>
        
        <div className="weather-metric">
          <Wind size={18} className="metric-icon" />
          <div>
            <div className="metric-value">{wind != null ? `${wind}km/h` : '--'}</div>
            <div className="metric-label">Wind</div>
          </div>
        </div>
      </div>
      
      {weatherImpact && (
        <div className="weather-impact">
          <h4>Weather Impact</h4>
          <p>{weatherImpact}</p>
        </div>
      )}
    </div>
  );
}
