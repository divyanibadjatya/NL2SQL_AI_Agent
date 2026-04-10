import random
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path


DB_PATH = Path(__file__).with_name("clinic.db")


def _random_date(start: date, end: date) -> date:
    # Pick a random date between start and end (used to spread data over last 12 months).
    delta_days = (end - start).days
    return start + timedelta(days=random.randint(0, max(delta_days, 0)))


def _random_datetime(start: datetime, end: datetime) -> datetime:
    # Pick a random datetime between start and end (appointments need time-of-day).
    delta_seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, max(delta_seconds, 0)))


def _maybe_null(value: str | None, null_prob: float) -> str | None:
    # Make optional fields realistic by randomly setting some to NULL.
    if value is None:
        return None
    return None if random.random() < null_prob else value


def create_schema(conn: sqlite3.Connection) -> None:
    # Enable FK checks so bad IDs cannot be inserted.
    conn.execute("PRAGMA foreign_keys = ON;")

    conn.executescript(
        """
        -- Drop first so the script is re-runnable in interviews/demos.
        DROP TABLE IF EXISTS treatments;
        DROP TABLE IF EXISTS appointments;
        DROP TABLE IF EXISTS invoices;
        DROP TABLE IF EXISTS patients;
        DROP TABLE IF EXISTS doctors;

        CREATE TABLE patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            date_of_birth DATE,
            gender TEXT,
            city TEXT,
            registered_date DATE
        );

        CREATE TABLE doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialization TEXT,
            department TEXT,
            phone TEXT
        );

        CREATE TABLE appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER,
            doctor_id INTEGER,
            appointment_date DATETIME,
            status TEXT,
            notes TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(id),
            FOREIGN KEY (doctor_id) REFERENCES doctors(id)
        );

        CREATE TABLE treatments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_id INTEGER,
            treatment_name TEXT,
            cost REAL,
            duration_minutes INTEGER,
            FOREIGN KEY (appointment_id) REFERENCES appointments(id)
        );

        CREATE TABLE invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER,
            invoice_date DATE,
            total_amount REAL,
            paid_amount REAL,
            status TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(id)
        );

        -- Indexes keep common analytics queries fast (by date / doctor / patient / city).
        CREATE INDEX idx_patients_city ON patients(city);
        CREATE INDEX idx_appointments_patient ON appointments(patient_id);
        CREATE INDEX idx_appointments_doctor ON appointments(doctor_id);
        CREATE INDEX idx_appointments_date ON appointments(appointment_date);
        CREATE INDEX idx_invoices_patient ON invoices(patient_id);
        CREATE INDEX idx_invoices_date ON invoices(invoice_date);
        """
    )
    conn.commit()


@dataclass(frozen=True)
class DoctorSeed:
    name: str
    specialization: str
    department: str
    phone: str | None


def insert_dummy_data(conn: sqlite3.Connection) -> dict[str, int]:
    # Fixed seed = same dataset every time (easy to debug + consistent interview demo).
    random.seed(42)

    cities = [
        "Pune",
        "Mumbai",
        "Delhi",
        "Bengaluru",
        "Hyderabad",
        "Chennai",
        "Kolkata",
        "Ahmedabad",
        "Jaipur",
    ]

    first_names = [
        "Aarav",
        "Aanya",
        "Vihaan",
        "Isha",
        "Kabir",
        "Meera",
        "Arjun",
        "Diya",
        "Rohan",
        "Saanvi",
        "Aditya",
        "Ananya",
        "Ishaan",
        "Kavya",
        "Neha",
        "Rahul",
        "Sneha",
        "Kiran",
        "Nikhil",
        "Priya",
    ]
    last_names = [
        "Sharma",
        "Patel",
        "Iyer",
        "Singh",
        "Khan",
        "Gupta",
        "Nair",
        "Reddy",
        "Mehta",
        "Verma",
        "Das",
        "Joshi",
        "Kulkarni",
        "Chopra",
        "Bose",
    ]

    specializations = [
        ("Dermatology", "Skin"),
        ("Cardiology", "Heart"),
        ("Orthopedics", "Bone"),
        ("General", "General Medicine"),
        ("Pediatrics", "Children"),
    ]

    doctor_first = ["Dr. Anil", "Dr. Priya", "Dr. Suresh", "Dr. Kavita", "Dr. Rakesh", "Dr. Meena"]
    doctor_last = ["Shah", "Bhat", "Kapoor", "Menon", "Chatterjee", "Rao", "Malhotra", "Gandhi"]

    # Doctors: 15 across 5 specializations
    doctors: list[DoctorSeed] = []
    for i in range(15):
        spec, dept = specializations[i % len(specializations)]
        name = f"{random.choice(doctor_first)} {random.choice(doctor_last)}"
        # Phone is optional -> some NULLs.
        phone = _maybe_null(f"+91-9{random.randint(100000000, 999999999)}", null_prob=0.15)
        doctors.append(DoctorSeed(name=name, specialization=spec, department=dept, phone=phone))

    conn.executemany(
        "INSERT INTO doctors (name, specialization, department, phone) VALUES (?, ?, ?, ?)",
        [(d.name, d.specialization, d.department, d.phone) for d in doctors],
    )

    # Patients: 200 with some NULL email/phone
    today = date.today()
    # Spread registrations + activity across last 12 months (assignment requirement).
    start_12m = today - timedelta(days=365)

    patients_rows: list[tuple] = []
    for i in range(200):
        fn = random.choice(first_names)
        ln = random.choice(last_names)
        gender = random.choice(["M", "F"])
        city = random.choice(cities)

        dob = _random_date(date(1950, 1, 1), date(2015, 12, 31))
        registered = _random_date(start_12m, today)

        base_email = f"{fn.lower()}.{ln.lower()}{random.randint(1, 999)}@example.com"
        email = _maybe_null(base_email, null_prob=0.25)
        phone = _maybe_null(f"+91-9{random.randint(100000000, 999999999)}", null_prob=0.18)

        patients_rows.append((fn, ln, email, phone, dob.isoformat(), gender, city, registered.isoformat()))

    conn.executemany(
        """
        INSERT INTO patients
            (first_name, last_name, email, phone, date_of_birth, gender, city, registered_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        patients_rows,
    )

    # Skew makes the data realistic:
    # - some patients are repeat visitors
    # - some come only once
    patient_ids = [row[0] for row in conn.execute("SELECT id FROM patients").fetchall()]
    doctor_ids = [row[0] for row in conn.execute("SELECT id FROM doctors").fetchall()]

    heavy_patients = random.sample(patient_ids, k=25)
    medium_patients = random.sample([pid for pid in patient_ids if pid not in heavy_patients], k=60)

    # Appointments: 500 over last 12 months
    now_dt = datetime.now().replace(microsecond=0)
    start_dt = now_dt - timedelta(days=365)

    statuses = ["Scheduled", "Completed", "Cancelled", "No-Show"]
    # Weighted so most appointments are Completed (common in real clinics).
    status_weights = [0.22, 0.58, 0.12, 0.08]

    appointment_rows: list[tuple] = []
    for _ in range(500):
        r = random.random()
        if r < 0.25:
            patient_id = random.choice(heavy_patients)
        elif r < 0.65:
            patient_id = random.choice(medium_patients)
        else:
            patient_id = random.choice(patient_ids)

        # Some doctors are busier than others (clinic reality).
        doctor_id = random.choices(doctor_ids, weights=[5 if d in doctor_ids[:5] else 2 for d in doctor_ids], k=1)[0]

        appt_dt = _random_datetime(start_dt, now_dt)
        status = random.choices(statuses, weights=status_weights, k=1)[0]
        notes = _maybe_null(
            random.choice(
                [
                    "Follow-up advised",
                    "Patient reported mild pain",
                    "Prescribed medication",
                    "Routine checkup",
                    "Needs lab tests",
                    "Referred to specialist",
                ]
            ),
            null_prob=0.55,
        )
        appointment_rows.append((patient_id, doctor_id, appt_dt.isoformat(sep=" "), status, notes))

    conn.executemany(
        """
        INSERT INTO appointments
            (patient_id, doctor_id, appointment_date, status, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        appointment_rows,
    )

    # Treatments only happen when an appointment is completed.
    # Requirement: we need 350 treatments, so we may attach multiple treatments
    # to the same completed appointment if needed.
    completed_appt_ids = [
        row[0]
        for row in conn.execute("SELECT id FROM appointments WHERE status='Completed'").fetchall()
    ]
    if not completed_appt_ids:
        raise RuntimeError("No completed appointments found; cannot generate treatments.")

    treatment_names = [
        "Consultation",
        "X-Ray",
        "ECG",
        "Blood Test",
        "Physiotherapy Session",
        "Skin Biopsy",
        "Vaccination",
        "MRI Scan",
        "Cast Application",
        "Ultrasound",
    ]

    treatment_rows: list[tuple] = []
    # Generate exactly 350 treatments (with replacement across completed appointments).
    for _ in range(350):
        appt_id = random.choice(completed_appt_ids)
        name = random.choice(treatment_names)
        # Realistic cost range requested in assignment.
        cost = round(random.uniform(50, 5000), 2)
        duration = random.randint(10, 180)
        treatment_rows.append((appt_id, name, cost, duration))

    conn.executemany(
        """
        INSERT INTO treatments
            (appointment_id, treatment_name, cost, duration_minutes)
        VALUES (?, ?, ?, ?)
        """,
        treatment_rows,
    )

    # Invoices: 300 with mix of statuses
    invoice_statuses = ["Paid", "Pending", "Overdue"]
    # Most invoices are paid, some pending/overdue.
    invoice_weights = [0.62, 0.25, 0.13]

    invoice_rows: list[tuple] = []
    for _ in range(300):
        patient_id = random.choice(patient_ids)
        inv_date = _random_date(start_12m, today)

        total = round(random.uniform(80, 12000), 2)
        status = random.choices(invoice_statuses, weights=invoice_weights, k=1)[0]

        if status == "Paid":
            paid = total
        elif status == "Pending":
            paid = round(total * random.uniform(0.0, 0.6), 2)
        else:  # Overdue
            paid = round(total * random.uniform(0.0, 0.3), 2)

        invoice_rows.append((patient_id, inv_date.isoformat(), total, paid, status))

    conn.executemany(
        """
        INSERT INTO invoices
            (patient_id, invoice_date, total_amount, paid_amount, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        invoice_rows,
    )

    conn.commit()

    return {
        "patients": len(patients_rows),
        "doctors": len(doctors),
        "appointments": len(appointment_rows),
        "treatments": len(treatment_rows),
        "invoices": len(invoice_rows),
    }


def main() -> None:
    # Recreate the DB file each run (consistent demo + no leftover state).
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH.as_posix())
    try:
        create_schema(conn)
        counts = insert_dummy_data(conn)
    finally:
        conn.close()

    print(
        "Created {patients} patients, {doctors} doctors, {appointments} appointments, {treatments} treatments, {invoices} invoices.".format(
            **counts
        )
    )
    print(f"Database written to: {DB_PATH}")


if __name__ == "__main__":
    main()

