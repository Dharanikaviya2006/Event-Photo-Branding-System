from base64 import b64decode
import binascii
import re

from flask import Flask, jsonify, request, render_template
import mysql.connector

app = Flask(__name__, template_folder=".")

# DB CONFIG
db_config = {
    "host": "localhost",
    "user": "root",
    "password": "mysql",  # PUT YOUR PASSWORD
    "database": "event_db",
}

BASE64_IMAGE_PATTERN = re.compile(
    r"^data:image/(?P<format>png|jpg|jpeg);base64,(?P<data>[A-Za-z0-9+/=\s]+)$",
    re.IGNORECASE,
)


def get_db_connection():
    return mysql.connector.connect(**db_config)


def normalize_tags(raw_tags):
    if isinstance(raw_tags, list):
        return " ".join(str(tag).strip() for tag in raw_tags if str(tag).strip())
    return str(raw_tags or "").strip()


def normalize_base64_image(data):
    if not isinstance(data, str):
        return None

    match = BASE64_IMAGE_PATTERN.match(data.strip())
    if not match:
        return None

    encoded_bytes = re.sub(r"\s+", "", match.group("data"))

    try:
        b64decode(encoded_bytes, validate=True)
    except (binascii.Error, ValueError):
        return None

    image_format = match.group("format").lower()
    if image_format == "jpg":
        image_format = "jpeg"

    return f"data:image/{image_format};base64,{encoded_bytes}"


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Max-Age"] = "3600"
    return response


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/save-image", methods=["POST", "OPTIONS"])
def save_image():
    if request.method == "OPTIONS":
        return ("", 204)

    conn = None
    cursor = None

    try:
        data = request.get_json(silent=True) or {}

        image = normalize_base64_image(
            data.get("image") or data.get("previewBase64") or ""
        )
        caption = str(data.get("caption") or "").strip()
        tags = normalize_tags(data.get("tags"))

        if not image:
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "Invalid Base64 preview image.",
                    }
                ),
                400,
            )

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO images (image_base64, caption, tags)
            VALUES (%s, %s, %s)
            """,
            (image, caption, tags),
        )
        conn.commit()

        return jsonify(
            {
                "success": True,
                "id": cursor.lastrowid,
                "stored_as": "base64",
            }
        )
    except mysql.connector.Error as error:
        print("DATABASE ERROR:", error)
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Failed to save preview to the database.",
                    "error": str(error),
                }
            ),
            500,
        )
    except Exception as error:
        print("ERROR:", error)
        return (
            jsonify(
                {
                    "success": False,
                    "message": "Unexpected error while saving preview.",
                    "error": str(error),
                }
            ),
            500,
        )
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.route("/health")
def health():
    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True)
