import os
import json
from flask import Flask, request, jsonify, send_file
from google import genai
from PIL import Image
from werkzeug.utils import secure_filename

app = Flask(__name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key) if api_key else None
model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")

# Pre-loaded database with 1 sample Found item so you can test immediately
database = {
    "found": [
        {
            "id": "F1",
            "item": "Black Boat Earbuds",
            "desc": "Black wireless earbuds charging case with a small scratch on the lid and a blue sticker inside.",
            "location": "College Canteen",
            "time": "11:00 AM",
            "email": "finder@college.edu",
            "image_path": None
        }
    ],
    "lost": []
}

@app.route("/")
def home():
    return send_file("index.html")

@app.route("/submit", methods=["POST"])
def submit_item():
    report_type = request.form.get("type")
    item_name = request.form.get("item")
    desc = request.form.get("desc")
    location = request.form.get("location")
    time_str = request.form.get("time")
    email = request.form.get("email")

    if report_type not in ("Lost", "Found"):
        return jsonify({"error": "Invalid report type"}), 400

    required_fields = {
        "item": item_name,
        "desc": desc,
        "location": location,
        "time": time_str,
        "email": email,
    }
    missing_fields = [name for name, value in required_fields.items() if not value or not value.strip()]
    if missing_fields:
        return jsonify({"error": f"Missing required fields: {', '.join(missing_fields)}"}), 400
    
    image_path = None
    if "photo" in request.files and request.files["photo"].filename != "":
        photo = request.files["photo"]
        filename = secure_filename(photo.filename)
        if not filename:
            return jsonify({"error": "Invalid photo filename"}), 400
        image_path = os.path.join(UPLOAD_FOLDER, filename)
        photo.save(image_path)

    entry = {
        "id": f"{report_type[0]}{len(database[report_type.lower()]) + 1}",
        "item": item_name,
        "desc": desc,
        "location": location,
        "time": time_str,
        "email": email,
        "image_path": image_path
    }

    database[report_type.lower()].append(entry)

    if report_type == "Found":
        return jsonify({
            "status": "saved",
            "message": f"✅ Found item '{item_name}' added to the AI Detective database!"
        })

    if client is None:
        return jsonify({
            "error": "GEMINI_API_KEY is not configured",
            "message": "Set GEMINI_API_KEY in the environment before submitting lost items."
        }), 503

    prompt = f"""
    You are an intelligent Lost & Found Detective AI.
    Compare this LOST ITEM against the list of FOUND ITEMS below.
    Check if the item type, color, brand, description, location, and timestamps match logically.

    LOST ITEM:
    Name: {item_name}
    Description: {desc}
    Location: {location}
    Time: {time_str}

    FOUND ITEMS DATABASE:
    {json.dumps(database['found'], indent=2)}

    Return ONLY valid JSON (no markdown, no backticks) in this exact format:
    {{
        "match_found": true,
        "matched_item": "Name of the matched found item",
        "confidence": 90,
        "reason": "Short explanation of why they match",
        "question_1": "Security question 1 that only the real owner would know based on the found item details",
        "question_2": "Security question 2 to verify ownership",
        "finder_email": "email of the finder"
    }}
    If no match exists, set "match_found" to false.
    """

    contents = [prompt]
    if image_path:
        with Image.open(image_path) as uploaded_image:
            contents.append(uploaded_image.copy())

    response = client.models.generate_content(model=model_name, contents=contents)

    raw_text = response.text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.removeprefix("```json").removeprefix("```").strip()
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3].strip()
    try:
        ai_result = json.loads(raw_text)
    except json.JSONDecodeError:
        return jsonify({"error": "The AI returned invalid JSON"}), 502

    return jsonify(ai_result)

if __name__ == "__main__":
    app.run(debug=True, port=5000)