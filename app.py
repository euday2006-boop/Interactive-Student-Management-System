import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Student Management System", page_icon="🎓", layout="wide")

DB = "students.db"


def conn():
    return sqlite3.connect(DB, check_same_thread=False)


def init_db():
    c = conn()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            course TEXT,
            year INTEGER,
            dob TEXT,
            address TEXT
        );
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            day TEXT NOT NULL,
            status TEXT NOT NULL,
            UNIQUE(student_id, day)
        );
        CREATE TABLE IF NOT EXISTS grades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            marks REAL NOT NULL,
            max_marks REAL NOT NULL DEFAULT 100
        );
        """
    )
    c.commit()
    c.close()


def q(sql, params=()):
    c = conn()
    df = pd.read_sql_query(sql, c, params=params)
    c.close()
    return df


def run(sql, params=()):
    c = conn()
    try:
        c.execute(sql, params)
        c.commit()
        return True, None
    except sqlite3.IntegrityError as e:
        return False, str(e)
    finally:
        c.close()


init_db()

st.sidebar.title("🎓 Student Management")
page = st.sidebar.radio(
    "Navigate",
    ["Dashboard", "Add Student", "View / Search", "Edit / Delete", "Attendance", "Grades"],
)

# ---------------------------------------------------------------- Dashboard
if page == "Dashboard":
    st.title("Dashboard")
    students = q("SELECT * FROM students")
    att = q("SELECT * FROM attendance")
    gr = q("SELECT * FROM grades")

    c1, c2, c3 = st.columns(3)
    c1.metric("Total students", len(students))
    c2.metric("Courses", students["course"].nunique() if len(students) else 0)
    if len(att):
        c3.metric("Overall attendance", f"{(att['status'] == 'Present').mean() * 100:.1f}%")
    else:
        c3.metric("Overall attendance", "–")

    if len(students):
        l, r = st.columns(2)
        with l:
            st.subheader("Students per course")
            st.bar_chart(students["course"].value_counts())
        with r:
            st.subheader("Students per year")
            st.bar_chart(students["year"].value_counts().sort_index())
    else:
        st.info("No students yet. Add one from the sidebar.")

    if len(gr):
        gr["pct"] = gr["marks"] / gr["max_marks"] * 100
        st.subheader("Average score by subject (%)")
        st.bar_chart(gr.groupby("subject")["pct"].mean())

# -------------------------------------------------------------- Add Student
elif page == "Add Student":
    st.title("Add Student")
    with st.form("add", clear_on_submit=True):
        a, b = st.columns(2)
        roll = a.text_input("Roll number *")
        name = b.text_input("Full name *")
        email = a.text_input("Email")
        phone = b.text_input("Phone")
        course = a.text_input("Course")
        year = b.number_input("Year", 1, 8, 1)
        dob = a.date_input("Date of birth", value=date(2005, 1, 1), min_value=date(1950, 1, 1))
        address = st.text_area("Address")
        if st.form_submit_button("Save student"):
            if not roll.strip() or not name.strip():
                st.error("Roll number and name are required.")
            else:
                ok, err = run(
                    "INSERT INTO students(roll_no,name,email,phone,course,year,dob,address) VALUES (?,?,?,?,?,?,?,?)",
                    (roll.strip(), name.strip(), email, phone, course, int(year), str(dob), address),
                )
                st.success("Student added.") if ok else st.error("Roll number already exists.")

# ----------------------------------------------------------- View / Search
elif page == "View / Search":
    st.title("Students")
    df = q("SELECT * FROM students ORDER BY roll_no")
    if df.empty:
        st.info("No students yet.")
    else:
        a, b, c = st.columns([2, 1, 1])
        term = a.text_input("Search by name, roll no or email")
        course = b.selectbox("Course", ["All"] + sorted(df["course"].dropna().unique().tolist()))
        year = c.selectbox("Year", ["All"] + sorted(df["year"].dropna().unique().tolist()))
        if term:
            t = term.lower()
            df = df[
                df["name"].str.lower().str.contains(t)
                | df["roll_no"].str.lower().str.contains(t)
                | df["email"].fillna("").str.lower().str.contains(t)
            ]
        if course != "All":
            df = df[df["course"] == course]
        if year != "All":
            df = df[df["year"] == year]
        st.dataframe(df.drop(columns=["id"]), use_container_width=True, hide_index=True)
        st.download_button("Download CSV", df.to_csv(index=False), "students.csv", "text/csv")

# ---------------------------------------------------------- Edit / Delete
elif page == "Edit / Delete":
    st.title("Edit / Delete Student")
    df = q("SELECT * FROM students ORDER BY roll_no")
    if df.empty:
        st.info("No students yet.")
    else:
        label = df["roll_no"] + " – " + df["name"]
        choice = st.selectbox("Select student", label)
        s = df[label == choice].iloc[0]
        with st.form("edit"):
            a, b = st.columns(2)
            name = a.text_input("Full name", s["name"])
            email = b.text_input("Email", s["email"] or "")
            phone = a.text_input("Phone", s["phone"] or "")
            course = b.text_input("Course", s["course"] or "")
            year = a.number_input("Year", 1, 8, int(s["year"] or 1))
            address = st.text_area("Address", s["address"] or "")
            if st.form_submit_button("Update"):
                run(
                    "UPDATE students SET name=?,email=?,phone=?,course=?,year=?,address=? WHERE id=?",
                    (name, email, phone, course, int(year), address, int(s["id"])),
                )
                st.success("Updated.")
                st.rerun()
        st.divider()
        confirm = st.checkbox("I want to delete this student and their records")
        if st.button("Delete student", type="primary", disabled=not confirm):
            for t, col in (("attendance", "student_id"), ("grades", "student_id"), ("students", "id")):
                run(f"DELETE FROM {t} WHERE {col}=?", (int(s["id"]),))
            st.success("Deleted.")
            st.rerun()

# -------------------------------------------------------------- Attendance
elif page == "Attendance":
    st.title("Attendance")
    df = q("SELECT id, roll_no, name FROM students ORDER BY roll_no")
    if df.empty:
        st.info("Add students first.")
    else:
        tab1, tab2 = st.tabs(["Mark", "Report"])
        with tab1:
            day = st.date_input("Date", value=date.today())
            existing = q("SELECT student_id, status FROM attendance WHERE day=?", (str(day),))
            prev = dict(zip(existing["student_id"], existing["status"]))
            df["Present"] = df["id"].map(lambda i: prev.get(i, "Present") == "Present")
            edited = st.data_editor(
                df[["id", "roll_no", "name", "Present"]],
                hide_index=True,
                disabled=["id", "roll_no", "name"],
                column_config={"id": None},
                use_container_width=True,
            )
            if st.button("Save attendance"):
                for _, r in edited.iterrows():
                    run(
                        "INSERT INTO attendance(student_id,day,status) VALUES (?,?,?) "
                        "ON CONFLICT(student_id,day) DO UPDATE SET status=excluded.status",
                        (int(r["id"]), str(day), "Present" if r["Present"] else "Absent"),
                    )
                st.success("Attendance saved.")
        with tab2:
            rep = q(
                """SELECT s.roll_no, s.name,
                          SUM(a.status='Present') AS present,
                          COUNT(a.id) AS total
                   FROM students s LEFT JOIN attendance a ON a.student_id=s.id
                   GROUP BY s.id ORDER BY s.roll_no"""
            )
            rep["attendance_%"] = (rep["present"] / rep["total"].replace(0, pd.NA) * 100).round(1)
            st.dataframe(rep, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------ Grades
elif page == "Grades":
    st.title("Grades")
    df = q("SELECT id, roll_no, name FROM students ORDER BY roll_no")
    if df.empty:
        st.info("Add students first.")
    else:
        tab1, tab2 = st.tabs(["Add marks", "Results"])
        with tab1:
            label = df["roll_no"] + " – " + df["name"]
            choice = st.selectbox("Student", label)
            sid = int(df[label == choice].iloc[0]["id"])
            with st.form("grade", clear_on_submit=True):
                a, b, c = st.columns(3)
                subject = a.text_input("Subject")
                marks = b.number_input("Marks", 0.0, 1000.0, 0.0)
                mx = c.number_input("Out of", 1.0, 1000.0, 100.0)
                if st.form_submit_button("Add"):
                    if not subject.strip():
                        st.error("Subject is required.")
                    elif marks > mx:
                        st.error("Marks cannot exceed maximum.")
                    else:
                        run(
                            "INSERT INTO grades(student_id,subject,marks,max_marks) VALUES (?,?,?,?)",
                            (sid, subject.strip(), marks, mx),
                        )
                        st.success("Added.")
            mine = q("SELECT id, subject, marks, max_marks FROM grades WHERE student_id=?", (sid,))
            if len(mine):
                mine["%"] = (mine["marks"] / mine["max_marks"] * 100).round(1)
                st.dataframe(mine.drop(columns=["id"]), use_container_width=True, hide_index=True)
                rid = st.selectbox("Remove an entry", mine["id"], format_func=lambda i: mine[mine.id == i].iloc[0]["subject"])
                if st.button("Remove selected"):
                    run("DELETE FROM grades WHERE id=?", (int(rid),))
                    st.rerun()
        with tab2:
            res = q(
                """SELECT s.roll_no, s.name,
                          ROUND(SUM(g.marks),1) AS total,
                          ROUND(SUM(g.max_marks),1) AS out_of,
                          ROUND(SUM(g.marks)*100.0/SUM(g.max_marks),1) AS percentage
                   FROM students s JOIN grades g ON g.student_id=s.id
                   GROUP BY s.id ORDER BY percentage DESC"""
            )
            st.dataframe(res, use_container_width=True, hide_index=True)
