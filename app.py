from flask import Flask, render_template, request, redirect, session
import os
import pyodbc
from functools import wraps


app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-only-secret-key")


def get_db_connection():
    server = os.environ.get("AZURE_SQL_SERVER")
    database = os.environ.get("AZURE_SQL_DATABASE")
    username = os.environ.get("AZURE_SQL_USERNAME")
    password = os.environ.get("AZURE_SQL_PASSWORD")

    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={username};"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )

    return pyodbc.connect(connection_string)


def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        IF NOT EXISTS (
            SELECT * FROM sys.tables
            WHERE name = 'tickets'
        )
        BEGIN
            CREATE TABLE tickets (
                id INT IDENTITY(1,1) PRIMARY KEY,
                title NVARCHAR(255) NOT NULL,
                description NVARCHAR(MAX) NOT NULL,
                priority NVARCHAR(50) NOT NULL,
                status NVARCHAR(50) NOT NULL
            )
        END
    """)

    cursor.execute("""
        IF NOT EXISTS (
            SELECT * FROM sys.tables
            WHERE name = 'notes'
        )
        BEGIN
            CREATE TABLE notes (
                id INT IDENTITY(1,1) PRIMARY KEY,
                ticket_id INT NOT NULL,
                note NVARCHAR(MAX) NOT NULL,
                created_at DATETIME2 DEFAULT GETDATE()
            )
        END
    """)

    conn.commit()
    conn.close()


create_tables()


def admin_required(route_function):
    @wraps(route_function)
    def wrapped_route(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect("/admin/login")

        return route_function(*args, **kwargs)

    return wrapped_route


@app.route("/")
def home():
    return render_template("index.html", page="landing")


@app.route("/customer")
def customer_portal():
    ticket = None
    lookup_message = None

    ticket_id = request.args.get("ticket_id", "").strip()

    if ticket_id:
        if ticket_id.isdigit():
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT id, title, description, priority, status
                FROM tickets
                WHERE id = ?
                """,
                int(ticket_id)
            )

            row = cursor.fetchone()
            conn.close()

            if row:
                ticket = {
                    "id": row.id,
                    "title": row.title,
                    "description": row.description,
                    "priority": row.priority,
                    "status": row.status
                }
            else:
                lookup_message = "No ticket was found with that ID."
        else:
            lookup_message = "Enter a valid numeric ticket ID."

    return render_template(
        "index.html",
        page="customer",
        ticket=ticket,
        lookup_message=lookup_message
    )


@app.route("/create-ticket", methods=["GET", "POST"])
def create_ticket():
    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]
        priority = request.form["priority"]

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO tickets
            (title, description, priority, status)
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?)
            """,
            title,
            description,
            priority,
            "Open"
        )

        row = cursor.fetchone()

        conn.commit()
        conn.close()

        if row:
            new_ticket_id = row[0]
            return redirect(f"/customer?ticket_id={new_ticket_id}")

        return redirect("/customer")

    return render_template("create_ticket.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("is_admin"):
        return redirect("/admin")

    error = None

    if request.method == "POST":
        entered_password = request.form.get("password", "")
        admin_password = os.environ.get("ADMIN_PASSWORD")

        if not admin_password:
            error = "ADMIN_PASSWORD has not been configured in Azure yet."
        elif entered_password == admin_password:
            session["is_admin"] = True
            return redirect("/admin")
        else:
            error = "Incorrect admin password."

    return render_template(
        "index.html",
        page="admin_login",
        error=error
    )


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect("/")


@app.route("/admin")
@admin_required
def admin_portal():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT id, title, description, priority, status
        FROM tickets
        ORDER BY id DESC
        """
    )

    rows = cursor.fetchall()

    tickets = []

    for row in rows:
        tickets.append({
            "id": row.id,
            "title": row.title,
            "description": row.description,
            "priority": row.priority,
            "status": row.status
        })

    ticket_notes = {}

    for ticket in tickets:
        cursor.execute(
            """
            SELECT id, ticket_id, note, created_at
            FROM notes
            WHERE ticket_id = ?
            ORDER BY id DESC
            """,
            ticket["id"]
        )

        note_rows = cursor.fetchall()

        notes = []

        for note in note_rows:
            notes.append({
                "id": note.id,
                "ticket_id": note.ticket_id,
                "note": note.note,
                "created_at": note.created_at
            })

        ticket_notes[ticket["id"]] = notes

    conn.close()

    return render_template(
        "index.html",
        page="admin",
        tickets=tickets,
        ticket_notes=ticket_notes
    )


@app.route("/update-status/<int:ticket_id>", methods=["POST"])
@admin_required
def update_status(ticket_id):
    new_status = request.form["status"]

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "UPDATE tickets SET status = ? WHERE id = ?",
        new_status,
        ticket_id
    )

    conn.commit()
    conn.close()

    return redirect("/admin")


@app.route("/add-note/<int:ticket_id>", methods=["POST"])
@admin_required
def add_note(ticket_id):
    note = request.form["note"].strip()

    if note:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO notes
            (ticket_id, note)
            VALUES (?, ?)
            """,
            ticket_id,
            note
        )

        conn.commit()
        conn.close()

    return redirect("/admin")


@app.route("/delete-ticket/<int:ticket_id>", methods=["POST"])
@admin_required
def delete_ticket(ticket_id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM notes WHERE ticket_id = ?",
        ticket_id
    )

    cursor.execute(
        "DELETE FROM tickets WHERE id = ?",
        ticket_id
    )

    conn.commit()
    conn.close()

    return redirect("/admin")


if __name__ == "__main__":
    app.run(debug=True)