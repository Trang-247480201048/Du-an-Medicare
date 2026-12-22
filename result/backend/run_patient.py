
from pathlib import Path

from flask import send_from_directory, abort
from waitress import serve

from app import app

PATIENT_DIR = Path(r"D:\result\user").resolve()


@app.get("/patient")
def patient_redirect():
    return send_from_directory(
        str(PATIENT_DIR),
        "trang-chu.html"
    )


@app.get("/patient/")
def patient_home():
    return send_from_directory(
        str(PATIENT_DIR),
        "trang-chu.html"
    )


@app.get("/patient/<path:filename>")
def patient_assets(filename):
    target = (PATIENT_DIR / filename).resolve()

    if not target.is_relative_to(PATIENT_DIR):
        abort(404)

    if not target.is_file():
        abort(404)

    return send_from_directory(
        str(PATIENT_DIR),
        filename
    )


if __name__ == "__main__":
    print("MediCare Patient:")
    print("http://127.0.0.1:8080/patient/")

    serve(
        app,
        host="127.0.0.1",
        port=8080,
        threads=8
    )
