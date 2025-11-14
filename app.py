# app.py - Flask CRM using MongoDB (pymongo)
import os
import uuid
import traceback
from datetime import datetime
from functools import wraps

from flask import Flask, request, jsonify, render_template, send_from_directory, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from flask_cors import CORS

from pymongo import MongoClient, ASCENDING, DESCENDING
import pymongo

# -----------------------
# Basic Flask + CORS setup
# -----------------------
app = Flask(__name__)
CORS(app)

app.secret_key = os.environ.get('SECRET_KEY', 'replace-this-secret-in-prod')
app.config['TEMPLATES_AUTO_RELOAD'] = True

# ADMIN credentials (use env vars in production)
ADMIN_USER = os.environ.get('ADMIN_USER', 'admin')
ADMIN_PASS = os.environ.get('ADMIN_PASS', 'password')

# -----------------------
# Mongo config (env vars)
# -----------------------
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb+srv://ismail:ismail123@cluster0.t63ghmf.mongodb.net/?appName=Cluster0')
MONGO_DB = os.environ.get('MONGO_DB', 'crmdb')

# Create global client and DB (reuse across requests)
mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB]

def ensure_indexes():
    """Create useful indexes if they don't exist."""
    try:
        db.leads.create_index([("id", ASCENDING)], unique=True)
        db.leads.create_index([("phoneDigits", ASCENDING)])
        db.leads.create_index([("stage", ASCENDING), ("createdAt", DESCENDING)])
        db.leads.create_index([("source", ASCENDING)])
        db.leads.create_index([("priority", ASCENDING)])
        db.leads.create_index([("assignedCaller", ASCENDING)])
        db.callers.create_index([("username", ASCENDING)], unique=True)
        db.customers.create_index([("lead_id", ASCENDING)], unique=False)
        db.settings.create_index([("key", ASCENDING)], unique=True)
        # New indexes for logging collections
        db.calls.create_index([("lead_id", ASCENDING)])
        db.calls.create_index([("createdAt", DESCENDING)])
        db.activities.create_index([("lead_id", ASCENDING)])
        db.activities.create_index([("createdAt", DESCENDING)])
        db.audit_logs.create_index([("timestamp", DESCENDING)])
    except Exception:
        app.logger.exception("Error ensuring indexes")

# call at startup
ensure_indexes()

# -----------------------
# Helpers
# -----------------------
def get_mongo_db():
    return db

def digits_only(s):
    return ''.join(filter(str.isdigit, (s or '')))

def usd_to_inr(usd_value):
    # Current conversion rate (you may want to use an API for real-time rates)
    USD_TO_INR_RATE = 83.0
    return float(usd_value or 0) * USD_TO_INR_RATE

def iso_from_maybe_dt(val):
    if isinstance(val, datetime):
        return val.isoformat()
    try:
        # if string, try parse
        return datetime.fromisoformat(val.replace('Z', '+00:00')).isoformat()
    except Exception:
        return datetime.utcnow().isoformat()

def doc_to_dict(doc):
    if not doc:
        return None
    created = doc.get('createdAt')
    if isinstance(created, datetime):
        created_iso = created.isoformat()
    else:
        try:
            created_iso = str(created)
        except Exception:
            created_iso = datetime.utcnow().isoformat()
    return {
        "id": doc.get('id') or str(doc.get('_id')),
        "name": doc.get('name', ''),
        "phone": doc.get('phone', ''),
        "email": doc.get('email', ''),
        "city": doc.get('city', ''),
        # `value` in DB is treated as the stored numeric amount (INR). Do not convert here to avoid double conversion.
        "value": float(doc.get('value') or 0),
        "source": doc.get('source', ''),
        "stage": doc.get('stage', ''),
        "priority": doc.get('priority', ''),
        "assignedCaller": doc.get('assignedCaller'),
        "assignedCallerName": doc.get('assignedCallerName'),
        "assignedAt": doc.get('assignedAt').isoformat() if isinstance(doc.get('assignedAt'), datetime) else doc.get('assignedAt'),
        "callType": doc.get('callType', 'Inbound'),
        "followUpTime": doc.get('followUpTime', 24),
        "createdAt": created_iso
    }

def get_settings(key, default=None):
    """Get a setting from MongoDB"""
    db = get_mongo_db()
    doc = db.settings.find_one({"key": key})
    if doc:
        return doc.get("value", default)
    return default

def save_settings(key, value):
    """Save a setting to MongoDB"""
    db = get_mongo_db()
    db.settings.update_one(
        {"key": key},
        {"$set": {"value": value, "updatedAt": datetime.utcnow()}},
        upsert=True
    )

def get_next_caller_for_assignment():
    """Get next caller for Round Robin assignment"""
    db = get_mongo_db()
    # Get active callers
    active_callers = list(db.callers.find({"status": "Active"}))
    if not active_callers:
        return None

    # Get current round robin index
    round_robin_index = get_settings("round_robin_index", 0)
    next_index = round_robin_index % len(active_callers)

    # Save next index for next time
    save_settings("round_robin_index", next_index + 1)

    return active_callers[next_index]

# -----------------------
# Auth decorator
# -----------------------
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user'):
            return redirect(url_for('login', next=request.path))
        return f(*args, **kwargs)
    return decorated

def caller_only_restricted(f):
    """Restrict access - callers can only access home, leads, pipeline"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user'):
            return redirect(url_for('login', next=request.path))

        # If caller (not admin), only allow access to restricted pages
        if session.get('role') != 'admin':
            # Get the endpoint name from request
            current_route = request.endpoint
            allowed_caller_routes = ['index', 'leads', 'pipeline', 'login', 'logout']

            if current_route not in allowed_caller_routes:
                return "Access Denied: Callers can only access Home, Leads, and Pipeline", 403

        return f(*args, **kwargs)
    return decorated

# -----------------------
# Static file helpers
# -----------------------
@app.route('/<path:filename>.css')
def serve_css(filename):
    return send_from_directory('static', f'{filename}.css', mimetype='text/css')

@app.route('/<path:filename>.js')
def serve_js(filename):
    return send_from_directory('static', f'{filename}.js', mimetype='application/javascript')

# -----------------------
# Template routes (protected)
# -----------------------
@app.route('/')
@login_required
def index():
    return render_template('index.html', active='home')

@app.route('/dashboard')
@login_required
@caller_only_restricted
def dashboard():
    return render_template('dashboard.html', active='dashboard')

@app.route('/leads')
@login_required
def leads():
    return render_template('leads.html', active='leads')

@app.route('/pipeline')
@login_required
def pipeline():
    return render_template('pipeline.html', active='pipeline')

@app.route('/reports')
@login_required
@caller_only_restricted
def reports():
    return render_template('reports.html', active='reports')

@app.route('/analytics')
@login_required
@caller_only_restricted
def analytics():
    return render_template('analytics.html', active='analytics')

@app.route('/customers')
@login_required
@caller_only_restricted
def customers():
    app.logger.debug("GET /customers called user=%s", session.get('user'))
    customers_list = []
    try:
        db = get_mongo_db()
        # support both legacy 'Won' and current 'Closed Won' stages
        cursor = db.leads.find({"stage": {"$in": ["Closed Won", "Won"]}}).sort("createdAt", DESCENDING)
        for r in cursor:
            customers_list.append(doc_to_dict(r))
    except Exception:
        traceback.print_exc()
    return render_template('customers.html', customers=customers_list)

@app.route('/settings')
@login_required
def settings():
    """Render the settings page (admin only)"""
    if session.get('role') != 'admin':
        return redirect(url_for('index'))
    return render_template('settings.html', active='settings')

# -----------------------
# API for callers (admin only)
# -----------------------
@app.route('/api/callers', methods=['GET'])
@login_required
def api_get_callers():
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        db = get_mongo_db()
        callers = []
        # Print debug info
        print("Fetching callers from MongoDB...")
        cursor = db.callers.find().sort('createdAt', DESCENDING)
        for c in cursor:
            caller_data = {
                "id": str(c.get('_id')),
                "username": c.get('username'),
                "name": c.get('name',''),
                "email": c.get('email',''),
                "phone": c.get('phone',''),
                "role": c.get('role','Caller'),
                "status": c.get('status','Active'),
                "createdAt": c.get('createdAt').isoformat() if isinstance(c.get('createdAt'), datetime) else str(c.get('createdAt') or '')
            }
            callers.append(caller_data)
            print(f"Found caller: {caller_data['username']} ({caller_data['role']})")

        print(f"Total callers found: {len(callers)}")
        return jsonify({
            "success": True,
            "callers": callers,
            "count": len(callers)
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


@app.route('/api/callers', methods=['POST'])
@login_required
def api_create_caller():
    # only admins can create callers
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        payload = request.get_json(force=True) or {}
        username = (payload.get('username') or '').strip()
        password = payload.get('password') or ''
        role = payload.get('role') or 'Caller'
        status = payload.get('status') or 'Active'
        name = payload.get('name') or ''
        phone = payload.get('phone') or ''
        email = payload.get('email') or ''

        if not username or not password:
            return jsonify({"success": False, "error": "Username and password are required"}), 400

        hashed = generate_password_hash(password)
        doc = {
            "username": username,
            "password": hashed,
            "role": role,
            "status": status,
            "name": name,
            "phone": phone,
            "email": email,
            "createdAt": datetime.utcnow()
        }
        db = get_mongo_db()
        db.callers.insert_one(doc)
        return jsonify({"success": True, "id": str(doc.get('_id'))}), 201
    except pymongo.errors.DuplicateKeyError:
        return jsonify({"success": False, "error": "Username already exists"}), 400
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/callers', methods=['DELETE'])
@login_required
def api_delete_caller():
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        caller_id = request.args.get('id')
        if not caller_id:
            return jsonify({"success": False, "error": "Caller ID is required"}), 400

        db = get_mongo_db()
        from bson import ObjectId
        try:
            oid = ObjectId(caller_id)
        except:
            return jsonify({"success": False, "error": "Invalid caller ID format"}), 400

        res = db.callers.delete_one({"_id": oid})
        if res.deleted_count == 0:
            return jsonify({"success": False, "error": "Caller not found"}), 404

        return jsonify({"success": True, "message": "Caller deleted successfully"})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Login / Logout
# -----------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    next_url = request.args.get('next') or url_for('index')

    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        role = request.form.get('role', 'caller')

        if role == 'admin':
            expected_user = os.environ.get('ADMIN_USER', ADMIN_USER)
            expected_pass = os.environ.get('ADMIN_PASS', ADMIN_PASS)
            if username == expected_user and password == expected_pass:
                session['user'] = username
                session['role'] = 'admin'
                return redirect(next_url)
            else:
                error = 'Invalid admin credentials.'
        else:
            try:
                db = get_mongo_db()
                caller = db.callers.find_one({"username": username})
                if not caller:
                    error = 'Caller not found.'
                elif (caller.get('status') or '').lower() != 'active':
                    error = 'Caller account is inactive.'
                elif not check_password_hash(caller.get('password', ''), password):
                    error = 'Incorrect password.'
                else:
                    session['user'] = caller.get('username')
                    session['role'] = caller.get('role', 'caller')
                    session['caller_id'] = str(caller.get('_id'))
                    return redirect(next_url)
            except Exception:
                traceback.print_exc()
                error = 'Error checking caller credentials.'

    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session_keys = list(session.keys())
    for k in session_keys:
        session.pop(k, None)
    return redirect(url_for('login'))

# -----------------------
# API: Leads CRUD & helpers
# -----------------------
@app.route('/api/leads', methods=['GET'])
def get_leads():
    try:
        stage_filter = request.args.get('stage')
        db = get_mongo_db()
        query = {}
        if stage_filter:
            query['stage'] = stage_filter
        cursor = db.leads.find(query).sort('createdAt', DESCENDING)
        leads = [doc_to_dict(doc) for doc in cursor]
        return jsonify({"success": True, "leads": leads})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>', methods=['GET'])
def get_lead(lead_id):
    try:
        db = get_mongo_db()
        doc = db.leads.find_one({"id": lead_id})
        if not doc:
            return jsonify({"success": False, "error": "Lead not found"}), 404
        return jsonify({"success": True, "lead": doc_to_dict(doc)})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads', methods=['POST'])
def create_lead():
    try:
        payload = request.get_json(force=True) or {}
        name = (payload.get('name') or '').strip()
        phone = (payload.get('phone') or '').strip()
        city = (payload.get('city') or '').strip()
        if not name or not phone or not city:
            return jsonify({"success": False, "error": "Missing required fields: name, phone, city"}), 400

        # createdAt handling
        created_at_raw = payload.get('createdAt')
        if created_at_raw:
            try:
                created_at = datetime.fromisoformat(created_at_raw.replace('Z', '+00:00'))
            except Exception:
                created_at = datetime.utcnow()
        else:
            created_at = datetime.utcnow()

        # id handling (accept client UUID or create one)
        client_id = payload.get('id')
        try:
            u = uuid.UUID(str(client_id))
            doc_id = str(u)
        except Exception:
            doc_id = str(uuid.uuid4())

        default_stage = get_settings("defaultLeadStage", "New Lead")

        doc = {
            "id": doc_id,
            "name": name,
            "phone": phone,
            "phoneDigits": digits_only(phone),
            "email": payload.get('email') or '',
            "city": city,
            # value coming from frontend is expected to be numeric (INR). Store as float directly.
            "value": float(payload.get('value') or 0),
            "source": payload.get('source') or '',
            "stage": payload.get('stage') or default_stage,
            "priority": payload.get('priority') or 'Warm',
            "assignedCaller": None,
            "assignedCallerName": None,
            "assignedAt": None,
            "callType": get_settings("defaultCallType", "Inbound"),
            "followUpTime": get_settings("defaultFollowUpTime", 24),
            "createdAt": created_at
        }

        db = get_mongo_db()
        db.leads.insert_one(doc)

        activity_doc = {
            "lead_id": doc_id,
            "activityType": "lead_created",
            "description": f"New lead added: {name}",
            "performedBy": session.get('caller_id') if session.get('caller_id') else 'unknown',
            "performedByName": session.get('user') if session.get('user') else 'unknown',
            "createdAt": datetime.utcnow()
        }
        db.activities.insert_one(activity_doc)

        if get_settings("autoAssignNewLeads", False):
            caller = get_next_caller_for_assignment()
            if caller:
                db.leads.update_one(
                    {"id": doc_id},
                    {"$set": {
                        "assignedCaller": str(caller.get('_id')),
                        "assignedCallerName": caller.get("username", ""),
                        "assignedAt": datetime.utcnow()
                    }}
                )

        return jsonify({"success": True, "lead": {"id": doc_id}}), 201
    except pymongo.errors.DuplicateKeyError:
        # extremely rare: id collision; generate new
        try:
            db = get_mongo_db()
            new_id = str(uuid.uuid4())
            doc['id'] = new_id
            db.leads.insert_one(doc)
            return jsonify({"success": True, "lead": {"id": new_id}}), 201
        except Exception:
            traceback.print_exc()
            return jsonify({"success": False, "error": "Duplicate and retry failed"}), 500
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>', methods=['PUT'])
def update_lead(lead_id):
    try:
        payload = request.get_json(force=True)
        name = (payload.get('name') or '').strip()
        phone = (payload.get('phone') or '').strip()
        city = (payload.get('city') or '').strip()
        if not name or not phone or not city:
            return jsonify({"success": False, "error": "Missing required fields: name, phone, city"}), 400

        created_at_raw = payload.get('createdAt')
        try:
            created_at = datetime.fromisoformat(created_at_raw.replace('Z', '+00:00'))
        except Exception:
            created_at = datetime.utcnow()

        db = get_mongo_db()
        res = db.leads.update_one(
            {"id": lead_id},
            {"$set": {
                "name": name,
                "phone": phone,
                "phoneDigits": digits_only(phone),
                "email": payload.get('email') or '',
                "city": city,
                # value coming from frontend is expected to be numeric (INR). Store as float directly.
                "value": float(payload.get('value') or 0),
                "source": payload.get('source') or '',
                "stage": payload.get('stage') or 'New Lead',
                "priority": payload.get('priority') or 'Warm',
                "createdAt": created_at
            }}
        )
        if res.matched_count == 0:
            return jsonify({"success": False, "error": "Lead not found"}), 404
        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>', methods=['PATCH'])
def patch_lead(lead_id):
    try:
        payload = request.get_json(force=True)
        set_fields = {}
        for f in ['name','phone','email','city','value','source','stage','priority']:
            if f in payload:
                if f == 'phone':
                    set_fields['phoneDigits'] = digits_only(payload.get('phone'))
                set_fields[f] = payload.get(f)
        if not set_fields:
            return jsonify({"success": False, "error": "No fields to update"}), 400

        db = get_mongo_db()
        res = db.leads.update_one({"id": lead_id}, {"$set": set_fields})
        if res.matched_count == 0:
            return jsonify({"success": False, "error": "Lead not found"}), 404
        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>', methods=['DELETE'])
@login_required
def delete_lead_api(lead_id):
    try:
        db = get_mongo_db()

        # Get lead info before deleting
        lead = db.leads.find_one({"id": lead_id})

        res = db.leads.delete_one({"id": lead_id})
        if res.deleted_count == 0:
            return jsonify({"success": False, "error": "Lead not found"}), 404

        audit_doc = {
            "action": "lead_deleted",
            "performedBy": session.get('user'),
            "target": lead_id,
            "details": f"Deleted lead: {lead.get('name', '')} ({lead.get('phone', '')})",
            "timestamp": datetime.utcnow()
        }

        db.audit_logs.insert_one(audit_doc)

        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/bulk-delete', methods=['POST'])
def bulk_delete_leads():
    try:
        payload = request.get_json(force=True)
        lead_ids = payload.get('ids') or []
        if not lead_ids or not isinstance(lead_ids, list):
            return jsonify({"success": False, "error": "No lead IDs provided"}), 400
        db = get_mongo_db()
        res = db.leads.delete_many({"id": {"$in": lead_ids}})
        return jsonify({"success": True, "deleted": res.deleted_count})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>/stage', methods=['PATCH'])
def patch_stage(lead_id):
    try:
        payload = request.get_json(force=True)
        new_stage = payload.get('stage')
        if new_stage is None:
            return jsonify({"success": False, "error": "Missing 'stage'"}), 400

        db = get_mongo_db()

        # Get old stage before updating
        lead = db.leads.find_one({"id": lead_id})
        old_stage = lead.get('stage') if lead else None

        db.leads.update_one({"id": lead_id}, {"$set": {"stage": new_stage}})

        activity_doc = {
            "lead_id": lead_id,
            "activityType": "stage_change",
            "description": f"Stage changed from '{old_stage}' to '{new_stage}'",
            "performedBy": session.get('caller_id') if session.get('caller_id') else 'unknown',
            "performedByName": session.get('user') if session.get('user') else 'unknown',
            "oldValue": old_stage,
            "newValue": new_stage,
            "createdAt": datetime.utcnow()
        }

        db.activities.insert_one(activity_doc)

        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/<lead_id>/priority', methods=['PATCH'])
def patch_priority(lead_id):
    try:
        payload = request.get_json(force=True)
        new_priority = payload.get('priority')
        if new_priority is None:
            return jsonify({"success": False, "error": "Missing 'priority'"}), 400
        db = get_mongo_db()
        db.leads.update_one({"id": lead_id}, {"$set": {"priority": new_priority}})
        return jsonify({"success": True})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Bulk import (merge by phone)
# -----------------------
@app.route('/api/leads/import', methods=['POST'])
def import_leads():
    try:
        payload = request.get_json(force=True)
        new_leads = payload.get('leads') or []
        if not isinstance(new_leads, list) or len(new_leads) == 0:
            return jsonify({"success": False, "error": "No leads provided"}), 400

        db = get_mongo_db()
        imported_count = 0

        auto_assign_enabled = get_settings("autoAssignNewLeads", False)

        for nl in new_leads:
            phone_raw = (nl.get('phone') or nl.get('number') or '').strip()
            phone_clean = digits_only(phone_raw)

            # ensure id (UUID string)
            try:
                lead_id = str(uuid.UUID(str(nl.get('id'))))
            except Exception:
                lead_id = str(uuid.uuid4())

            created_at_raw = nl.get('createdAt')
            if created_at_raw:
                try:
                    created_at = datetime.fromisoformat(created_at_raw.replace('Z', '+00:00'))
                except Exception:
                    created_at = datetime.utcnow()
            else:
                created_at = datetime.utcnow()

            if not phone_clean:
                doc = {
                    "id": lead_id,
                    "name": nl.get('name') or '',
                    "phone": nl.get('phone') or '',
                    "phoneDigits": digits_only(nl.get('phone') or ''),
                    "email": nl.get('email') or '',
                    "city": nl.get('city') or '',
                    "value": float(nl.get('value') or 0),
                    "source": nl.get('source') or '',
                    "stage": nl.get('stage') or get_settings("defaultLeadStage", "New Lead"),
                    "priority": nl.get('priority') or 'Warm',
                    "assignedCaller": None,
                    "assignedCallerName": None,
                    "assignedAt": None,
                    "callType": get_settings("defaultCallType", "Inbound"),
                    "followUpTime": get_settings("defaultFollowUpTime", 24),
                    "createdAt": created_at
                }
                db.leads.insert_one(doc)

                if auto_assign_enabled:
                    caller = get_next_caller_for_assignment()
                    if caller:
                        db.leads.update_one(
                            {"id": lead_id},
                            {"$set": {
                                "assignedCaller": str(caller.get('_id')),
                                "assignedCallerName": caller.get("username", ""),
                                "assignedAt": datetime.utcnow()
                            }}
                        )

                imported_count += 1
                continue

            # try exact phoneDigits match first
            existing = db.leads.find_one({"phoneDigits": phone_clean})
            if existing:
                existing_id = existing.get('id')
                merged = {
                    'name': nl.get('name') or existing.get('name'),
                    'phone': nl.get('phone') or existing.get('phone'),
                    'phoneDigits': digits_only(nl.get('phone') or existing.get('phone')),
                    'email': nl.get('email') or existing.get('email'),
                    'city': nl.get('city') or existing.get('city'),
                    'value': float(nl.get('value') or existing.get('value') or 0),
                    'source': nl.get('source') or existing.get('source'),
                    'stage': nl.get('stage') or existing.get('stage'),
                    'priority': nl.get('priority') or existing.get('priority')
                }
                db.leads.update_one({"id": existing_id}, {"$set": merged})
            else:
                doc = {
                    "id": lead_id,
                    "name": nl.get('name') or '',
                    "phone": nl.get('phone') or '',
                    "phoneDigits": phone_clean,
                    "email": nl.get('email') or '',
                    "city": nl.get('city') or '',
                    "value": float(nl.get('value') or 0),
                    "source": nl.get('source') or '',
                    "stage": nl.get('stage') or get_settings("defaultLeadStage", "New Lead"),
                    "priority": nl.get('priority') or 'Warm',
                    "assignedCaller": None,
                    "assignedCallerName": None,
                    "assignedAt": None,
                    "callType": get_settings("defaultCallType", "Inbound"),
                    "followUpTime": get_settings("defaultFollowUpTime", 24),
                    "createdAt": created_at
                }
                db.leads.insert_one(doc)

                if auto_assign_enabled:
                    caller = get_next_caller_for_assignment()
                    if caller:
                        db.leads.update_one(
                            {"id": lead_id},
                            {"$set": {
                                "assignedCaller": str(caller.get('_id')),
                                "assignedCallerName": caller.get("username", ""),
                                "assignedAt": datetime.utcnow()
                            }}
                        )

            imported_count += 1

        return jsonify({"success": True, "imported": imported_count})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Customers (from leads where stage == 'Won')
# -----------------------
@app.route('/api/customers', methods=['GET'])
@login_required
def get_customers():
    app.logger.debug("GET /api/customers called user=%s", session.get('user'))
    try:
        db = get_mongo_db()
        # return only leads that are closed/won
        cursor = db.leads.find({"stage": {"$in": ["Closed Won", "Won"]}}).sort("createdAt", DESCENDING)
        customers_list = [doc_to_dict(r) for r in cursor]
        return jsonify({"success": True, "customers": customers_list})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/leads/sync-to-customers', methods=['POST'])
@login_required
def sync_won_leads_to_customers():
    app.logger.debug("POST /api/leads/sync-to-customers called by user=%s", session.get('user'))
    try:
        db = get_mongo_db()
        # find all closed/won leads (include legacy stage name)
        won = list(db.leads.find({"stage": {"$in": ["Closed Won", "Won"]}}))
        inserted = 0
        for lead in won:
            if not db.customers.find_one({"lead_id": lead.get('id')}):
                cust = {
                    "lead_id": lead.get('id'),
                    "name": lead.get('name',''),
                    "phone": lead.get('phone',''),
                    "email": lead.get('email',''),
                    "company": lead.get('company',''),
                    "city": lead.get('city',''),
                    # lead.value is stored as numeric (INR) already; avoid reconversion
                    "value": float(lead.get('value') or 0),
                    "lifetime_value": float(lead.get('value') or 0),
                    "source": lead.get('source',''),
                    "priority": lead.get('priority',''),
                    "notes": '',
                    "createdAt": lead.get('createdAt', datetime.utcnow())
                }
                db.customers.insert_one(cust)
                inserted += 1
        return jsonify({"success": True, "inserted": inserted})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Reports & analytics
# -----------------------
@app.route("/api/reports/leads")
def get_lead_reports():
    try:
        db = get_mongo_db()
        cursor = db.leads.find().sort("createdAt", DESCENDING)
        leads = []
        for r in cursor:
            leads.append({
                "id": r.get('id'),
                "name": r.get('name'),
                "source": r.get('source'),
                "stage": r.get('stage'),
                "value": float(r.get('value') or 0),
                "priority": r.get('priority'),
                "created_at": r.get('createdAt').strftime("%Y-%m-%d") if isinstance(r.get('createdAt'), datetime) else None,
            })
        return jsonify({"leads": leads})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route('/api/analytics/leads-by-source', methods=['GET'])
@login_required
def leads_by_source():
    try:
        db = get_mongo_db()
        pipeline = [
            {"$group": {"_id": {"$ifNull": ["$source", "Unknown"]},
                        "count": {"$sum": 1},
                        "total_value": {"$sum": {"$ifNull": ["$value", 0]}}}},
            {"$project": {"source": "$_id", "count": 1, "value": "$total_value", "_id": 0}},
            {"$sort": {"count": -1}}
        ]
        rows = list(db.leads.aggregate(pipeline))
        # cast types
        for r in rows:
            r['count'] = int(r['count'])
            r['value'] = float(r.get('value') or 0.0)
        return jsonify({"success": True, "data": rows})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/analytics/leads-by-priority', methods=['GET'])
@login_required
def leads_by_priority():
    try:
        db = get_mongo_db()
        pipeline = [
            {"$group": {"_id": {"$ifNull": ["$priority", "Unknown"]}, "count": {"$sum": 1}}},
            {"$project": {"priority": "$_id", "count": 1, "_id": 0}},
            {"$sort": {"count": -1}}
        ]
        rows = list(db.leads.aggregate(pipeline))
        for r in rows:
            r['count'] = int(r['count'])
        return jsonify({"success": True, "data": rows})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/analytics/leads-trend', methods=['GET'])
@login_required
def leads_trend():
    try:
        db = get_mongo_db()
        pipeline = [
            {"$project": {"month": {"$dateToString": {"format": "%Y-%m", "date": "$createdAt"}}}},
            {"$group": {"_id": "$month", "count": {"$sum": 1}}},
            {"$project": {"month": "$_id", "count": 1, "_id": 0}},
            {"$sort": {"month": 1}}
        ]
        rows = list(db.leads.aggregate(pipeline))
        for r in rows:
            r['count'] = int(r['count'])
        return jsonify({"success": True, "data": rows})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/pipeline/summary', methods=['GET'])
@login_required
def pipeline_summary():
    try:
        db = get_mongo_db()
        pipeline = [
            {"$group": {"_id": {"$ifNull": ["$stage", "Unknown"]},
                        "count": {"$sum": 1},
                        "total_value": {"$sum": {"$ifNull": ["$value", 0]}}}},
            {"$project": {"stage": "$_id", "count": 1, "value": "$total_value", "_id": 0}},
            {"$sort": {"count": -1}}
        ]
        rows = list(db.leads.aggregate(pipeline))
        for r in rows:
            r['count'] = int(r['count'])
            r['value'] = float(r.get('value') or 0.0)
        return jsonify({"success": True, "summary": rows})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/sidebar-stats', methods=['GET'])
def get_sidebar_stats():
    """Get sidebar statistics (leads count, pipeline count)"""
    try:
        db = get_mongo_db()

        # Count total leads
        total_leads = db.leads.count_documents({})

        # Count leads in pipeline (non-Won/Closed Won stages)
        pipeline_count = db.leads.count_documents({
            "stage": {"$nin": ["Closed Won", "Won", ""]}
        })

        # Count today's new leads
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        new_today = db.leads.count_documents({
            "createdAt": {"$gte": today}
        })

        # Calculate total value
        total_value_result = list(db.leads.aggregate([
            {"$group": {"_id": None, "total": {"$sum": "$value"}}}
        ]))
        total_value = total_value_result[0]['total'] if total_value_result else 0

        return jsonify({
            "success": True,
            "stats": {
                "total_leads": total_leads,
                "pipeline_count": pipeline_count,
                "new_today": new_today,
                "total_value": float(total_value)
            }
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/home-stats', methods=['GET'])
def get_home_stats():
    """Get home page statistics"""
    try:
        db = get_mongo_db()

        # Count total leads
        total_leads = db.leads.count_documents({})

        # Calculate conversion rate (leads that are Closed Won / total leads)
        closed_won = db.leads.count_documents({"stage": {"$in": ["Closed Won", "Won"]}})
        conversion_rate = (closed_won / total_leads * 100) if total_leads > 0 else 0

        # Count active deals (leads not in Won or Lost stages)
        active_deals = db.leads.count_documents({
            "stage": {"$nin": ["Closed Won", "Won", "Closed Lost", ""]}
        })

        return jsonify({
            "success": True,
            "stats": {
                "total_leads": total_leads,
                "conversion_rate": round(conversion_rate, 1),
                "active_deals": active_deals
            }
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# -----------------------
# New API endpoints
# -----------------------
@app.route('/api/settings', methods=['GET'])
@login_required
def api_get_settings():
    """Get all settings"""
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        db = get_mongo_db()
        settings_docs = db.settings.find()
        settings = {}
        for doc in settings_docs:
            settings[doc.get('key')] = doc.get('value')
        return jsonify({"success": True, "settings": settings})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/settings', methods=['POST'])
@login_required
def api_save_settings():
    """Save settings (admin only)"""
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        payload = request.get_json(force=True) or {}
        db = get_mongo_db()

        for key, value in payload.items():
            db.settings.update_one(
                {"key": key},
                {"$set": {"value": value, "updatedAt": datetime.utcnow()}},
                upsert=True
            )

        return jsonify({"success": True, "message": "Settings saved"})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# API endpoints for Call Logging
# -----------------------
@app.route('/api/calls', methods=['POST'])
@login_required
def log_call():
    """Log a call made by a caller on a lead"""
    try:
        payload = request.get_json(force=True) or {}
        lead_id = payload.get('lead_id')
        call_type = payload.get('call_type', 'Inbound')
        duration = int(payload.get('duration', 0))  # in seconds
        notes = payload.get('notes', '')
        next_follow_up = payload.get('nextFollowUpDate')

        if not lead_id:
            return jsonify({"success": False, "error": "lead_id is required"}), 400

        db = get_mongo_db()

        # Verify lead exists
        lead = db.leads.find_one({"id": lead_id})
        if not lead:
            return jsonify({"success": False, "error": "Lead not found"}), 404

        # Create call record
        call_doc = {
            "lead_id": lead_id,
            "caller_id": session.get('caller_id'),
            "caller_name": session.get('user'),
            "callType": call_type,
            "duration": duration,
            "notes": notes,
            "nextFollowUpDate": next_follow_up,
            "status": "Completed",
            "createdAt": datetime.utcnow()
        }

        db.calls.insert_one(call_doc)

        activity_doc = {
            "lead_id": lead_id,
            "activityType": "call",
            "description": f"Call logged ({call_type}) - {duration}s duration",
            "performedBy": session.get('caller_id'),
            "performedByName": session.get('user'),
            "callType": call_type,
            "duration": duration,
            "createdAt": datetime.utcnow()
        }

        db.activities.insert_one(activity_doc)

        return jsonify({"success": True, "message": "Call logged successfully"})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/calls/<lead_id>', methods=['GET'])
@login_required
def get_lead_calls(lead_id):
    """Get all calls for a lead"""
    try:
        db = get_mongo_db()
        calls = list(db.calls.find({"lead_id": lead_id}).sort("createdAt", DESCENDING))

        calls_data = []
        for call in calls:
            calls_data.append({
                "id": str(call.get('_id')),
                "lead_id": call.get('lead_id'),
                "caller_name": call.get('caller_name'),
                "callType": call.get('callType'),
                "duration": call.get('duration'),
                "notes": call.get('notes'),
                "status": call.get('status'),
                "createdAt": call.get('createdAt').isoformat() if isinstance(call.get('createdAt'), datetime) else str(call.get('createdAt'))
            })

        return jsonify({"success": True, "calls": calls_data})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Activity Logging endpoints
# -----------------------
@app.route('/api/activities/<lead_id>', methods=['GET'])
@login_required
def get_lead_activities(lead_id):
    """Get activity timeline for a lead"""
    try:
        db = get_mongo_db()
        activities = list(db.activities.find({"lead_id": lead_id}).sort("createdAt", -1))

        for act in activities:
            if "_id" in act:
                act["_id"] = str(act["_id"])
            if "createdAt" in act:
                act["createdAt"] = iso_from_maybe_dt(act["createdAt"])

        return jsonify({"success": True, "activities": activities})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/home-activities', methods=['GET'])
def get_home_recent_activities():
    """Get recent activities across all leads for home page"""
    try:
        db = get_mongo_db()
        limit = int(request.args.get('limit', 5))
        
        # Get recent activities across all leads, sorted by createdAt descending
        activities = list(db.activities.find().sort("createdAt", DESCENDING).limit(limit))
        
        activities_data = []
        for act in activities:
            activity_item = {
                "id": str(act.get('_id')),
                "lead_id": act.get('lead_id'),
                "activityType": act.get('activityType'),
                "description": act.get('description'),
                "performedByName": act.get('performedByName', 'Unknown'),
                "createdAt": iso_from_maybe_dt(act.get('createdAt'))
            }
            activities_data.append(activity_item)
        
        return jsonify({
            "success": True,
            "activities": activities_data
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Log activity when lead is assigned
# -----------------------
@app.route('/api/leads/<lead_id>/assign', methods=['PATCH'])
@login_required
def assign_lead_to_caller(lead_id):
    """Assign a lead to a specific caller"""
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        payload = request.get_json(force=True) or {}
        caller_id = payload.get('callerId')

        if not caller_id:
            return jsonify({"success": False, "error": "callerId is required"}), 400

        db = get_mongo_db()
        from bson import ObjectId

        # Verify caller exists
        try:
            oid = ObjectId(caller_id)
            caller = db.callers.find_one({"_id": oid})
            if not caller:
                return jsonify({"success": False, "error": "Caller not found"}), 404
        except:
            return jsonify({"success": False, "error": "Invalid caller ID"}), 400

        # Update lead with assigned caller
        res = db.leads.update_one(
            {"id": lead_id},
            {"$set": {
                "assignedCaller": caller_id,
                "assignedCallerName": caller.get("username", ""),
                "assignedAt": datetime.utcnow()
            }}
        )

        if res.matched_count == 0:
            return jsonify({"success": False, "error": "Lead not found"}), 404

        activity_doc = {
            "lead_id": lead_id,
            "activityType": "assigned",
            "description": f"Assigned to {caller.get('username', '')}",
            "performedBy": session.get('caller_id'),
            "performedByName": session.get('user'),
            "createdAt": datetime.utcnow()
        }

        db.activities.insert_one(activity_doc)

        audit_doc = {
            "action": "lead_assigned",
            "performedBy": session.get('user'),
            "target": lead_id,
            "details": f"Lead assigned to {caller.get('username', '')}",
            "timestamp": datetime.utcnow()
        }

        db.audit_logs.insert_one(audit_doc)

        return jsonify({"success": True, "message": "Lead assigned successfully"})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# -----------------------
# Get audit logs (admin only)
# -----------------------
@app.route('/api/audit-logs', methods=['GET'])
@login_required
def get_audit_logs():
    """Get audit logs (admin only)"""
    if session.get('role') != 'admin':
        return jsonify({"success": False, "error": "Unauthorized"}), 403
    try:
        db = get_mongo_db()
        limit = int(request.args.get('limit', 100))

        logs = list(db.audit_logs.find().sort("timestamp", DESCENDING).limit(limit))

        logs_data = []
        for log in logs:
            logs_data.append({
                "id": str(log.get('_id')),
                "action": log.get('action'),
                "performedBy": log.get('performedBy'),
                "target": log.get('target'),
                "details": log.get('details'),
                "timestamp": log.get('timestamp').isoformat() if isinstance(log.get('timestamp'), datetime) else str(log.get('timestamp'))
            })

        return jsonify({"success": True, "logs": logs_data})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# -----------------------
# Start app
# -----------------------
if __name__ == '__main__':
    print("Starting CRM Flask app with MongoDB integration...")
    port = int(os.environ.get('PORT', 5000))
    debug_mode = os.environ.get('FLASK_DEBUG', '1') == '1'
    # On Windows the watchdog reloader can cause OSError 10038; disable the reloader to avoid crashes.
    app.run(host='0.0.0.0', port=port, debug=debug_mode, use_reloader=False)
