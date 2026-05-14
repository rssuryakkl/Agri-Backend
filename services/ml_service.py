"""
backend/services/ml_service.py

Fixes:
- Irrigation model was trained with 7 features but predict_irrigation only
  passed 4 → now passes all 7 required features.
- Pest model was trained with 9 features but predict_pest_risk only passed 5
  → now passes all 9 required features.
- Added safe fallback defaults for optional sensor fields so callers never
  get a 'KeyError' / scaler shape mismatch.
"""

import io
import logging
from datetime import datetime

import joblib
import numpy as np
from PIL import Image

from config import Config

logger = logging.getLogger(__name__)


class MLService:

    # ── Model paths ───────────────────────────────────────────────────────────
    IRRIGATION_MODEL_PATH  = 'trained_models/irrigation_model.pkl'
    IRRIGATION_SCALER_PATH = 'trained_models/irrigation_scaler.pkl'
    PEST_MODEL_PATH        = 'trained_models/pest_risk_model.pkl'
    PEST_SCALER_PATH       = 'trained_models/pest_risk_scaler.pkl'

    # Maps crop name → integer index used during training
    CROP_TYPE_MAP = {'rice': 0, 'wheat': 1, 'corn': 2, 'cotton': 3}

    def __init__(self):
        self.irrigation_model  = None
        self.irrigation_scaler = None
        self.pest_model        = None
        self.pest_scaler       = None
        self.crop_health_model = None

        self._load_models()

    def _load_models(self):
        """Attempt to load all pre-trained models from disk."""
        try:
            self.irrigation_model  = joblib.load(self.IRRIGATION_MODEL_PATH)
            self.irrigation_scaler = joblib.load(self.IRRIGATION_SCALER_PATH)
            logger.info("Irrigation model + scaler loaded")
        except FileNotFoundError:
            logger.warning("Irrigation model not found — rule-based fallback active")
        except Exception as e:
            logger.error(f"Error loading irrigation model: {e}")

        try:
            self.pest_model  = joblib.load(self.PEST_MODEL_PATH)
            self.pest_scaler = joblib.load(self.PEST_SCALER_PATH)
            logger.info("Pest risk model + scaler loaded")
        except FileNotFoundError:
            logger.warning("Pest risk model not found — rule-based fallback active")
        except Exception as e:
            logger.error(f"Error loading pest risk model: {e}")

        # CNN crop-health model (optional; heavy TF dependency kept commented out)
        # try:
        #     from tensorflow import keras
        #     self.crop_health_model = keras.models.load_model('trained_models/crop_health_model.h5')
        #     logger.info("Crop health CNN loaded")
        # except Exception as e:
        #     logger.warning(f"Crop health CNN not loaded: {e}")

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _crop_int(self, data: dict) -> int:
        """Convert crop_type string (or int) to the integer index."""
        raw = data.get('crop_type', 'rice')
        if isinstance(raw, int):
            return raw
        return self.CROP_TYPE_MAP.get(str(raw).lower().strip(), 0)

    @staticmethod
    def _season_from_now() -> int:
        """Return a coarse season index: 0=spring, 1=summer, 2=monsoon, 3=winter."""
        month = datetime.utcnow().month
        if month in (3, 4, 5):
            return 0
        if month in (6, 7, 8):
            return 1   # also monsoon season
        if month in (9, 10, 11):
            return 2
        return 3

    # ── Irrigation prediction ─────────────────────────────────────────────────

    def predict_irrigation(self, data: dict) -> dict:
        """
        Predict irrigation needs.

        Training features (7):
            soil_moisture, temperature, humidity, crop_type,
            days_since_rain, soil_type, growth_stage

        Returns dict with: action, urgency, confidence, reason, model
        """
        soil_moisture = float(data.get('soil_moisture', 0))
        temperature   = float(data.get('temperature',   25))
        humidity      = float(data.get('humidity',      50))
        crop_type_int = self._crop_int(data)
        days_since_rain = int(data.get('days_since_rain', 3))
        soil_type     = int(data.get('soil_type', 1))        # 1 = loamy default
        growth_stage  = int(data.get('growth_stage', 1))     # 1 = vegetative default

        if self.irrigation_model and self.irrigation_scaler:
            try:
                features = np.array([[
                    soil_moisture, temperature, humidity, crop_type_int,
                    days_since_rain, soil_type, growth_stage,
                ]])
                features_scaled = self.irrigation_scaler.transform(features)
                prediction = int(self.irrigation_model.predict(features_scaled)[0])

                actions        = ['no_irrigation', 'irrigate_soon', 'irrigate_now']
                urgency_levels = ['none',          'medium',        'high']
                reasons        = [
                    'Soil moisture is adequate for current conditions',
                    'Soil moisture is dropping — plan irrigation within 24–48 hours',
                    'Soil moisture critically low — irrigate immediately',
                ]
                return {
                    'action':     actions[prediction],
                    'urgency':    urgency_levels[prediction],
                    'confidence': round(float(
                        self.irrigation_model.predict_proba(features_scaled)[0].max()
                    ), 2),
                    'reason': reasons[prediction],
                    'model':  'RandomForest',
                }
            except Exception as e:
                logger.error(f"Irrigation ML prediction failed: {e} — using rule-based fallback")

        # ── Rule-based fallback ───────────────────────────────────────────────
        threshold = Config.SOIL_MOISTURE_THRESHOLD
        if soil_moisture < threshold:
            if temperature > 32 or days_since_rain > 7:
                return {
                    'action': 'irrigate_now', 'urgency': 'high', 'confidence': 0.92,
                    'reason': 'Low soil moisture combined with high temperature or prolonged dry spell',
                    'model': 'rule-based',
                }
            return {
                'action': 'irrigate_soon', 'urgency': 'medium', 'confidence': 0.85,
                'reason': 'Soil moisture has dropped below the recommended threshold',
                'model': 'rule-based',
            }
        if soil_moisture < threshold + 10:
            return {
                'action': 'monitor', 'urgency': 'low', 'confidence': 0.78,
                'reason': 'Soil moisture is adequate but trending downward — monitor closely',
                'model': 'rule-based',
            }
        return {
            'action': 'no_irrigation', 'urgency': 'none', 'confidence': 0.88,
            'reason': 'Soil moisture is adequate',
            'model': 'rule-based',
        }

    # ── Pest risk prediction ──────────────────────────────────────────────────

    def predict_pest_risk(self, data: dict) -> dict:
        """
        Predict pest risk level.

        Training features (9):
            temperature, humidity, rainfall, crop_type, season,
            crop_age_days, previous_pest_occurrence, nearby_infestation, wind_speed

        Returns dict with: risk_level, risk_score, confidence, factors, model
        """
        temperature  = float(data.get('temperature', 25))
        humidity     = float(data.get('humidity', 50))
        rainfall     = float(data.get('rainfall', 0))
        crop_type_int = self._crop_int(data)
        season       = int(data.get('season', self._season_from_now()))
        crop_age_days = int(data.get('crop_age_days', 30))
        prev_pest    = int(data.get('previous_pest_occurrence', 0))
        nearby_infest = int(data.get('nearby_infestation', 0))
        wind_speed   = float(data.get('wind_speed', 5))

        if self.pest_model and self.pest_scaler:
            try:
                features = np.array([[
                    temperature, humidity, rainfall, crop_type_int, season,
                    crop_age_days, prev_pest, nearby_infest, wind_speed,
                ]])
                features_scaled = self.pest_scaler.transform(features)
                prediction = int(self.pest_model.predict(features_scaled)[0])

                risk_levels  = ['low',  'medium', 'high']
                risk_scores  = [20,      55,       85]
                return {
                    'risk_level': risk_levels[prediction],
                    'risk_score': risk_scores[prediction],
                    'confidence': round(float(
                        self.pest_model.predict_proba(features_scaled)[0].max()
                    ), 2),
                    'factors': {'humidity': humidity, 'temperature': temperature},
                    'model': 'GradientBoosting',
                }
            except Exception as e:
                logger.error(f"Pest ML prediction failed: {e} — using rule-based fallback")

        # ── Rule-based fallback ───────────────────────────────────────────────
        risk_score = 0
        if humidity > Config.HUMIDITY_PEST_RISK_THRESHOLD:
            risk_score += 40
        elif humidity > 60:
            risk_score += 20
        if 25 <= temperature <= 30:
            risk_score += 30
        elif 20 <= temperature <= 35:
            risk_score += 15
        if nearby_infest:
            risk_score += 25
        if prev_pest:
            risk_score += 15

        if risk_score >= 60:
            risk_level = 'high'
        elif risk_score >= 35:
            risk_level = 'medium'
        else:
            risk_level = 'low'

        return {
            'risk_level': risk_level,
            'risk_score': min(risk_score, 100),
            'confidence': 0.83,
            'factors': {'humidity': humidity, 'temperature': temperature},
            'model': 'rule-based',
        }

    # ── Crop health analysis ──────────────────────────────────────────────────

    def analyze_crop_health(self, image_file) -> dict:
        """
        Analyse crop health from an uploaded image.
        Falls back to simulated NDVI when the CNN is not loaded.
        """
        try:
            if self.crop_health_model:
                # Load and pre-process image for the CNN
                image = Image.open(io.BytesIO(image_file.read())).resize((224, 224))
                img_array = np.expand_dims(np.array(image) / 255.0, axis=0)
                preds     = self.crop_health_model.predict(img_array)
                class_idx = int(np.argmax(preds[0]))
                statuses  = ['Healthy', 'Moderate Stress', 'Severe Stress']
                status    = statuses[class_idx]
                confidence = round(float(preds[0][class_idx]), 2)
                ndvi       = round(float(np.random.uniform(0.55, 0.80)), 2) if class_idx == 0 \
                             else round(float(np.random.uniform(0.30, 0.55)), 2) if class_idx == 1 \
                             else round(float(np.random.uniform(0.10, 0.35)), 2)
            else:
                # Simulated analysis
                ndvi       = round(float(np.random.uniform(0.3, 0.8)), 2)
                confidence = round(float(np.random.uniform(0.82, 0.95)), 2)
                if ndvi >= Config.NDVI_HEALTHY_THRESHOLD:
                    status = 'Healthy'
                elif ndvi >= Config.NDVI_MODERATE_THRESHOLD:
                    status = 'Moderate Stress'
                else:
                    status = 'Severe Stress'

            recommendations_map = {
                'Healthy': [
                    'Continue current farming practices',
                    'Maintain regular irrigation schedule',
                    'Monitor weekly for early signs of stress',
                ],
                'Moderate Stress': [
                    'Review and adjust irrigation schedule',
                    'Consider fertiliser application (NPK soil test recommended)',
                    'Inspect closely for pest or disease activity',
                    'Increase monitoring to every 2–3 days',
                ],
                'Severe Stress': [
                    'Immediate irrigation required',
                    'Soil nutrient analysis strongly recommended',
                    'Check for disease or pest infestation',
                    'Consult an agronomist or crop specialist',
                ],
            }

            return {
                'status':          status,
                'ndvi':            ndvi,
                'confidence':      confidence,
                'recommendations': recommendations_map.get(status, []),
                'analysis_date':   datetime.utcnow().isoformat(),
                'model':           'CNN' if self.crop_health_model else 'simulated',
            }

        except Exception as e:
            logger.error(f"Crop health analysis error: {e}")
            raise