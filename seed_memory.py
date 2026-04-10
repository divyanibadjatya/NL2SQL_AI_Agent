import os
import sqlite3

# Prevent OpenBLAS / numpy from over-allocating threads
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

DB_PATH = "clinic.db"

def main() -> None:
    """
    Seed DemoAgentMemory to aid the LLM. It saves 'known good' question-SQL
    pairs directly to a SQLite table (agent_seed_pairs) which is loaded on startup.
    """
    pairs = [
        # Patients
        {"question": "How many patients do we have?", "sql": "SELECT COUNT(*) AS total_patients FROM patients"},
        {"question": "List all patients from Pune", "sql": "SELECT id, first_name, last_name, city FROM patients WHERE city = 'Pune' ORDER BY last_name, first_name"},
        {"question": "Show the number of patients by city", "sql": "SELECT city, COUNT(*) AS patient_count FROM patients GROUP BY city ORDER BY patient_count DESC"},
        {"question": "How many female patients are registered?", "sql": "SELECT COUNT(*) AS female_patients FROM patients WHERE gender = 'F'"},
        {"question": "Which city has the most patients?", "sql": "SELECT city, COUNT(*) AS patient_count FROM patients GROUP BY city ORDER BY patient_count DESC LIMIT 1"},
        # Doctors
        {"question": "List all doctors and their specializations", "sql": "SELECT name, specialization, department FROM doctors ORDER BY specialization, name"},
        {"question": "Which doctor has the most appointments?", "sql": "SELECT d.name, COUNT(*) AS appointment_count FROM appointments a JOIN doctors d ON d.id = a.doctor_id GROUP BY d.id, d.name ORDER BY appointment_count DESC LIMIT 1"},
        {"question": "Show appointments per doctor", "sql": "SELECT d.name, COUNT(*) AS appointment_count FROM appointments a JOIN doctors d ON d.id = a.doctor_id GROUP BY d.id, d.name ORDER BY appointment_count DESC"},
        # Appointments
        {"question": "Show appointments for last month", "sql": "SELECT a.id, a.appointment_date, a.status, p.first_name, p.last_name, d.name AS doctor_name FROM appointments a JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id WHERE date(a.appointment_date) >= date('now','start of month','-1 month') AND date(a.appointment_date) < date('now','start of month') ORDER BY a.appointment_date DESC"},
        {"question": "How many cancelled appointments last quarter?", "sql": "SELECT COUNT(*) AS cancelled_appointments FROM appointments WHERE status = 'Cancelled' AND date(appointment_date) >= date('now','-3 months')"},
        {"question": "What percentage of appointments are no-shows?", "sql": "SELECT ROUND(100.0 * SUM(CASE WHEN status = 'No-Show' THEN 1 ELSE 0 END) / COUNT(*), 2) AS no_show_percentage FROM appointments"},
        {"question": "Show monthly appointment count for the past 6 months", "sql": "SELECT strftime('%Y-%m', appointment_date) AS month, COUNT(*) AS appointment_count FROM appointments WHERE date(appointment_date) >= date('now','-6 months') GROUP BY month ORDER BY month"},
        {"question": "Show scheduled appointments", "sql": "SELECT id, patient_id, doctor_id, appointment_date FROM appointments WHERE status = 'Scheduled' ORDER BY appointment_date DESC"},
        {"question": "Show appointments for a specific doctor", "sql": "SELECT a.id, a.appointment_date, a.status, p.first_name, p.last_name FROM appointments a JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id WHERE d.name LIKE '%Dr.%' ORDER BY a.appointment_date DESC"},
        {"question": "Show appointments in the last 3 months", "sql": "SELECT id, appointment_date, status FROM appointments WHERE date(appointment_date) >= date('now','-3 months') ORDER BY appointment_date DESC"},
        # Treatments
        {"question": "Average treatment cost by specialization", "sql": "SELECT d.specialization, AVG(t.cost) AS avg_treatment_cost FROM treatments t JOIN appointments a ON a.id = t.appointment_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.specialization ORDER BY avg_treatment_cost DESC"},
        {"question": "Average appointment duration by doctor", "sql": "SELECT d.name AS doctor_name, AVG(t.duration_minutes) AS avg_duration_minutes FROM treatments t JOIN appointments a ON a.id = t.appointment_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.id, d.name ORDER BY avg_duration_minutes DESC"},
        # Financial
        {"question": "What is the total revenue?", "sql": "SELECT SUM(total_amount) AS total_revenue FROM invoices"},
        {"question": "What is the average invoice amount?", "sql": "SELECT AVG(total_amount) AS avg_invoice_amount FROM invoices"},
        {"question": "Show unpaid invoices", "sql": "SELECT id, patient_id, invoice_date, total_amount, paid_amount, status FROM invoices WHERE status IN ('Pending','Overdue') ORDER BY invoice_date DESC"},
        {"question": "Show overdue invoices", "sql": "SELECT id, patient_id, invoice_date, total_amount, paid_amount FROM invoices WHERE status = 'Overdue' ORDER BY invoice_date DESC"},
        {"question": "Show revenue by doctor", "sql": "SELECT d.name, SUM(i.total_amount) AS total_revenue FROM invoices i JOIN appointments a ON a.patient_id = i.patient_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.name ORDER BY total_revenue DESC"},
        {"question": "Top 5 patients by spending", "sql": "SELECT p.first_name, p.last_name, SUM(i.total_amount) AS total_spending FROM invoices i JOIN patients p ON p.id = i.patient_id GROUP BY p.id, p.first_name, p.last_name ORDER BY total_spending DESC LIMIT 5"},
        {"question": "Revenue trend by month", "sql": "SELECT strftime('%Y-%m', invoice_date) AS month, SUM(total_amount) AS total_revenue FROM invoices GROUP BY month ORDER BY month"},
        # Evaluations
        {"question": "List patients who visited more than 3 times", "sql": "SELECT p.id, p.first_name, p.last_name, COUNT(a.id) AS visit_count FROM appointments a JOIN patients p ON p.id = a.patient_id GROUP BY p.id, p.first_name, p.last_name HAVING COUNT(a.id) > 3 ORDER BY visit_count DESC"},
        {"question": "Show the busiest day of the week for appointments", "sql": "SELECT strftime('%w', appointment_date) AS weekday_num, COUNT(*) AS appointment_count FROM appointments GROUP BY weekday_num ORDER BY appointment_count DESC LIMIT 1"},
        {"question": "List patients with overdue invoices", "sql": "SELECT DISTINCT p.id, p.first_name, p.last_name, i.id AS invoice_id, i.total_amount, i.paid_amount, i.invoice_date FROM invoices i JOIN patients p ON p.id = i.patient_id WHERE i.status = 'Overdue' ORDER BY i.invoice_date DESC"},
        {"question": "Compare revenue between departments", "sql": "SELECT d.department, SUM(i.total_amount) AS total_revenue FROM invoices i JOIN appointments a ON a.patient_id = i.patient_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.department ORDER BY total_revenue DESC"},
        {"question": "Show patient registration trend by month", "sql": "SELECT strftime('%Y-%m', registered_date) AS month, COUNT(*) AS registrations FROM patients GROUP BY month ORDER BY month"},
    ]

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_seed_pairs (
                question TEXT PRIMARY KEY,
                sql TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """
        )
        conn.executemany(
            "INSERT OR REPLACE INTO agent_seed_pairs (question, sql) VALUES (?, ?)",
            [(p["question"], p["sql"]) for p in pairs],
        )
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM agent_seed_pairs").fetchone()[0]
    finally:
        conn.close()

    print(f"Seeded {len(pairs)} question-SQL pairs into {DB_PATH}. Total stored: {count}")

if __name__ == "__main__":
    main()
