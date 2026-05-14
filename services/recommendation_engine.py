"""
backend/services/recommendation_engine.py
"""
from datetime import datetime


class RecommendationEngine:

    def generate_recommendations(self, analysis_data: dict) -> list:
        recommendations = []

        sensor_data = analysis_data.get('sensor_data', {})
        irrigation  = analysis_data.get('irrigation', {})
        pest_risk   = analysis_data.get('pest_risk', {})

        soil_moisture = float(sensor_data.get('soil_moisture', 0))
        temperature   = float(sensor_data.get('temperature', 25))
        humidity      = float(sensor_data.get('humidity', 50))

        # ── Irrigation ────────────────────────────────────────────────────────
        action = irrigation.get('action', 'no_irrigation')
        if action == 'irrigate_now':
            recommendations.append({
                'type':       'irrigation',
                'priority':   irrigation.get('urgency', 'high'),
                'title':      'Irrigation Required — Act Now',
                'message':    (
                    f"Soil moisture is at {soil_moisture:.1f}%. "
                    f"{irrigation.get('reason', '')} Irrigate within the next 12 hours."
                ),
                'action':     'Irrigate Now',
                'confidence': irrigation.get('confidence', 0.9),
                'timestamp':  datetime.utcnow().isoformat(),
            })
        elif action == 'irrigate_soon':
            recommendations.append({
                'type':       'irrigation',
                'priority':   irrigation.get('urgency', 'medium'),
                'title':      'Irrigation Recommended Soon',
                'message':    (
                    f"Soil moisture is at {soil_moisture:.1f}%. "
                    f"{irrigation.get('reason', '')} Plan irrigation within 24–48 hours."
                ),
                'action':     'Schedule Irrigation',
                'confidence': irrigation.get('confidence', 0.85),
                'timestamp':  datetime.utcnow().isoformat(),
            })
        elif action == 'monitor':
            recommendations.append({
                'type':       'irrigation',
                'priority':   'low',
                'title':      'Monitor Soil Moisture',
                'message':    (
                    f"Soil moisture ({soil_moisture:.1f}%) is adequate but trending downward. "
                    "Check again in 12–24 hours."
                ),
                'action':     'Monitor',
                'confidence': irrigation.get('confidence', 0.78),
                'timestamp':  datetime.utcnow().isoformat(),
            })

        # ── Pest risk ─────────────────────────────────────────────────────────
        risk_level = pest_risk.get('risk_level', 'low')
        risk_score = pest_risk.get('risk_score', 0)

        if risk_level == 'high':
            recommendations.append({
                'type':       'pest',
                'priority':   'high',
                'title':      '⚠ High Pest Risk Alert',
                'message':    (
                    f"Environmental conditions are highly favourable for pest activity "
                    f"(risk score: {risk_score}). Apply preventive measures immediately."
                ),
                'action':     'Apply Pesticide',
                'confidence': pest_risk.get('confidence', 0.86),
                'timestamp':  datetime.utcnow().isoformat(),
            })
        elif risk_level == 'medium':
            recommendations.append({
                'type':       'pest',
                'priority':   'medium',
                'title':      'Moderate Pest Risk Detected',
                'message':    (
                    f"Conditions favour pest activity (risk score: {risk_score}). "
                    "Inspect fields every 2–3 days and consider a preventive spray."
                ),
                'action':     'Increase Monitoring',
                'confidence': pest_risk.get('confidence', 0.83),
                'timestamp':  datetime.utcnow().isoformat(),
            })

        # ── Temperature alerts ────────────────────────────────────────────────
        if temperature > 35:
            recommendations.append({
                'type':       'alert',
                'priority':   'high',
                'title':      '🌡 High Temperature Alert',
                'message':    (
                    f"Temperature at {temperature:.1f}°C exceeds optimal range. "
                    "Consider extra irrigation or shade nets to protect crops."
                ),
                'action':     'View Options',
                'confidence': 0.90,
                'timestamp':  datetime.utcnow().isoformat(),
            })
        elif temperature < 20:
            recommendations.append({
                'type':       'alert',
                'priority':   'medium',
                'title':      '❄ Low Temperature Warning',
                'message':    (
                    f"Temperature at {temperature:.1f}°C is below optimal. "
                    "Monitor for frost risk and protect young plants."
                ),
                'action':     'View Options',
                'confidence': 0.88,
                'timestamp':  datetime.utcnow().isoformat(),
            })

        # ── Humidity alerts ───────────────────────────────────────────────────
        if humidity > 80:
            recommendations.append({
                'type':       'alert',
                'priority':   'medium',
                'title':      '💧 High Humidity Warning',
                'message':    (
                    f"Humidity at {humidity:.1f}% increases fungal disease risk. "
                    "Ensure adequate field ventilation and watch for mould or blight."
                ),
                'action':     'View Precautions',
                'confidence': 0.85,
                'timestamp':  datetime.utcnow().isoformat(),
            })
        elif humidity < 30:
            recommendations.append({
                'type':       'alert',
                'priority':   'low',
                'title':      '🌵 Low Humidity Notice',
                'message':    (
                    f"Humidity at {humidity:.1f}% is quite low. Crops may transpire "
                    "more rapidly — check soil moisture frequently."
                ),
                'action':     'Monitor',
                'confidence': 0.80,
                'timestamp':  datetime.utcnow().isoformat(),
            })

        return recommendations