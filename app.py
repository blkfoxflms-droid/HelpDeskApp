from flask import Flask, render_template, request, redirect
import sqlite3

app = Flask(__name__)


def get_db_connection():
    conn = sqlite3.connect("helpdesk.db")
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id INTEGER NOT NULL,
            note TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


create_tables()


@app.route("/")
def home():
    conn = get_db_connection()

    tickets = conn.execute(
        "SELECT * FROM tickets ORDER BY id DESC"
    ).fetchall()

    ticket_notes = {}

    for ticket in tickets:
        notes = conn.execute(
            """
            SELECT * FROM notes
            WHERE ticket_id = ?
            ORDER BY id DESC
            """,
            (ticket["id"],)
        ).fetchall()

        ticket_notes[ticket["id"]] = notes

    conn.close()

    return render_template(
        "index.html",
        tickets=tickets,
        ticket_notes=ticket_notes
    )


@app.route("/create-ticket", methods=["GET", "POST"])
def create_ticket():

    if request.method == "POST":

        title = request.form["title"]
        description = request.form["description"]
        priority = request.form["priority"]

        conn = get_db_connection()

        conn.execute(
            """
            INSERT INTO tickets
            (title, description, priority, status)
            VALUES (?, ?, ?, ?)
            """,
            (title, description, priority, "Open")
        )

        conn.commit()
        conn.close()

        return redirect("/")

    return render_template("create_ticket.html")


@app.route("/update-status/<int:ticket_id>", methods=["POST"])
def update_status(ticket_id):

    new_status = request.form["status"]

    conn = get_db_connection()

    conn.execute(
        "UPDATE tickets SET status = ? WHERE id = ?",
        (new_status, ticket_id)
    )

    conn.commit()
    conn.close()

    return redirect("/")


@app.route("/add-note/<int:ticket_id>", methods=["POST"])
def add_note(ticket_id):

    note = request.form["note"].strip()

    if note:

        conn = get_db_connection()

        conn.execute(
            """
            INSERT INTO notes
            (ticket_id, note)
            VALUES (?, ?)
            """,
            (ticket_id, note)
        )

        conn.commit()
        conn.close()

    return redirect("/")


@app.route("/delete-ticket/<int:ticket_id>", methods=["POST"])
def delete_ticket(ticket_id):

    conn = get_db_connection()

    conn.execute(
        "DELETE FROM notes WHERE ticket_id = ?",
        (ticket_id,)
    )

    conn.execute(
        "DELETE FROM tickets WHERE id = ?",
        (ticket_id,)
    )

    conn.commit()
    conn.close()

    return redirect("/")


if __name__ == "__main__":
    app.run(debug=True)