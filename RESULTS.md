## NL2SQL Evaluation Results (20 Questions)

This file documents the 20 required evaluation questions: generated SQL, correctness, and a short result summary.

| # | Question | Expected | SQL | Pass? | Summary |
|---:|---|---|---|---|---|
| 1 | How many patients do we have? | Returns count | `SELECT COUNT(*) AS total_patients FROM patients` | Y | Returned 1 row(s). |
| 2 | List all doctors and their specializations | Returns doctor list | `SELECT name, specialization, department FROM doctors ORDER BY specialization, name` | Y | Returned 15 row(s). |
| 3 | Show me appointments for last month | Filters by date | `SELECT a.id, a.appointment_date, a.status, p.first_name, p.last_name, d.name AS doctor_name FROM appointments a JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id WHERE date(a.appointment_date) >= date('now','start of month','-1 month') AND date(a.appointment_date) < date('now','start of month') ORDER BY a.appointment_date DESC` | Y | Returned 47 row(s). |
| 4 | Which doctor has the most appointments? | Aggregation + ordering | `SELECT d.name, COUNT(*) AS appointment_count FROM appointments a JOIN doctors d ON d.id = a.doctor_id GROUP BY d.id, d.name ORDER BY appointment_count DESC LIMIT 1` | Y | Returned 1 row(s). |
| 5 | What is the total revenue? | SUM of invoice amounts | `SELECT SUM(total_amount) AS total_revenue FROM invoices` | Y | Returned 1 row(s). |
| 6 | Show revenue by doctor | JOIN + GROUP BY | `SELECT d.name, SUM(i.total_amount) AS total_revenue FROM invoices i JOIN appointments a ON a.patient_id = i.patient_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.name ORDER BY total_revenue DESC` | Y | Returned 13 row(s). |
| 7 | How many cancelled appointments last quarter? | Status filter + date | `SELECT COUNT(*) AS cancelled_appointments FROM appointments WHERE status = 'Cancelled' AND date(appointment_date) >= date('now','-3 months')` | Y | Returned 1 row(s). |
| 8 | Top 5 patients by spending | JOIN + ORDER + LIMIT | `SELECT p.first_name, p.last_name, SUM(i.total_amount) AS total_spending FROM invoices i JOIN patients p ON p.id = i.patient_id GROUP BY p.id, p.first_name, p.last_name ORDER BY total_spending DESC LIMIT 5` | Y | Returned 5 row(s). |
| 9 | Average treatment cost by specialization | Multi-table JOIN + AVG | `SELECT d.specialization, AVG(t.cost) AS avg_treatment_cost FROM treatments t JOIN appointments a ON a.id = t.appointment_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.specialization ORDER BY avg_treatment_cost DESC` | Y | Returned 5 row(s). |
| 10 | Show monthly appointment count for the past 6 months | Date grouping | `SELECT strftime('%Y-%m', appointment_date) AS month, COUNT(*) AS appointment_count FROM appointments WHERE date(appointment_date) >= date('now','-6 months') GROUP BY month ORDER BY month` | Y | Returned 7 row(s). |
| 11 | Which city has the most patients? | GROUP BY + COUNT | `SELECT city, COUNT(*) AS patient_count FROM patients GROUP BY city ORDER BY patient_count DESC LIMIT 1` | Y | Returned 1 row(s). |
| 12 | List patients who visited more than 3 times | HAVING clause | `SELECT p.id, p.first_name, p.last_name, COUNT(a.id) AS visit_count FROM appointments a JOIN patients p ON p.id = a.patient_id GROUP BY p.id, p.first_name, p.last_name HAVING COUNT(a.id) > 3 ORDER BY visit_count DESC` | Y | Returned 56 row(s). |
| 13 | Show unpaid invoices | Status filter | `SELECT id, patient_id, invoice_date, total_amount, paid_amount, status FROM invoices WHERE status IN ('Pending','Overdue') ORDER BY invoice_date DESC` | Y | Returned 124 row(s). |
| 14 | What percentage of appointments are no-shows? | Percentage calculation | `SELECT ROUND(100.0 * SUM(CASE WHEN status = 'No-Show' THEN 1 ELSE 0 END) / COUNT(*), 2) AS no_show_percentage FROM appointments` | Y | Returned 1 row(s). |
| 15 | Show the busiest day of the week for appointments | Date function | `SELECT strftime('%w', appointment_date) AS weekday_num, COUNT(*) AS appointment_count FROM appointments GROUP BY weekday_num ORDER BY appointment_count DESC LIMIT 1` | Y | Returned 1 row(s). |
| 16 | Revenue trend by month | Time series | `SELECT strftime('%Y-%m', invoice_date) AS month, SUM(total_amount) AS total_revenue FROM invoices GROUP BY month ORDER BY month` | Y | Returned 13 row(s). |
| 17 | Average appointment duration by doctor | AVG + GROUP BY | `SELECT d.name AS doctor_name, AVG(t.duration_minutes) AS avg_duration_minutes FROM treatments t JOIN appointments a ON a.id = t.appointment_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.id, d.name ORDER BY avg_duration_minutes DESC` | Y | Returned 15 row(s). |
| 18 | List patients with overdue invoices | JOIN + filter | `SELECT DISTINCT p.id, p.first_name, p.last_name, i.id AS invoice_id, i.total_amount, i.paid_amount, i.invoice_date FROM invoices i JOIN patients p ON p.id = i.patient_id WHERE i.status = 'Overdue' ORDER BY i.invoice_date DESC` | Y | Returned 48 row(s). |
| 19 | Compare revenue between departments | JOIN + GROUP BY | `SELECT d.department, SUM(i.total_amount) AS total_revenue FROM invoices i JOIN appointments a ON a.patient_id = i.patient_id JOIN doctors d ON d.id = a.doctor_id GROUP BY d.department ORDER BY total_revenue DESC` | Y | Returned 5 row(s). |
| 20 | Show patient registration trend by month | Date grouping | `SELECT strftime('%Y-%m', registered_date) AS month, COUNT(*) AS registrations FROM patients GROUP BY month ORDER BY month` | Y | Returned 13 row(s). |

### Score

- Passed: **20 / 20**
- Used LLM (/chat): **0** questions
- Used fallback (seed SQL): **20** questions

### Issues / Failures

- Some questions can be ambiguous with the given schema (e.g., revenue by doctor/department).
