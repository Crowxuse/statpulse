
import os
import hmac
import secrets
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import psycopg
import pycountry

from flask import (
    Flask, request, session,
    render_template_string,
    redirect, Response, abort
)

app = Flask(__name__)

app.secret_key = os.environ["SECRET_KEY"]

DATABASE_URL = os.environ["DATABASE_URL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]

app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

DUBLIN = ZoneInfo("Europe/Dublin")

# =====================================
# COUNTRIES AND REGIONS
# =====================================

COUNTRIES = {
    c.alpha_2: c.name
    for c in pycountry.countries
}

REGIONS = {
    "IE": [
        "Carlow", "Cavan", "Clare", "Cork",
        "Donegal", "Dublin", "Galway", "Kerry",
        "Kildare", "Kilkenny", "Laois", "Leitrim",
        "Limerick", "Longford", "Louth", "Mayo",
        "Meath", "Monaghan", "Offaly", "Roscommon",
        "Sligo", "Tipperary", "Waterford",
        "Westmeath", "Wexford", "Wicklow"
    ],
    "GB": [
        "England", "Scotland",
        "Wales", "Northern Ireland"
    ],
    "PL": [
        "Dolnoslaskie", "Kujawsko-Pomorskie",
        "Lubelskie", "Lubuskie", "Lodzkie",
        "Malopolskie", "Mazowieckie",
        "Opolskie", "Podkarpackie",
        "Podlaskie", "Pomorskie", "Slaskie",
        "Swietokrzyskie", "Warminsko-Mazurskie",
        "Wielkopolskie", "Zachodniopomorskie"
    ]
}


# =====================================
# DATABASE
# =====================================

def connect():
    return psycopg.connect(DATABASE_URL)


def initialize(db):

    db.execute("""
        CREATE TABLE IF NOT EXISTS statistics (
            opened_hour TIMESTAMPTZ NOT NULL,
            device TEXT NOT NULL,
            operating_system TEXT NOT NULL,
            country TEXT NOT NULL,
            region TEXT NOT NULL,
            visits INTEGER NOT NULL DEFAULT 1,

            PRIMARY KEY (
                opened_hour,
                device,
                operating_system,
                country,
                region
            )
        )
    """)

    db.execute("""
        DELETE FROM statistics
        WHERE opened_hour < NOW() - INTERVAL '30 days'
    """)


# =====================================
# DEVICE AND OS DETECTION
# =====================================

def detect_device():

    ua = request.headers.get(
        "User-Agent", ""
    ).lower()

    if "ipad" in ua:
        device = "Tablet"
        system = "iPadOS"

    elif "iphone" in ua:
        device = "Phone"
        system = "iOS"

    elif "android" in ua:

        device = (
            "Phone" if "mobile" in ua
            else "Tablet"
        )

        system = "Android"

    elif "windows" in ua:
        device = "Laptop / PC"
        system = "Windows"

    elif "cros" in ua:
        device = "Laptop / PC"
        system = "ChromeOS"

    elif "macintosh" in ua:
        device = "Laptop / PC"
        system = "macOS"

    elif "linux" in ua:
        device = "Laptop / PC"
        system = "Linux"

    else:
        device = "Unknown"
        system = "Unknown"

    return device, system


# =====================================
# WEBSITE DESIGN
# =====================================

STYLE = """
<style>

* {
    box-sizing: border-box;
}

body {
    background: #0b1120;
    color: #eef4ff;
    font-family: Arial, sans-serif;
    margin: 0;
    padding: 30px;
}

.container {
    max-width: 1150px;
    margin: auto;
}

.logo {
    color: #62c9ff;
    font-size: 34px;
    font-weight: bold;
    letter-spacing: 3px;
}

.subtitle {
    color: #9cacc1;
    margin-bottom: 30px;
}

.card {
    background: #172338;
    padding: 24px;
    border-radius: 16px;
    margin-bottom: 20px;
    border: 1px solid #293953;
}

.number {
    font-size: 42px;
    color: #62c9ff;
    font-weight: bold;
}

button {
    background: #62c9ff;
    color: #0b1120;
    border: none;
    border-radius: 9px;
    padding: 13px 22px;
    font-size: 15px;
    font-weight: bold;
    cursor: pointer;
}

button:hover {
    background: #91ddff;
}

select {
    width: 100%;
    padding: 12px;
    background: #0b1120;
    color: white;
    border: 1px solid #40516a;
    border-radius: 8px;
    margin: 8px 0 20px;
}

table {
    width: 100%;
    border-collapse: collapse;
}

th, td {
    padding: 15px;
    text-align: left;
    border-bottom: 1px solid #293953;
}

th {
    color: #62c9ff;
}

tr:hover {
    background: #202f46;
}

.table-wrap {
    overflow-x: auto;
}

a {
    color: #62c9ff;
}

small {
    color: #9cacc1;
}

</style>
"""


# =====================================
# PUBLIC WEBSITE
# =====================================

@app.route("/")
def home():

    session["form_token"] = secrets.token_hex(24)

    # Record the opening hour in the form session.
    # No analytics record is saved without consent.

    session["opened_hour"] = (
        datetime.now(timezone.utc)
        .replace(minute=0, second=0, microsecond=0)
        .isoformat()
    )

    device, system = detect_device()

    return render_template_string(
        """
        <!DOCTYPE html>
        <html>
        <head>
            <title>StatPulse</title>
            <meta name="viewport"
                  content="width=device-width, initial-scale=1">
            {{ style | safe }}
        </head>

        <body>
        <div class="container">

            <div class="logo">STATPULSE</div>

            <p class="subtitle">
                Anonymous visitor statistics
            </p>

            <div class="card">

                <h1>Welcome to StatPulse</h1>

                <p>
                    Help us understand which devices
                    and regions visit this website.
                    Participation is optional.
                </p>

                <p>Device: {{ device }}</p>
                <p>Operating system: {{ system }}</p>

                <form method="POST" action="/record">

                    <input type="hidden"
                           name="token"
                           value="{{ token }}">

                    <label>Country</label>

                    <select name="country" id="country">

                        <option value="">
                            Prefer not to share
                        </option>

                        {% for code, name in countries %}

                        <option value="{{ code }}">
                            {{ name }}
                        </option>

                        {% endfor %}

                    </select>

                    <label>County / Region</label>

                    <select name="region" id="region">

                        <option value="">
                            Prefer not to share
                        </option>

                    </select>

                    <p>

                        <label>

                            <input type="checkbox"
                                   name="consent"
                                   required>

                            I agree to share anonymous
                            device, location and hourly
                            visit statistics.

                        </label>

                    </p>

                    <button type="submit">
                        Submit statistics
                    </button>

                </form>

                <p>
                    <small>
                        No GPS coordinates, home addresses
                        or IP addresses are stored by this
                        analytics application.

                        Statistics are retained for 30 days.
                    </small>
                </p>

            </div>

        </div>

        <script>

            const regions = {{ regions | tojson }};

            const country =
                document.getElementById("country");

            const region =
                document.getElementById("region");

            country.addEventListener("change", () => {

                region.replaceChildren(
                    new Option("Prefer not to share", "")
                );

                for (
                    const value of
                    regions[country.value] || []
                ) {

                    region.add(new Option(value, value));

                }

            });

        </script>

        </body>
        </html>
        """,

        style=STYLE,
        device=device,
        system=system,
        token=session["form_token"],
        countries=sorted(
            COUNTRIES.items(),
            key=lambda item: item[1]
        ),
        regions=REGIONS
    )


# =====================================
# RECORD ANONYMOUS STATISTICS
# =====================================

@app.route("/record", methods=["POST"])
def record():

    expected = session.get("form_token", "")

    received = request.form.get("token", "")

    if not expected or not hmac.compare_digest(
        expected, received
    ):
        abort(400)

    if request.form.get("consent") != "on":
        abort(400)

    opened = session.pop("opened_hour", None)
    session.pop("form_token", None)

    if not opened:
        abort(400)

    opened = datetime.fromisoformat(opened)

    device, system = detect_device()

    code = request.form.get("country", "")
    region = request.form.get("region", "")

    country = COUNTRIES.get(code, "Not shared")

    if region not in REGIONS.get(code, []):
        region = "Not shared"

    with connect() as db:

        initialize(db)

        db.execute("""
            INSERT INTO statistics (
                opened_hour,
                device,
                operating_system,
                country,
                region,
                visits
            )

            VALUES (%s, %s, %s, %s, %s, 1)

            ON CONFLICT (
                opened_hour,
                device,
                operating_system,
                country,
                region
            )

            DO UPDATE SET
                visits = statistics.visits + 1
        """, (
            opened,
            device,
            system,
            country,
            region
        ))

    return redirect("/thanks")


@app.route("/thanks")
def thanks():

    return render_template_string(
        """
        {{ style | safe }}

        <div class="container">
            <div class="card">
                <h1>Thank you!</h1>
                <p>Your anonymous statistics were saved.</p>
                <a href="/">Return home</a>
            </div>
        </div>
        """,
        style=STYLE
    )


# =====================================
# PASSWORD-PROTECTED ADMIN PANEL
# =====================================

@app.route("/admin")
def admin():

    auth = request.authorization

    valid = (
        auth is not None
        and auth.username == "admin"
        and hmac.compare_digest(
            (auth.password or "").encode(),
            ADMIN_PASSWORD.encode()
        )
    )

    if not valid:

        return Response(
            "Administrator login required",
            401,
            {
                "WWW-Authenticate":
                    'Basic realm="StatPulse Admin"'
            }
        )

    with connect() as db:

        initialize(db)

        total = db.execute("""
            SELECT COALESCE(SUM(visits), 0)
            FROM statistics
        """).fetchone()[0]

        rows = db.execute("""
            SELECT
                device,
                opened_hour,
                operating_system,
                country,
                region,
                visits

            FROM statistics

            WHERE visits >= 5

            ORDER BY opened_hour DESC

            LIMIT 1000
        """).fetchall()

    records = []

    for device, opened, system, country, region, count in rows:

        local = opened.astimezone(DUBLIN)

        records.append({
            "device": device,
            "time": local.strftime("%H:%M"),
            "date": local.strftime("%d/%m/%Y"),
            "system": system,
            "country": country,
            "region": region,
            "count": count
        })

    return render_template_string(
        """
        <!DOCTYPE html>
        <html>

        <head>

            <title>StatPulse Admin</title>

            <meta name="viewport"
                  content="width=device-width, initial-scale=1">

            <meta http-equiv="refresh" content="30">

            {{ style | safe }}

        </head>

        <body>
        <div class="container">

            <div class="logo">STATPULSE ADMIN</div>

            <p class="subtitle">
                Visitor analytics dashboard
            </p>

            <div class="card">

                <small>RECORDED VISITS</small>

                <div class="number">{{ total }}</div>

                <p>Automatic refresh: every 30 seconds</p>

            </div>

            <div class="card table-wrap">

                <h2>Visitor Statistics</h2>

                <table>

                    <tr>
                        <th>Device</th>
                        <th>Time</th>
                        <th>Date</th>
                        <th>OS</th>
                        <th>Country</th>
                        <th>County / Region</th>
                        <th>Visits</th>
                    </tr>

                    {% for row in records %}

                    <tr>

                        <td>{{ row.device }}</td>
                        <td>{{ row.time }}</td>
                        <td>{{ row.date }}</td>
                        <td>{{ row.system }}</td>
                        <td>{{ row.country }}</td>
                        <td>{{ row.region }}</td>
                        <td>{{ row.count }}</td>

                    </tr>

                    {% endfor %}

                </table>

                {% if not records %}

                    <p>No grouped statistics yet.</p>

                {% endif %}

                <small>
                    Times are displayed in Irish time.
                    Location groups appear after five
                    consenting visits in the same category.
                </small>

            </div>

            <button onclick="location.reload()">
                Refresh dashboard
            </button>

        </div>
        </body>
        </html>
        """,

        style=STYLE,
        total=total,
        records=records
    )


@app.after_request
def security_headers(response):

    response.headers["Cache-Control"] = "no-store"

    response.headers["X-Content-Type-Options"] = "nosniff"

    response.headers["X-Frame-Options"] = "DENY"

    response.headers["Referrer-Policy"] = "no-referrer"

    return response


# =====================================
# START SERVER
# =====================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000)),
        debug=False
    )
