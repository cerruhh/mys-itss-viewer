from flask import Flask, render_template, request, url_for
import re
import os
import json
import math

app = Flask(__name__)

RECUT_DIR = "recut"
MESSAGES_PER_PAGE = 3000

@app.route("/")
def index():
    files = sorted([f for f in os.listdir(RECUT_DIR) if f.endswith(".json")])
    return render_template("view.html", files=files, messages=None, selected=None,
                           page=1, total_pages=1, filename=None)

@app.route("/view")
def view():
    filename = request.args.get("file")
    page = int(request.args.get("page", 1))
    files = sorted([f for f in os.listdir(RECUT_DIR) if f.endswith(".json")])

    if not filename:
        return render_template("view.html", files=files, messages=None, selected=None,
                               page=1, total_pages=1, filename=None)

    path = os.path.join(RECUT_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f).get("messages", [])

    total_messages = len(data)
    total_pages = max(1, math.ceil(total_messages / MESSAGES_PER_PAGE))

    # clamp page
    page = max(1, min(page, total_pages))

    start_idx = (page - 1) * MESSAGES_PER_PAGE
    end_idx = start_idx + MESSAGES_PER_PAGE
    messages = data[start_idx:end_idx]

    return render_template(
        "view.html",
        files=files,
        messages=messages,
        selected=filename,
        page=page,
        total_pages=total_pages,
        filename=filename
    )


if __name__ == "__main__":
    app.run(debug=True)

