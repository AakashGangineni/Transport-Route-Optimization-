from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from urllib.parse import quote_plus
from datetime import datetime, UTC
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    jwt_required,
    get_jwt_identity
)
import math

app = Flask(__name__)
CORS(app)

DB_PASSWORD = quote_plus("AG#0p1406")

app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"postgresql://postgres:{DB_PASSWORD}@localhost:5432/sector_map"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JWT_SECRET_KEY"] = "8c3f9d1e7a2b4c6f8d0e1a3c5b7d9f1e"

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
jwt = JWTManager(app)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)


class Sector(db.Model):
    __tablename__ = "sectors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    sector_name = db.Column(db.String(150), nullable=False)
    color = db.Column(db.String(30), nullable=False)
    opacity = db.Column(db.Float, nullable=False)
    student_count = db.Column(db.Integer, default=0)
    recommended_bus = db.Column(db.String(50))
    recommendation = db.Column(db.Text)
    class_name = db.Column(db.Text)
    section_name = db.Column(db.Text)
    landmark = db.Column(db.Text)

    geojson = db.Column(db.JSON, nullable=False)

    created_at = db.Column(
    db.DateTime,
    default=lambda: datetime.now(UTC))

    updated_at = db.Column(
    db.DateTime,
    default=lambda: datetime.now(UTC),
    onupdate=lambda: datetime.now(UTC))

class BusAssignment(db.Model):
    __tablename__ = "bus_assignments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    data = db.Column(db.JSON, nullable=False, default=dict)
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC))

def unique_join(values):
    """Convert list values into comma-separated unique text."""
    cleaned = []

    for value in values:
        if value is None:
            continue

        value = str(value).strip()

        if not value or value == "—":
            continue

        if value not in cleaned:
            cleaned.append(value)

    return ", ".join(cleaned)
def get_bus_recommendation(student_count):

    if student_count <= 18:
        return (
            "20 Seater",
            "Good occupancy"
        )

    elif student_count <= 28:
        return (
            "30 Seater",
            "Good occupancy"
        )

    elif student_count <= 38:
        return (
            "40 Seater",
            "Good occupancy"
        )

    elif student_count <= 48:
        return (
            "50 Seater",
            "Good occupancy"
        )

    else:
        return (
            "Multiple Buses",
            f"{student_count} students exceed one bus capacity"
        )
def get_bus_analysis(student_count):

    if student_count == 0:
        return {
            "bus_type": "N/A",
            "capacity": 0,
            "buses_required": 0,
            "occupancy_pct": 0,
            "bus_status": "No students in this sector"
        }

    if student_count <= 20:
        bus_type = "20 Seater"
        capacity = 20
    elif student_count <= 35:
        bus_type = "35 Seater"
        capacity = 35
    elif student_count <= 50:
        bus_type = "50 Seater"
        capacity = 50
    else:
        bus_type = "50 Seater"
        capacity = 50

    buses_required = math.ceil(student_count / capacity)
    occupancy_pct = round((student_count / (buses_required * capacity)) * 100)

    if buses_required > 1:
        bus_status = f"Needs {buses_required} buses — consider splitting the sector"
    elif occupancy_pct < 50:
        bus_status = "Low occupancy — consider merging with a nearby sector"
    elif occupancy_pct >= 90:
        bus_status = "Near full capacity — monitor for overflow"
    else:
        bus_status = "Good occupancy — 1 bus is sufficient"

    return {
        "bus_type": bus_type,
        "capacity": capacity,
        "buses_required": buses_required,
        "occupancy_pct": occupancy_pct,
        "bus_status": bus_status
    }
def distance_km(lat1, lon1, lat2, lon2):

    R = 6371

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        +
        math.cos(math.radians(lat1))
        *
        math.cos(math.radians(lat2))
        *
        math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return R * c

def calculate_stop_optimization(students):
    
    if not students:
        return {
            "current_stops": 0,
            "optimized_stops": 0,
            "saved_stops": 0,
            "grouped_stops": []
        }

    # Create unique bus stops
    bus_stop_locations = {}

    for student in students:
        stop = student.get("busStop", "").strip()

        if not stop:
            continue

        if stop not in bus_stop_locations:
            bus_stop_locations[stop] = {
                "name": stop,
                "lat": student["lat"],
                "lng": student["lng"],
                "students": []
            }

        bus_stop_locations[stop]["students"].append(student)

    stops = list(bus_stop_locations.values())

    current_stops = len(stops)

    # Cluster nearby bus stops
    groups = []

    for stop in stops:
        assigned = False

        for group in groups:
            center = group[0]

            dist = distance_km(
                stop["lat"],
                stop["lng"],
                center["lat"],
                center["lng"]
            )

            # Merge stops within 2 km
            if dist <= 2:
                group.append(stop)
                assigned = True
                break

        if not assigned:
            groups.append([stop])

    grouped_stops = []

    for group in groups:

        student_names = []

        for stop in group:
            for student in stop["students"]:
                student_names.append(
                    student.get("name", "Unknown")
                )

        grouped_stops.append({
            "student_count": len(student_names),
            "student_names": student_names,
            "stop_count": len(group)
        })

    optimized_stops = len(groups)

    return {
        "current_stops": current_stops,
        "optimized_stops": optimized_stops,
        "saved_stops": current_stops - optimized_stops,
        "grouped_stops": grouped_stops
    }

    return {
        "current_stops": len(students),
        "optimized_stops": len(groups),
        "saved_stops": len(students) - len(groups),
        "grouped_stops": grouped_stops
    }

def extract_student_metadata(data, geojson):

    class_name = data.get("class_name", "")
    section_name = data.get("section_name", "")
    landmark = data.get("landmark", "")

    students = []
    student_count = 0
    recommended_bus = "Unknown"
    recommendation = "No students found"

    if isinstance(geojson, dict):
        props = geojson.get("properties") or {}
        students = props.get("students") or []

        student_count = len(students)

        recommended_bus, recommendation = \
            get_bus_recommendation(student_count)

    if not class_name:
        class_name = unique_join([
            student.get("class")
            for student in students
            if isinstance(student, dict)
        ])

    if not section_name:
        section_name = unique_join([
            student.get("section")
            for student in students
            if isinstance(student, dict)
        ])

    if not landmark:
        landmark = unique_join([
            student.get("landmark")
            for student in students
            if isinstance(student, dict)
        ])

    return (
        class_name,
        section_name,
        landmark,
        student_count,
        recommended_bus,
        recommendation
    )

def generate_recommendations(student_count):
    
    recommendations = []

    if student_count < 10:
        recommendations.append(
            "Very low occupancy. Consider merging with nearby route."
        )

    elif student_count > 45:
        recommendations.append(
            "Bus nearing full capacity. Consider larger bus."
        )

    elif student_count > 50:
        recommendations.append(
            "Capacity exceeded. Additional bus required."
        )

    return recommendations

def update_geojson_properties(geojson, sector):
    """Keep GeoJSON properties synced with DB columns."""
    if not isinstance(geojson, dict):
        return geojson

    geojson = dict(geojson)
    props = dict(geojson.get("properties") or {})

    props["name"] = sector.sector_name
    props["dbId"] = sector.id
    props["fill"] = sector.color
    props["stroke"] = sector.color
    props["fill-opacity"] = sector.opacity

    props["class_name"] = sector.class_name or ""
    props["section_name"] = sector.section_name or ""
    props["landmark"] = sector.landmark or ""

    geojson["properties"] = props
    return geojson


def reorder_user_sectors(user_id):
    """Keep sector names as Sector 1, Sector 2, ... for one user."""
    sectors = Sector.query.filter_by(user_id=user_id).order_by(Sector.id).all()

    for index, sector in enumerate(sectors, start=1):
        sector.sector_name = f"Sector {index}"
        sector.geojson = update_geojson_properties(sector.geojson, sector)


def get_centroid(geojson):
    """Get [lat, lng] centroid from a GeoJSON polygon."""
    try:
        coords = geojson["geometry"]["coordinates"][0]
        n = len(coords) - 1
        if n == 0:
            return [0, 0]
        lng_sum = sum(c[0] for c in coords[:n])
        lat_sum = sum(c[1] for c in coords[:n])
        return [lat_sum / n, lng_sum / n]
    except (KeyError, IndexError, TypeError):
        return [0, 0]


def haversine(p1, p2):
    """Distance in km between two [lat, lng] points."""
    R = 6371
    lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def get_bus_label(count):
    BUS_CAPS = [
        (10, "10 Seater"),
        (20, "20 Seater"),
        (40, "40 Seater"),
    ]
    for cap, label in BUS_CAPS:
        if count <= cap:
            return label
    return "Multiple Buses"


@app.route("/")
def home():
    return "Sector Map Backend Running"


@app.route("/register", methods=["POST"])
def register():
    data = request.get_json() or {}

    username = data.get("username")
    email = data.get("email")
    password = data.get("password")

    if not username or not email or not password:
        return jsonify({"error": "username, email and password are required"}), 400

    existing_user = User.query.filter(
        (User.username == username) | (User.email == email)
    ).first()

    if existing_user:
        return jsonify({"error": "Username or email already exists"}), 409

    user = User(
        username=username,
        email=email,
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8")
    )

    db.session.add(user)
    db.session.commit()

    return jsonify({"message": "User registered successfully"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}

    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    user = User.query.filter_by(username=username).first()

    if not user or not bcrypt.check_password_hash(user.password_hash, password):
        return jsonify({"error": "Invalid username or password"}), 401

    token = create_access_token(identity=str(user.id))

    return jsonify({
        "message": "Login successful",
        "token": token
    })

@app.route("/save-sector", methods=["POST"])
@jwt_required()
def save_sector():

    user_id = int(get_jwt_identity())

    data = request.get_json() or {}

    print("========== SAVE SECTOR ==========")
    print(data)
    print("=================================")

    color = data.get("color", "#1138e3")
    opacity = data.get("opacity", 0.4)
    geojson = data.get("geojson")

    if not geojson:
        return jsonify({
            "error": "geojson is required"
        }), 400

    try:

        next_no = (
            Sector.query
            .filter_by(user_id=user_id)
            .count()
        ) + 1

        sector_name = f"Sector {next_no}"

        (
            class_name,
            section_name,
            landmark,
            student_count,
            recommended_bus,
            recommendation
        ) = extract_student_metadata(
            data,
            geojson
        )

        geojson = dict(geojson)

        props = dict(
            geojson.get("properties") or {}
        )

        props.update({
            "name": sector_name,
            "fill": color,
            "stroke": color,
            "fill-opacity": opacity,
            "class_name": class_name,
            "section_name": section_name,
            "landmark": landmark,
            "student_count": student_count
        })

        geojson["properties"] = props

        sector = Sector(
            user_id=user_id,
            sector_name=sector_name,
            color=color,
            opacity=opacity,

            student_count=student_count,
            recommended_bus=recommended_bus,
            recommendation=recommendation,

            class_name=class_name,
            section_name=section_name,
            landmark=landmark,

            geojson=geojson
        )

        db.session.add(sector)
        db.session.commit()

        print("FIRST COMMIT SUCCESS")

        geojson = dict(sector.geojson)

        props = dict(
            geojson.get("properties") or {}
        )

        props["dbId"] = sector.id

        geojson["properties"] = props

        sector.geojson = geojson

        db.session.commit()

        print("SECOND COMMIT SUCCESS")

        return jsonify({
            "message": "Sector saved successfully",
            "sector_id": sector.id,
            "sector_name": sector.sector_name,
            "student_count": student_count,
            "recommended_bus": recommended_bus
        }), 201

    except Exception as e:

        db.session.rollback()

        import traceback

        print("\n========== SAVE SECTOR ERROR ==========")
        traceback.print_exc()
        print("ERROR TYPE:", type(e))
        print("ERROR:", str(e))
        print("=======================================\n")

        return jsonify({
            "error": str(e)
        }), 500


    
@app.route("/my-sectors", methods=["GET"])
@jwt_required()
def my_sectors():
    user_id = int(get_jwt_identity())

    sectors = Sector.query.filter_by(
        user_id=user_id
    ).order_by(Sector.id).all()

    result = []

    for sec in sectors:
        result.append({
            "id": sec.id,
            "sector_name": sec.sector_name,
            "color": sec.color,
            "opacity": sec.opacity,

            "student_count": sec.student_count,
            "recommended_bus": sec.recommended_bus,
            "recommendation": sec.recommendation,

            "class_name": sec.class_name,
            "section_name": sec.section_name,
            "landmark": sec.landmark,
            "geojson": sec.geojson
        })

    return jsonify(result)


@app.route("/update-sector/<int:sector_id>", methods=["PUT"])
@jwt_required()
def update_sector(sector_id):
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}

    sector = Sector.query.filter_by(
        id=sector_id,
        user_id=user_id
    ).first()

    if not sector:
        return jsonify({"error": "Sector not found"}), 404

    sector.sector_name = data.get("sector_name", sector.sector_name)
    sector.color = data.get("color", sector.color)
    sector.opacity = data.get("opacity", sector.opacity)

    if "geojson" in data:
        geojson = data["geojson"]
    else:
        geojson = sector.geojson

    (
        class_name,
        section_name,
        landmark,
        student_count,
        recommended_bus,
        recommendation
    ) = extract_student_metadata(data, geojson)

    sector.class_name = class_name or sector.class_name
    sector.section_name = section_name or sector.section_name
    sector.landmark = landmark or sector.landmark

    sector.student_count = student_count
    sector.recommended_bus = recommended_bus
    sector.recommendation = recommendation

    sector.geojson = update_geojson_properties(geojson, sector)

    db.session.commit()

    return jsonify({
        "message": "Sector updated successfully",
        "sector_id": sector.id,
        "class_name": sector.class_name,
        "section_name": sector.section_name,
        "landmark": sector.landmark
    })


@app.route("/delete-sector/<int:sector_id>", methods=["DELETE"])
@jwt_required()
def delete_sector(sector_id):
    user_id = int(get_jwt_identity())

    try:
        sector = Sector.query.filter_by(
            id=sector_id,
            user_id=user_id
        ).first()

        if not sector:
            return jsonify({"error": "Sector not found"}), 404

        db.session.delete(sector)
        db.session.flush()

        reorder_user_sectors(user_id)
        db.session.commit()

        remaining = Sector.query.filter_by(user_id=user_id).order_by(Sector.id).all()

        return jsonify({
            "message": "Sector deleted and reordered successfully",
            "remaining_sectors": [
                {
                    "id": sec.id,
                    "sector_name": sec.sector_name,
                    "color": sec.color,
                    "opacity": sec.opacity,
                    "class_name": sec.class_name,
                    "section_name": sec.section_name,
                    "landmark": sec.landmark,
                    "geojson": sec.geojson
                }
                for sec in remaining
            ]
        }), 200

    except Exception as e:
        db.session.rollback()
        print("Delete error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/clear-all-data", methods=["DELETE"])
@jwt_required()
def clear_all_data():
    user_id = int(get_jwt_identity())

    try:
        Sector.query.filter_by(user_id=user_id).delete()
        # Students.query.filter_by(user_id=user_id).delete()  # if exists

        db.session.commit()

        return jsonify({"message": "All data cleared"}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

@app.route("/download-my-sectors", methods=["GET"])
@jwt_required()
def download_my_sectors():
    user_id = int(get_jwt_identity())

    sectors = Sector.query.filter_by(user_id=user_id).order_by(Sector.id).all()

    geojson_output = {
        "type": "FeatureCollection",
        "features": [sec.geojson for sec in sectors]
    }

    return jsonify(geojson_output)

@app.route("/check-bus-availability", methods=["POST"])
@jwt_required()
def check_bus_availability():
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}

    lat = data.get("lat")
    lng = data.get("lng")

    if lat is None or lng is None:
        return jsonify({"error": "lat and lng are required"}), 400

    try:
        lat = float(lat)
        lng = float(lng)
    except (ValueError, TypeError):
        return jsonify({"error": "lat and lng must be valid numbers"}), 400

    sectors = Sector.query.filter_by(user_id=user_id).order_by(Sector.id).all()

    # --- Point-in-polygon check ---
    def point_in_polygon(lat, lng, coords):
        inside = False
        n = len(coords)
        j = n - 1
        for i in range(n):
            xi, yi = coords[i][0], coords[i][1]  # lng, lat
            xj, yj = coords[j][0], coords[j][1]
            if ((yi > lat) != (yj > lat)) and \
               (lng < (xj - xi) * (lat - yi) / (yj - yi) + xi):
                inside = not inside
            j = i
        return inside

    matched_sector = None
    for sector in sectors:
        try:
            coords = sector.geojson["geometry"]["coordinates"][0]
            if point_in_polygon(lat, lng, coords):
                matched_sector = sector
                break
        except (KeyError, TypeError, IndexError):
            continue

    sector_result = None
    if matched_sector:
        analysis = get_bus_analysis(matched_sector.student_count)
        seats_left = analysis["capacity"] - matched_sector.student_count

        if seats_left > 5:
            verdict = f"Seats available — {seats_left} seat{'s' if seats_left != 1 else ''} free in the {matched_sector.sector_name} bus."
            verdict_status = "available"
        elif seats_left > 0:
            verdict = f"Almost full — only {seats_left} seat{'s' if seats_left != 1 else ''} left. Enroll quickly."
            verdict_status = "almost_full"
        else:
            verdict = f"Bus is full ({matched_sector.student_count} students). A new bus may be needed."
            verdict_status = "full"

        sector_result = {
            "sector_name": matched_sector.sector_name,
            "bus_type": analysis["bus_type"],
            "capacity": analysis["capacity"],
            "students_enrolled": matched_sector.student_count,
            "seats_available": max(0, seats_left),
            "verdict": verdict,
            "verdict_status": verdict_status
        }

    # --- Nearest bus stop ---
    all_students = []
    for sector in sectors:
        students = sector.geojson.get("properties", {}).get("students", [])
        all_students.extend(students)

    stop_map = {}
    for s in all_students:
        stop = (s.get("busStop") or "").strip()
        if not stop:
            continue
        if stop not in stop_map:
            stop_map[stop] = {"name": stop, "lat": s["lat"], "lng": s["lng"], "count": 1}
        else:
            stop_map[stop]["count"] += 1
            stop_map[stop]["lat"] += s["lat"]
            stop_map[stop]["lng"] += s["lng"]

    # Average coordinates per stop
    for st in stop_map.values():
        st["lat"] /= st["count"]
        st["lng"] /= st["count"]

    nearest_stop = None
    nearest_dist = float("inf")
    for st in stop_map.values():
        d = distance_km(lat, lng, st["lat"], st["lng"])
        if d < nearest_dist:
            nearest_dist = d
            nearest_stop = st

    stop_result = None
    if nearest_stop:
        walkable = nearest_dist <= 1
        dist_text = f"{int(nearest_dist * 1000)} m" if nearest_dist < 1 else f"{nearest_dist:.2f} km"
        stop_result = {
            "stop_name": nearest_stop["name"],
            "distance": dist_text,
            "distance_km": round(nearest_dist, 4),
            "students_at_stop": nearest_stop["count"],
            "walkable": walkable,
            "verdict": "Within walkable range (under 1 km)." if walkable else f"Stop is {dist_text} away — may be too far to walk."
        }

    return jsonify({
        "lat": lat,
        "lng": lng,
        "sector": sector_result,
        "nearest_stop": stop_result
    })


@app.route("/sector-recommendations", methods=["GET"])
@jwt_required()
def sector_recommendations():

    user_id = int(get_jwt_identity())
    sectors = Sector.query.filter_by(user_id=user_id).all()
    results = []

    for sector in sectors:

        students = (
            sector.geojson
            .get("properties", {})
            .get("students", [])
        )

        analysis = get_bus_analysis(sector.student_count)
        stop_analysis = calculate_stop_optimization(students)

        results.append({
            "sector_id": sector.id,
            "sector_name": sector.sector_name,
            "student_count": sector.student_count,
            "bus_type": analysis["bus_type"],
            "capacity": analysis["capacity"],
            "buses_required": analysis["buses_required"],
            "occupancy_pct": analysis["occupancy_pct"],
            "bus_status": analysis["bus_status"],
            "current_stops": stop_analysis["current_stops"],
            "optimized_stops": stop_analysis["optimized_stops"],
            "saved_stops": stop_analysis["saved_stops"],
            "grouped_stops": stop_analysis["grouped_stops"],
            "recommendation": sector.recommendation
        })

    return jsonify(results)


@app.route("/optimize-sectors", methods=["GET"])
@jwt_required()
def optimize_sectors():
    user_id = int(get_jwt_identity())
    sectors = Sector.query.filter_by(user_id=user_id).all()

    if len(sectors) < 2:
        return jsonify({"optimizations": []})

    optimizations = []
    processed_pairs = set()

    for i, a in enumerate(sectors):
        if a.student_count == 0:
            continue
        ca = get_centroid(a.geojson)
        for j, b in enumerate(sectors):
            if i == j or b.student_count == 0:
                continue
            pair_key = tuple(sorted([a.id, b.id]))
            if pair_key in processed_pairs:
                continue
            processed_pairs.add(pair_key)

            combined = a.student_count + b.student_count
            if combined > 40:
                continue

            cb = get_centroid(b.geojson)
            dist = haversine(ca, cb)
            if dist > 5.0:
                continue

            a_bus = get_bus_label(a.student_count)
            b_bus = get_bus_label(b.student_count)
            combined_bus = get_bus_label(combined)

            if a.student_count <= b.student_count:
                from_sec, to_sec = a, b
                from_bus = a_bus
            else:
                from_sec, to_sec = b, a
                from_bus = b_bus

            optimizations.append({
                "from_name": from_sec.sector_name,
                "from_id": from_sec.id,
                "from_students": from_sec.student_count,
                "from_bus": from_bus,
                "to_name": to_sec.sector_name,
                "to_id": to_sec.id,
                "to_students": to_sec.student_count,
                "to_bus": get_bus_label(to_sec.student_count),
                "combined_students": combined,
                "suggested_bus": combined_bus,
                "distance_km": round(dist, 2),
                "bus_saved": from_bus
            })

    bus_rank = {
        "Multiple Buses": 4, "40 Seater": 3,
        "20 Seater": 2, "10 Seater": 1
    }
    optimizations.sort(key=lambda x: (
        -bus_rank.get(x["bus_saved"], 0),
        x["from_students"]
    ))

    return jsonify({"optimizations": optimizations})


@app.route("/save-bus-assignments", methods=["POST"])
@jwt_required()
def save_bus_assignments():
    user_id = int(get_jwt_identity())
    body = request.get_json() or {}

    ba = BusAssignment.query.filter_by(user_id=user_id).first()
    if not ba:
        ba = BusAssignment(user_id=user_id, data=body)
        db.session.add(ba)
    else:
        ba.data = body
    db.session.commit()
    return jsonify({"message": "Bus assignments saved"}), 200


@app.route("/get-bus-assignments", methods=["GET"])
@jwt_required()
def get_bus_assignments():
    user_id = int(get_jwt_identity())
    ba = BusAssignment.query.filter_by(user_id=user_id).first()
    if not ba:
        return jsonify({"assignments": {}, "counter": 0})
    return jsonify(ba.data)


if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(debug=True, port=5000)
