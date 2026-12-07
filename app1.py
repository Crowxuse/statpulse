
import os
import re
import hmac
import secrets
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import psycopg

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
LOCATION_DB = Path(__file__).with_name("locations.mmdb")


# =====================================
# DATABASE
# =====================================

def connect():
    return psycopg.connect(DATABASE_URL)


def initialize(db):

    db.execute("SELECT pg_advisory_xact_lock(9284215)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS statistics (
            opened_hour TIMESTAMPTZ NOT NULL,
            device TEXT NOT NULL,
            operating_system TEXT NOT NULL,
            country TEXT NOT NULL,
            region TEXT NOT NULL,
            routing_key TEXT NOT NULL DEFAULT 'Not shared',
            visits INTEGER NOT NULL DEFAULT 1,

            PRIMARY KEY (
                opened_hour,
                device,
                operating_system,
                country,
                region,
                routing_key
            )
        )
    """)

    # Upgrade existing database without deleting visits.

    pk = db.execute("""
        SELECT pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conrelid = 'statistics'::regclass
        AND contype = 'p'
    """).fetchone()

    if pk and "routing_key" not in pk[0]:

        db.execute("""
            ALTER TABLE statistics
            ADD COLUMN IF NOT EXISTS routing_key
            TEXT NOT NULL DEFAULT 'Not shared'
        """)

        db.execute("""
            ALTER TABLE statistics
            DROP CONSTRAINT statistics_pkey
        """)

        db.execute("""
            ALTER TABLE statistics
            ADD PRIMARY KEY (
                opened_hour,
                device,
                operating_system,
                country,
                region,
                routing_key
            )
        """)

    db.execute("""
        DELETE FROM statistics
        WHERE opened_hour < NOW() - INTERVAL '30 days'
    """)


# =====================================
# DEVICE DETECTION
# =====================================

def detect_device():

    ua = request.headers.get(
        "User-Agent", ""
    ).lower()

    if "ipad" in ua:
        return "Tablet", "iPadOS"

    elif "iphone" in ua:
        return "Phone", "iOS"

    elif "android" in ua:
        device = (
            "Phone" if "mobile" in ua
            else "Tablet"
        )
        return device, "Android"

    elif "windows" in ua:
        return "Laptop / PC", "Windows"

    elif "cros" in ua:
        return "Laptop / PC", "ChromeOS"

    elif "macintosh" in ua:
        return "Laptop / PC", "macOS"

    elif "linux" in ua:
        return "Laptop / PC", "Linux"

    return "Unknown", "Unknown"


# =====================================
# APPROXIMATE LOCATION
# =====================================

def detect_location():

    if not LOCATION_DB.is_file():

        app.logger.warning(
            "Location database missing: locations.mmdb"
        )

        return "Unknown", "Unknown"

    ip = request.headers.get("CF-Connecting-IP")

    if not ip:

        app.logger.warning(
            "Location lookup unavailable: missing header"
        )

        return "Unknown", "Unknown"

    try:

        import geoip2.database

        with geoip2.database.Reader(
            str(LOCATION_DB)
        ) as reader:

            result = reader.city(ip)

            country = (
                result.country.name or "Unknown"
            )

            region = (
                result.subdivisions.most_specific.name
                or "Unknown"
            )

            return country, region

    except Exception as error:

        app.logger.warning(
            "Location lookup failed: %s",
            type(error).__name__
        )

        return "Unknown", "Unknown"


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
    max-width: 1400px;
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

button:disabled {
    opacity: 0.4;
    cursor: not-allowed;
}

input[type="text"] {
    width: 100%;
    max-width: 300px;
    padding: 14px;
    background: #0b1120;
    color: white;
    border: 1px solid #40516a;
    border-radius: 8px;
    font-size: 18px;
    text-transform: uppercase;
}

.choice {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 14px;
    margin: 8px 8px 8px 0;
    border: 1px solid #40516a;
    border-radius: 9px;
    cursor: pointer;
}

.choice:has(input:checked) {
    background: #203d52;
    border-color: #62c9ff;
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
    background: #202f46;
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

    session["opened_hour"] = (
        datetime.now(timezone.utc)
        .replace(minute=0, second=0, microsecond=0)
        .isoformat()
    )

    return render_template_string("""

    <!DOCTYPE html>
    <html lang="en">

    <head>
        <title>StatPulse</title>

        <meta name="viewport"
              content="width=device-width, initial-scale=1">

        {{ style | safe }}
    </head>

    <body>

    <div class="container">

        <div class="logo">STATPULSE</div>

        <p class="subtitle">Visitor statistics</p>

        <div class="card">

            <h1>Ready?</h1>

            <p>
                With your permission, we will use your
                IP address to estimate your country
                and county or region.
            </p>

            <p>Optional information collected:</p>

            <ul>
                <li>Device type</li>
                <li>Operating system</li>
                <li>Visit date and hour</li>
                <li>Estimated country</li>
                <li>Estimated county or region</li>
                <li>Eircode routing key, if provided</li>
            </ul>

            <p>
                Statistics are grouped and kept for
                30 days. Your full Eircode, home
                address and IP address are not saved
                in our analytics database.
            </p>

            <form method="POST" action="/record"
                  id="ready-form">

                <input type="hidden"
                       name="token"
                       value="{{ token }}">

                <label class="choice">
                    <input type="radio"
                           name="consent"
                           value="on"
                           required>

                    Yes, allow
                </label>

                <label class="choice">
                    <input type="radio"
                           name="consent"
                           value="no"
                           required>

                    No, thanks
                </label>

                <div id="routing-section" hidden>

                    <h3>Eircode routing key (optional)</h3>

                    <input type="text"
                           id="routing-key"
                           name="routing_key"
                           maxlength="3"
                           placeholder="Example: R32"
                           autocomplete="off"
                           disabled>

                    <p>
                        <small>
                            Enter only the first three
                            characters, not your full
                            Eircode.
                        </small>
                    </p>

                </div>

                <br><br>

                <button type="submit"
                        id="start"
                        disabled>

                    Start

                </button>

            </form>

        </div>

        <small>
            <a href="https://db-ip.com"
               rel="noreferrer">
                IP Geolocation by DB-IP
            </a>
        </small>

    </div>

    <script>

        const form =
            document.getElementById("ready-form");

        const start =
            document.getElementById("start");

        const section =
            document.getElementById("routing-section");

        const routing =
            document.getElementById("routing-key");

        function updateChoice() {

            const choice = form.querySelector(
                'input[name="consent"]:checked'
            );

            start.disabled = !choice;

            const allowed =
                choice && choice.value === "on";

            section.hidden = !allowed;
            routing.disabled = !allowed;

            if (!allowed) {
                routing.value = "";
            }
        }

        form.addEventListener(
            "change", updateChoice
        );

        updateChoice();

    </script>

    </body>
    </html>

    """, style=STYLE, token=session["form_token"])


# =====================================
# RECORD STATISTICS
# =====================================

@app.route("/record", methods=["POST"])
def record():

    expected = session.get("form_token", "")
    received = request.form.get("token", "")

    if not expected or not hmac.compare_digest(
        expected, received
    ):
        abort(400)

    consent = request.form.get("consent")

    if consent not in ("on", "no"):
        abort(400)

    if consent == "no":

        session.pop("form_token", None)
        session.pop("opened_hour", None)

        return redirect("/thanks")

    routing_key = request.form.get(
        "routing_key", ""
    ).strip().upper()

    # Only accept a three-character routing key.
    # Never accept or store a full Eircode.

    if routing_key:

        if not re.fullmatch(
            r"(?:[A-Z][0-9]{2}|D6W)",
            routing_key
        ):
            return (
                "Enter only a three-character "
                "routing key, such as R32.",
                400
            )

    else:
        routing_key = "Not shared"

    opened = session.pop("opened_hour", None)
    session.pop("form_token", None)

    if not opened:
        abort(400)

    opened = datetime.fromisoformat(opened)

    device, system = detect_device()
    country, region = detect_location()

    with connect() as db:

        initialize(db)

        db.execute("""

            INSERT INTO statistics (
                opened_hour,
                device,
                operating_system,
                country,
                region,
                routing_key,
                visits
            )

            VALUES (%s, %s, %s, %s, %s, %s, 1)

            ON CONFLICT (
                opened_hour,
                device,
                operating_system,
                country,
                region,
                routing_key
            )

            DO UPDATE SET
                visits = statistics.visits + 1

        """, (
            opened,
            device,
            system,
            country,
            region,
            routing_key
        ))

    return result_page(
        country=country,
        region=region,
        routing_key=routing_key,
        device=device,
        system=system,
        saved=True
    )


# =====================================
# RESULTS PAGE
# =====================================

@app.route("/thanks")
def thanks():
    return result_page()


def result_page(
    country=None,
    region=None,
    routing_key=None,
    device=None,
    system=None,
    saved=False
):

    return render_template_string("""

    <!DOCTYPE html>
    <html>

    <head>
        <title>StatPulse | Results</title>

        <meta name="viewport"
              content="width=device-width, initial-scale=1">

        {{ style | safe }}
    </head>

    <body>

    <div class="container">

        <div class="logo">STATPULSE</div>

        <div class="card">

            <h1>You're ready!</h1>

            {% if saved %}

                <p>Your visit was counted.</p>

                <p><strong>Device:</strong>
                    {{ device }}</p>

                <p><strong>Operating system:</strong>
                    {{ system }}</p>

                <p><strong>Estimated country:</strong>
                    {{ country }}</p>

                <p><strong>Estimated county:</strong>
                    {{ region }}</p>

                <p><strong>Eircode routing key:</strong>
                    {{ routing_key }}</p>

            {% else %}

                <p>No analytics were recorded.</p>

            {% endif %}

        </div>

        <div class="card">

            <h2>Find your Eircode privately</h2>

            <p>
                You can look up your own Eircode
                using the official Eircode Finder.
                StatPulse does not receive your search.
            </p>

            <a href="https://finder.eircode.ie/"
               target="_blank"
               rel="noopener noreferrer">

                Open Eircode Finder

            </a>

        </div>

        <a href="/">Return home</a>

        <p>
            <small>
                <a href="https://db-ip.com"
                   rel="noreferrer">
                    IP Geolocation by DB-IP
                </a>
            </small>
        </p>

    </div>

    </body>
    </html>

    """,
        style=STYLE,
        country=country,
        region=region,
        routing_key=routing_key,
        device=device,
        system=system,
        saved=saved
    )


# =====================================
# ADMIN DASHBOARD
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
                routing_key,
                visits

            FROM statistics

            WHERE visits >= 5

            ORDER BY opened_hour DESC

        """).fetchall()

        # Include smaller groups in the same table,
        # without exposing individual location details.

        other_rows = db.execute("""

            SELECT
                device,
                opened_hour,
                operating_system,
                SUM(visits)

            FROM statistics

            WHERE visits < 5

            GROUP BY device, opened_hour,
                     operating_system

            ORDER BY opened_hour DESC

        """).fetchall()

    records = []

    for (
        device,
        opened,
        system,
        country,
        region,
        routing_key,
        count
    ) in rows:

        local = opened.astimezone(DUBLIN)

        records.append({
            "device": device,
            "time": local.strftime("%H:%M"),
            "date": local.strftime("%d/%m/%Y"),
            "system": system,
            "country": country,
            "region": region,
            "routing_key": routing_key,
            "count": count
        })

    for device, opened, system, count in other_rows:

        local = opened.astimezone(DUBLIN)

        records.append({
            "device": device,
            "time": local.strftime("%H:%M"),
            "date": local.strftime("%d/%m/%Y"),
            "system": system,
            "country": "Withheld",
            "region": "Withheld",
            "routing_key": "Withheld",
            "count": count
        })

    return render_template_string("""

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
                    <th>Eircode Routing Key</th>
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
                    <td>{{ row.routing_key }}</td>
                    <td>{{ row.count }}</td>

                </tr>

                {% endfor %}

            </table>

            {% if not records %}

                <p>No statistics recorded yet.</p>

            {% endif %}

            <br>

            <small>
                Times are displayed in Irish time.
                Smaller groups display device and OS
                totals without location details.
                Detailed groups require five matching
                consenting visits.
            </small>

        </div>

        <button onclick="location.reload()">
            Refresh dashboard
        </button>

        <p>
            <small>
                <a href="https://db-ip.com"
                   rel="noreferrer">
                    IP Geolocation by DB-IP
                </a>
            </small>
        </p>

    </div>

    </body>
    </html>

    """,
        style=STYLE,
        total=total,
        records=records
    )


# =====================================
# SECURITY
# =====================================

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
