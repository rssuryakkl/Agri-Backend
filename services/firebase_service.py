"""
backend/services/firebase_service.py

Fix: save_sensor_data, save_recommendation, save_crop_analysis, etc. were
mutating the caller's dict in-place by doing `data['timestamp'] = ...` and
`data['created_at'] = SERVER_TIMESTAMP`. This caused Sentinel objects to leak
back into the response payload and break jsonify(). All write helpers now work
on a shallow copy so the caller's dict is never modified.
"""
import logging
from datetime import datetime

import firebase_admin
from firebase_admin import credentials, firestore

logger = logging.getLogger(__name__)


class FirebaseService:
    def __init__(self):
        try:
            if not firebase_admin._apps:
                cred = credentials.Certificate('firebase_config.json')
                firebase_admin.initialize_app(cred)
            self.db = firestore.client()
            logger.info("Firebase initialised successfully")
        except Exception as e:
            logger.error(f"Firebase initialisation error: {e}")
            raise

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _to_dict(doc) -> dict | None:
        """Convert a Firestore DocumentSnapshot to a plain dict, or None."""
        if doc.exists:
            data = doc.to_dict()
            data['id'] = doc.id
            return data
        return None

    # ── User profiles ─────────────────────────────────────────────────────────

    def create_user_profile(self, uid: str, profile_data: dict) -> str | None:
        try:
            doc_ref = self.db.collection('users').document(uid)
            record = dict(profile_data)
            record['created_at'] = firestore.SERVER_TIMESTAMP
            record['updated_at'] = firestore.SERVER_TIMESTAMP
            doc_ref.set(record)
            logger.info(f"User profile created: {uid}")
            return uid
        except Exception as e:
            logger.error(f"create_user_profile error: {e}")
            return None

    def get_user_profile(self, uid: str) -> dict | None:
        try:
            return self._to_dict(self.db.collection('users').document(uid).get())
        except Exception as e:
            logger.error(f"get_user_profile error: {e}")
            return None

    def update_user_profile(self, uid: str, updates: dict) -> bool:
        try:
            record = dict(updates)
            record['updated_at'] = firestore.SERVER_TIMESTAMP
            self.db.collection('users').document(uid).update(record)
            return True
        except Exception as e:
            logger.error(f"update_user_profile error: {e}")
            return False

    # ── Farms ─────────────────────────────────────────────────────────────────

    def create_farm(self, uid: str, farm_data: dict) -> str | None:
        try:
            doc_ref = self.db.collection('farms').document()
            record = dict(farm_data)
            record.update({
                'owner_uid':  uid,
                'created_at': firestore.SERVER_TIMESTAMP,
                'updated_at': firestore.SERVER_TIMESTAMP,
            })
            doc_ref.set(record)
            # Add farm reference to user profile
            self.db.collection('users').document(uid).update({
                'farms': firestore.ArrayUnion([doc_ref.id])
            })
            logger.info(f"Farm created: {doc_ref.id} for user: {uid}")
            return doc_ref.id
        except Exception as e:
            logger.error(f"create_farm error: {e}")
            return None

    def get_user_farms(self, uid: str) -> list:
        try:
            docs = (
                self.db.collection('farms')
                .where('owner_uid', '==', uid)
                .stream()
            )
            farms = []
            for doc in docs:
                d = doc.to_dict()
                d['id'] = doc.id
                farms.append(d)
            return farms
        except Exception as e:
            logger.error(f"get_user_farms error: {e}")
            return []

    def get_farm(self, farm_id: str) -> dict | None:
        try:
            return self._to_dict(self.db.collection('farms').document(farm_id).get())
        except Exception as e:
            logger.error(f"get_farm error: {e}")
            return None

    def update_farm(self, farm_id: str, updates: dict) -> bool:
        try:
            record = dict(updates)
            record['updated_at'] = firestore.SERVER_TIMESTAMP
            self.db.collection('farms').document(farm_id).update(record)
            return True
        except Exception as e:
            logger.error(f"update_farm error: {e}")
            return False

    # ── Sessions ──────────────────────────────────────────────────────────────

    def create_session(self, uid: str, session_data: dict) -> str | None:
        try:
            doc_ref = self.db.collection('sessions').document()
            record = dict(session_data)
            record.update({'uid': uid, 'created_at': firestore.SERVER_TIMESTAMP})
            doc_ref.set(record)
            return doc_ref.id
        except Exception as e:
            logger.error(f"create_session error: {e}")
            return None

    def update_session(self, session_id: str, updates: dict) -> bool:
        try:
            record = dict(updates)
            record['updated_at'] = firestore.SERVER_TIMESTAMP
            self.db.collection('sessions').document(session_id).update(record)
            return True
        except Exception as e:
            logger.error(f"update_session error: {e}")
            return False

    # ── Sensor readings ───────────────────────────────────────────────────────

    def save_sensor_data(self, data: dict) -> str:
        """
        Write sensor data to Firestore.
        Works on a COPY — the caller's dict is never modified.
        """
        record = dict(data)
        record['timestamp']  = datetime.utcnow()
        record['created_at'] = firestore.SERVER_TIMESTAMP
        doc_ref = self.db.collection('sensor_readings').document()
        doc_ref.set(record)
        return doc_ref.id

    def get_latest_sensor_data(self, farm_id: str) -> dict | None:
        try:
            docs = (
                self.db.collection('sensor_readings')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(1)
                .stream()
            )
            for doc in docs:
                d = doc.to_dict()
                d['id'] = doc.id
                return d
            return None
        except Exception as e:
            logger.error(f"get_latest_sensor_data error: {e}")
            return None

    def get_historical_data(self, farm_id: str, limit: int = 24) -> list:
        try:
            docs = (
                self.db.collection('sensor_readings')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(limit)
                .stream()
            )
            data = [{'id': doc.id, **doc.to_dict()} for doc in docs]
            return sorted(data, key=lambda x: x.get('timestamp', datetime.min))
        except Exception as e:
            logger.error(f"get_historical_data error: {e}")
            return []

    # ── Crop analysis ─────────────────────────────────────────────────────────

    def save_crop_analysis(self, farm_id: str, analysis: dict) -> str:
        record = dict(analysis)
        record.update({
            'farm_id':    farm_id,
            'timestamp':  datetime.utcnow(),
            'created_at': firestore.SERVER_TIMESTAMP,
        })
        doc_ref = self.db.collection('crop_analysis').document()
        doc_ref.set(record)
        return doc_ref.id

    def get_latest_crop_analysis(self, farm_id: str) -> dict | None:
        try:
            docs = (
                self.db.collection('crop_analysis')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(1)
                .stream()
            )
            for doc in docs:
                d = doc.to_dict()
                d['id'] = doc.id
                return d
            return None
        except Exception as e:
            logger.error(f"get_latest_crop_analysis error: {e}")
            return None

    # ── Vegetation maps ───────────────────────────────────────────────────────

    def save_vegetation_map(self, farm_id: str, map_data: dict) -> str:
        try:
            doc_ref = self.db.collection('vegetation_maps').document()
            storage_data = {
                'farm_id':           farm_id,
                'latitude':          map_data.get('latitude'),
                'longitude':         map_data.get('longitude'),
                'ndvi':              map_data.get('ndvi'),
                'vegetation_status': map_data.get('vegetation_status'),
                'map_url':           map_data.get('map_url'),
                'analysis':          map_data.get('analysis', {}),
                'data_source':       map_data.get('data_source', 'unknown'),
                'timestamp':         datetime.utcnow(),
                'created_at':        firestore.SERVER_TIMESTAMP,
            }
            doc_ref.set(storage_data)
            logger.info(f"Vegetation map saved: {doc_ref.id}")
            return doc_ref.id
        except Exception as e:
            logger.error(f"save_vegetation_map error: {e}")
            raise

    def get_latest_vegetation_map(self, farm_id: str) -> dict | None:
        try:
            docs = (
                self.db.collection('vegetation_maps')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(1)
                .stream()
            )
            for doc in docs:
                d = doc.to_dict()
                d['id'] = doc.id
                return d
            return None
        except Exception as e:
            logger.error(f"get_latest_vegetation_map error: {e}")
            return None

    def get_vegetation_history(self, farm_id: str, limit: int = 10) -> list:
        try:
            docs = (
                self.db.collection('vegetation_maps')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(limit)
                .stream()
            )
            return [{'id': doc.id, **doc.to_dict()} for doc in docs]
        except Exception as e:
            logger.error(f"get_vegetation_history error: {e}")
            return []

    # ── Recommendations ───────────────────────────────────────────────────────

    def save_recommendation(self, farm_id: str, recommendation: dict) -> str:
        record = dict(recommendation)
        record.update({
            'farm_id':    farm_id,
            'timestamp':  datetime.utcnow(),
            'status':     'active',
            'created_at': firestore.SERVER_TIMESTAMP,
        })
        doc_ref = self.db.collection('recommendations').document()
        doc_ref.set(record)
        return doc_ref.id

    def get_active_recommendations(self, farm_id: str) -> list:
        try:
            docs = (
                self.db.collection('recommendations')
                .where('farm_id', '==', farm_id)
                .where('status', '==', 'active')
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(10)
                .stream()
            )
            return [{'id': doc.id, **doc.to_dict()} for doc in docs]
        except Exception as e:
            logger.error(f"get_active_recommendations error: {e}")
            return []

    def get_all_recommendations(self, farm_id: str) -> list:
        try:
            docs = (
                self.db.collection('recommendations')
                .where('farm_id', '==', farm_id)
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(50)
                .stream()
            )
            return [{'id': doc.id, **doc.to_dict()} for doc in docs]
        except Exception as e:
            logger.error(f"get_all_recommendations error: {e}")
            return []

    def update_recommendation_status(self, recommendation_id: str, status: str) -> bool:
        try:
            self.db.collection('recommendations').document(recommendation_id).update({
                'status':     status,
                'updated_at': firestore.SERVER_TIMESTAMP,
            })
            return True
        except Exception as e:
            logger.error(f"update_recommendation_status error: {e}")
            return False

    # ── Alerts ────────────────────────────────────────────────────────────────

    def save_alert(self, farm_id: str, alert: dict) -> str:
        record = dict(alert)
        record.update({
            'farm_id':    farm_id,
            'timestamp':  datetime.utcnow(),
            'status':     'active',
            'created_at': firestore.SERVER_TIMESTAMP,
        })
        doc_ref = self.db.collection('alerts').document()
        doc_ref.set(record)
        return doc_ref.id

    def get_active_alerts(self, farm_id: str) -> list:
        try:
            docs = (
                self.db.collection('alerts')
                .where('farm_id', '==', farm_id)
                .where('status', '==', 'active')
                .order_by('timestamp', direction=firestore.Query.DESCENDING)
                .limit(10)
                .stream()
            )
            return [{'id': doc.id, **doc.to_dict()} for doc in docs]
        except Exception as e:
            logger.error(f"get_active_alerts error: {e}")
            return []

    def update_alert_status(self, alert_id: str, status: str) -> bool:
        try:
            self.db.collection('alerts').document(alert_id).update({
                'status':     status,
                'updated_at': firestore.SERVER_TIMESTAMP,
            })
            return True
        except Exception as e:
            logger.error(f"update_alert_status error: {e}")
            return False