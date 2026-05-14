"""
backend/routes/sensor_routes.py

Fix: sensor_data dict was spread into the Firestore record and then into the
JSON response. firebase_service.save_sensor_data() mutates the dict in-place
by adding firestore.SERVER_TIMESTAMP (a Sentinel object) which is not JSON-
serializable. Solution: pass a copy to Firestore and never include raw
sensor_data in the jsonify() call.
"""
import logging

from flask import Blueprint, request, jsonify

from services.firebase_auth_service import token_required, get_current_user
from services.firebase_service import FirebaseService
from services.ml_service import MLService
from services.recommendation_engine import RecommendationEngine

logger       = logging.getLogger(__name__)
sensor_bp    = Blueprint('sensor', __name__, url_prefix='/api/sensor')
firebase_svc = FirebaseService()
ml_svc       = MLService()
rec_engine   = RecommendationEngine()


@sensor_bp.route('/upload', methods=['POST'])
@token_required
def upload_sensor_data():
    """
    Receive sensor readings, run ML predictions, store in Firestore.

    Required JSON body: soil_moisture, temperature, humidity, crop_type
    Optional:           rainfall, farm_id, days_since_rain, soil_type,
                        growth_stage, season, crop_age_days,
                        previous_pest_occurrence, nearby_infestation, wind_speed
    """
    try:
        user = get_current_user()
        data = request.get_json(silent=True)

        if not data:
            return jsonify({'success': False, 'error': 'No JSON body received'}), 400

        required = ['soil_moisture', 'temperature', 'humidity', 'crop_type']
        missing  = [f for f in required if data.get(f) is None]
        if missing:
            return jsonify({'success': False,
                            'error': f'Missing required fields: {", ".join(missing)}'}), 400

        sensor_data = {
            'soil_moisture': float(data['soil_moisture']),
            'temperature':   float(data['temperature']),
            'humidity':      float(data['humidity']),
            'rainfall':      float(data.get('rainfall', 0)),
            'crop_type':     str(data.get('crop_type', 'rice')).lower().strip(),
            'farm_id':       str(data.get('farm_id', f'farm_{user["uid"][:8]}')),
            'uid':           user['uid'],
            # Optional ML feature fields — safe defaults supplied
            'days_since_rain':            int(data.get('days_since_rain', 3)),
            'soil_type':                  int(data.get('soil_type', 1)),
            'growth_stage':               int(data.get('growth_stage', 1)),
            'crop_age_days':              int(data.get('crop_age_days', 30)),
            'previous_pest_occurrence':   int(data.get('previous_pest_occurrence', 0)),
            'nearby_infestation':         int(data.get('nearby_infestation', 0)),
            'wind_speed':                 float(data.get('wind_speed', 5.0)),
        }

        # ML predictions (each method has its own internal try/except and
        # falls back to rule-based logic — they never raise)
        irrigation = ml_svc.predict_irrigation(sensor_data)
        pest_risk  = ml_svc.predict_pest_risk(sensor_data)

        # Recommendations
        recommendations = rec_engine.generate_recommendations({
            'sensor_data': sensor_data,
            'irrigation':  irrigation,
            'pest_risk':   pest_risk,
        })

        # Persist to Firestore — pass a COPY so Firestore mutations (adding
        # SERVER_TIMESTAMP sentinel values) never affect sensor_data or the
        # objects we later pass to jsonify().
        doc_id = 'unsaved'
        try:
            record = {
                **sensor_data,   # plain Python scalars only at this point
                'predictions':     {'irrigation': irrigation, 'pest_risk': pest_risk},
                'recommendations': recommendations,
            }
            doc_id = firebase_svc.save_sensor_data(record)
            # record may now contain Sentinel objects — do NOT use it after this
        except Exception as db_err:
            logger.error(f"save_sensor_data failed (non-fatal): {db_err}")

        for rec in recommendations:
            try:
                # Pass a copy so save_recommendation's in-place update
                # doesn't corrupt our local recommendations list
                firebase_svc.save_recommendation(sensor_data['farm_id'], dict(rec))
            except Exception as rec_err:
                logger.warning(f"save_recommendation failed (non-fatal): {rec_err}")

        logger.info(
            f"Sensor upload OK — farm={sensor_data['farm_id']} "
            f"uid={user['uid']} doc={doc_id}"
        )

        # Build the response from the original plain-Python objects only.
        # Never include `record` here as it contains Sentinel values.
        return jsonify({
            'success':         True,
            'document_id':     doc_id,
            'predictions':     {'irrigation': irrigation, 'pest_risk': pest_risk},
            'recommendations': recommendations,
        })

    except ValueError as e:
        logger.warning(f"Sensor upload validation error: {e}")
        return jsonify({'success': False, 'error': f'Invalid numeric value: {e}'}), 400
    except Exception as e:
        logger.error(f"Sensor upload error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@sensor_bp.route('/history', methods=['GET'])
@token_required
def get_sensor_history():
    """
    Return recent sensor readings for a farm.
    Query params: farm_id (required), limit (optional, default 7)
    """
    try:
        farm_id = request.args.get('farm_id')
        limit   = int(request.args.get('limit', 7))

        if not farm_id:
            return jsonify({'success': False, 'error': 'farm_id is required'}), 400

        readings = firebase_svc.get_historical_data(farm_id, limit=limit)

        # Sanitize: convert any datetime / Sentinel objects to strings so
        # jsonify never fails on historical data either.
        safe_readings = []
        for r in readings:
            safe = {}
            for k, v in r.items():
                try:
                    import json
                    json.dumps(v)
                    safe[k] = v
                except (TypeError, ValueError):
                    safe[k] = str(v)
            safe_readings.append(safe)

        return jsonify({'success': True, 'readings': safe_readings, 'count': len(safe_readings)})

    except Exception as e:
        logger.error(f"Sensor history error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@sensor_bp.route('/latest', methods=['GET'])
@token_required
def get_latest_sensor():
    """Return the most-recent sensor reading for a farm."""
    try:
        farm_id = request.args.get('farm_id')
        if not farm_id:
            return jsonify({'success': False, 'error': 'farm_id is required'}), 400

        reading = firebase_svc.get_latest_sensor_data(farm_id)
        if not reading:
            return jsonify({'success': True, 'reading': None, 'message': 'No data yet'})

        # Sanitize datetime/Sentinel objects
        safe = {}
        for k, v in reading.items():
            try:
                import json
                json.dumps(v)
                safe[k] = v
            except (TypeError, ValueError):
                safe[k] = str(v)

        return jsonify({'success': True, 'reading': safe})

    except Exception as e:
        logger.error(f"Latest sensor error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500