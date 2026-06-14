from flask import Flask, render_template, request, redirect, url_for, session, flash, g, send_from_directory, make_response
import sqlite3, hashlib, os
from datetime import datetime
from werkzeug.utils import secure_filename
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

app = Flask(__name__)
app.secret_key = 'iuiu_lsp_2024_secret_key'
DATABASE = 'iuiu_lsp.db'
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

AUDIO_EXTENSIONS = {'mp3', 'wav', 'ogg', 'm4a', 'aac'}
FILE_EXTENSIONS  = {'pdf', 'doc', 'docx', 'txt', 'ppt', 'pptx', 'odt'}

def allowed_audio(f): return '.' in f and f.rsplit('.',1)[1].lower() in AUDIO_EXTENSIONS
def allowed_file(f):  return '.' in f and f.rsplit('.',1)[1].lower() in FILE_EXTENSIONS

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None: db.close()

def hash_password(p): return hashlib.sha256(p.encode()).hexdigest()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('lecturer','student')),
                student_id TEXT,
                email TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                lecturer_id INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (lecturer_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                lecturer_id INTEGER,
                course_id INTEGER,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (lecturer_id) REFERENCES users(id),
                FOREIGN KEY (course_id) REFERENCES courses(id)
            );
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                due_date TEXT NOT NULL,
                course_id INTEGER,
                lecturer_id INTEGER,
                max_marks INTEGER DEFAULT 100,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (course_id) REFERENCES courses(id),
                FOREIGN KEY (lecturer_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                assignment_id INTEGER,
                marks INTEGER,
                feedback TEXT,
                graded_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (assignment_id) REFERENCES assignments(id),
                UNIQUE(student_id, assignment_id)
            );
            CREATE TABLE IF NOT EXISTS lectures (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                course_id INTEGER,
                lecturer_id INTEGER,
                audio_filename TEXT,
                audio_original TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (course_id) REFERENCES courses(id),
                FOREIGN KEY (lecturer_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                course_id INTEGER,
                lecturer_id INTEGER,
                file_filename TEXT,
                file_original TEXT,
                file_type TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (course_id) REFERENCES courses(id),
                FOREIGN KEY (lecturer_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                file_filename TEXT,
                file_original TEXT,
                file_type TEXT,
                note TEXT,
                submitted_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (assignment_id) REFERENCES assignments(id),
                FOREIGN KEY (student_id) REFERENCES users(id),
                UNIQUE(assignment_id, student_id)
            );
            CREATE TABLE IF NOT EXISTS followup_audio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lecture_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                audio_filename TEXT NOT NULL,
                audio_original TEXT NOT NULL,
                question TEXT,
                submitted_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (lecture_id) REFERENCES lectures(id),
                FOREIGN KEY (student_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                enrolled_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (course_id) REFERENCES courses(id),
                UNIQUE(student_id, course_id)
            );
        ''')

        # Only seed if no users exist yet
        if not db.execute("SELECT id FROM users LIMIT 1").fetchone():
            # --- Lecturers ---
            lecturers = [
                ('Mr. John Ssemakula',   'john.ssemakula',  'pass1234', 'john@iuiu.ac.ug'),
                ('Ms. Grace Namukasa',   'grace.namukasa',  'pass1234', 'grace@iuiu.ac.ug'),
                ('Dr. Hassan Mubiru',    'hassan.mubiru',   'pass1234', 'hassan@iuiu.ac.ug'),
            ]
            for l in lecturers:
                db.execute("INSERT INTO users (name,username,password,role,email) VALUES (?,?,?,?,?)",
                    (l[0], l[1], hash_password(l[2]), 'lecturer', l[3]))

            ids = {r['username']: r['id'] for r in db.execute("SELECT id,username FROM users WHERE role='lecturer'").fetchall()}

            # --- Courses (3 courses, one per lecturer) ---
            db.execute("INSERT INTO courses (code,name,description,lecturer_id) VALUES (?,?,?,?)",
                ('ICT101','Introduction to ICT','Fundamentals of computers, networks and digital literacy', ids['john.ssemakula']))
            db.execute("INSERT INTO courses (code,name,description,lecturer_id) VALUES (?,?,?,?)",
                ('BUS201','Business Communication','Professional writing, presentations and workplace communication', ids['grace.namukasa']))
            db.execute("INSERT INTO courses (code,name,description,lecturer_id) VALUES (?,?,?,?)",
                ('MTH101','Mathematics for Computing','Logic, sets, number systems and basic discrete mathematics', ids['hassan.mubiru']))

            course_ids = {r['code']: r['id'] for r in db.execute("SELECT id,code FROM courses").fetchall()}

            # --- Students ---
            students = [
                ('Aisha Nakato',      'S2024001', 'aisha.nakato'),
                ('Maryam Nabirye',    'S2024002', 'maryam.nabirye'),
                ('Fatuma Nalwoga',    'S2024003', 'fatuma.nalwoga'),
                ('Khadijah Namukasa', 'S2024004', 'khadijah.namukasa'),
                ('Zainab Nankinga',   'S2024005', 'zainab.nankinga'),
                ('Halima Nagawa',     'S2024006', 'halima.nagawa'),
            ]
            for s in students:
                db.execute("INSERT INTO users (name,student_id,username,password,role,email) VALUES (?,?,?,?,?,?)",
                    (s[0], s[1], s[2], hash_password('password123'), 'student', f"{s[2]}@iuiu.ac.ug"))

            # --- Sample announcements ---
            db.execute("INSERT INTO announcements (title,content,lecturer_id,course_id) VALUES (?,?,?,?)",
                ('Welcome to ICT101!',
                 'Welcome to Introduction to ICT. Please ensure you have a notebook and access to a computer for practical sessions. Our first lecture is on Monday.',
                 ids['john.ssemakula'], course_ids['ICT101']))
            db.execute("INSERT INTO announcements (title,content,lecturer_id,course_id) VALUES (?,?,?,?)",
                ('Welcome to Business Communication',
                 'Hello everyone! Please get a copy of the course outline from the portal. We will cover report writing, email etiquette and presentation skills this semester.',
                 ids['grace.namukasa'], course_ids['BUS201']))

            # --- Sample assignments ---
            db.execute("INSERT INTO assignments (title,description,due_date,course_id,lecturer_id,max_marks) VALUES (?,?,?,?,?,?)",
                ('ICT Lab 1 — Computer Parts','Identify and label all the major internal and external parts of a desktop computer.',
                 '2025-10-10', course_ids['ICT101'], ids['john.ssemakula'], 20))
            db.execute("INSERT INTO assignments (title,description,due_date,course_id,lecturer_id,max_marks) VALUES (?,?,?,?,?,?)",
                ('Business Email Exercise','Write a formal email to a client apologising for a delayed delivery. Apply all rules of professional email writing.',
                 '2025-10-15', course_ids['BUS201'], ids['grace.namukasa'], 30))
            db.execute("INSERT INTO assignments (title,description,due_date,course_id,lecturer_id,max_marks) VALUES (?,?,?,?,?,?)",
                ('Number Systems Quiz','Convert the following numbers between binary, octal, decimal and hexadecimal. Show all working.',
                 '2025-10-20', course_ids['MTH101'], ids['hassan.mubiru'], 25))

            # --- Enroll all seed students in all courses ---
            all_student_ids = [r['id'] for r in db.execute("SELECT id FROM users WHERE role='student'").fetchall()]
            all_course_ids  = [r['id'] for r in db.execute("SELECT id FROM courses").fetchall()]
            for s_id in all_student_ids:
                for c_id in all_course_ids:
                    db.execute("INSERT OR IGNORE INTO enrollments (student_id, course_id) VALUES (?,?)", (s_id, c_id))

        db.commit()

# ── AUTH ──────────────────────────────────────────────────────────────────────
@app.route('/')
def index(): return redirect(url_for('login'))

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = hash_password(request.form['password'])
        user = get_db().execute("SELECT * FROM users WHERE username=? AND password=?", (username,password)).fetchone()
        if user:
            session.update({'user_id':user['id'],'username':user['username'],'name':user['name'],'role':user['role']})
            flash(f"Welcome back, {user['name']}!", 'success')
            return redirect(url_for('lecturer_dashboard' if user['role']=='lecturer' else 'student_dashboard'))
        flash('Incorrect username or password. Please try again.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('login'))

@app.route('/signup', methods=['GET','POST'])
def signup():
    db = get_db()
    courses = db.execute("SELECT c.*,u.name as lecturer_name FROM courses c JOIN users u ON c.lecturer_id=u.id ORDER BY c.code").fetchall()
    if request.method == 'POST':
        name       = request.form['name'].strip()
        username   = request.form['username'].strip().lower()
        password   = request.form['password']
        confirm    = request.form['confirm_password']
        email      = request.form.get('email','').strip()
        course_ids = request.form.getlist('course_ids')

        # Validation
        if not name or not username or not password:
            flash('Please fill in all required fields.', 'error')
            return render_template('signup.html', courses=courses)
        if password != confirm:
            flash('Passwords do not match.', 'error')
            return render_template('signup.html', courses=courses)
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return render_template('signup.html', courses=courses)
        if not course_ids:
            flash('Please select at least one course.', 'error')
            return render_template('signup.html', courses=courses)
        if db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
            flash('That username is already taken. Please choose another.', 'error')
            return render_template('signup.html', courses=courses)

        # Auto-generate student ID
        last = db.execute("SELECT student_id FROM users WHERE role='student' AND student_id IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
        if last and last['student_id']:
            try:   next_num = int(last['student_id'][1:]) + 1
            except: next_num = 1
        else:
            next_num = 1
        student_id = f"S{next_num:07d}"

        db.execute(
            "INSERT INTO users (name, username, password, role, student_id, email) VALUES (?,?,?,?,?,?)",
            (name, username, hash_password(password), 'student', student_id, email)
        )
        new_id = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()['id']

        for c_id in course_ids:
            db.execute("INSERT OR IGNORE INTO enrollments (student_id, course_id) VALUES (?,?)", (new_id, int(c_id)))

        db.commit()
        flash(f'Account created! Your student ID is {student_id}. You can now sign in.', 'success')
        return redirect(url_for('login'))

    return render_template('signup.html', courses=courses)

# ── LECTURER ──────────────────────────────────────────────────────────────────
@app.route('/lecturer/dashboard')
def lecturer_dashboard():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    courses   = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    s_count   = db.execute("SELECT COUNT(*) as c FROM users WHERE role='student'").fetchone()['c']
    lectures  = db.execute("SELECT l.*,c.name as course_name FROM lectures l JOIN courses c ON l.course_id=c.id WHERE l.lecturer_id=? ORDER BY l.created_at DESC LIMIT 5",(lid,)).fetchall()
    materials = db.execute("SELECT m.*,c.name as course_name FROM materials m JOIN courses c ON m.course_id=c.id WHERE m.lecturer_id=? ORDER BY m.created_at DESC LIMIT 5",(lid,)).fetchall()
    announcements = db.execute("SELECT a.*,c.name as course_name FROM announcements a JOIN courses c ON a.course_id=c.id WHERE a.lecturer_id=? ORDER BY a.created_at DESC LIMIT 5",(lid,)).fetchall()
    assignments   = db.execute("SELECT a.*,c.name as course_name FROM assignments a JOIN courses c ON a.course_id=c.id WHERE a.lecturer_id=? ORDER BY a.due_date ASC",(lid,)).fetchall()
    return render_template('lecturer_dashboard.html', courses=courses, student_count=s_count,
        lectures=lectures, materials=materials, announcements=announcements, assignments=assignments)

@app.route('/lecturer/students')
def lecturer_students():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    students = db.execute(
        "SELECT DISTINCT u.*, GROUP_CONCAT(c.name, ', ') as enrolled_courses"
        " FROM users u"
        " JOIN enrollments e ON u.id=e.student_id"
        " JOIN courses c ON e.course_id=c.id"
        " WHERE c.lecturer_id=? AND u.role='student'"
        " GROUP BY u.id ORDER BY u.name", (lid,)
    ).fetchall()
    courses = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    return render_template('lecturer_students.html', students=students, courses=courses)

@app.route('/lecturer/announce', methods=['GET','POST'])
def lecturer_announce():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    courses = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    if request.method == 'POST':
        db.execute("INSERT INTO announcements (title,content,lecturer_id,course_id) VALUES (?,?,?,?)",
            (request.form['title'], request.form['content'], lid, request.form['course_id']))
        db.commit(); flash('Announcement posted successfully!','success')
        return redirect(url_for('lecturer_dashboard'))
    return render_template('lecturer_announce.html', courses=courses)

@app.route('/lecturer/assignments', methods=['GET','POST'])
def lecturer_assignments():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    courses = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    if request.method == 'POST':
        db.execute("INSERT INTO assignments (title,description,due_date,course_id,lecturer_id,max_marks) VALUES (?,?,?,?,?,?)",
            (request.form['title'],request.form['description'],request.form['due_date'],
             request.form['course_id'],lid,request.form['max_marks']))
        db.commit(); flash('Assignment created!','success')
        return redirect(url_for('lecturer_assignments'))
    assignments = db.execute("SELECT a.*,c.name as course_name FROM assignments a JOIN courses c ON a.course_id=c.id WHERE a.lecturer_id=? ORDER BY a.due_date ASC",(lid,)).fetchall()
    return render_template('lecturer_assignments.html', courses=courses, assignments=assignments)

@app.route('/lecturer/grade/<int:assignment_id>', methods=['GET','POST'])
def lecturer_grade(assignment_id):
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db()
    assignment = db.execute("SELECT a.*,c.name as course_name FROM assignments a JOIN courses c ON a.course_id=c.id WHERE a.id=?",(assignment_id,)).fetchone()
    students   = db.execute("SELECT u.*,g.marks,g.feedback FROM users u LEFT JOIN grades g ON u.id=g.student_id AND g.assignment_id=? WHERE u.role='student' ORDER BY u.name",(assignment_id,)).fetchall()
    if request.method == 'POST':
        for s in students:
            mk = f"marks_{s['id']}"
            if mk in request.form and request.form[mk]:
                db.execute("INSERT INTO grades (student_id,assignment_id,marks,feedback) VALUES (?,?,?,?) ON CONFLICT(student_id,assignment_id) DO UPDATE SET marks=excluded.marks,feedback=excluded.feedback,graded_at=datetime('now')",
                    (s['id'],assignment_id,int(request.form[mk]),request.form.get(f"feedback_{s['id']}",'') ))
        db.commit(); flash('Grades saved!','success')
        return redirect(url_for('lecturer_grade', assignment_id=assignment_id))
    return render_template('lecturer_grade.html', assignment=assignment, students=students)

# ── LECTURES (audio) ──────────────────────────────────────────────────────────
@app.route('/lecturer/lectures', methods=['GET','POST'])
def lecturer_lectures():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    courses = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    if request.method == 'POST':
        title       = request.form['title'].strip()
        description = request.form.get('description','').strip()
        course_id   = request.form['course_id']
        file        = request.files.get('audio_file')
        audio_filename = audio_original = None
        if file and file.filename:
            if allowed_audio(file.filename):
                audio_original = file.filename
                ext  = file.filename.rsplit('.',1)[1].lower()
                safe = secure_filename(f"lec_{lid}_{int(datetime.now().timestamp())}.{ext}")
                file.save(os.path.join(UPLOAD_FOLDER, safe))
                audio_filename = safe
            else:
                flash('Invalid audio format. Please use MP3, WAV, OGG, M4A or AAC.','error')
                lectures = db.execute("SELECT l.*,c.name as course_name FROM lectures l JOIN courses c ON l.course_id=c.id WHERE l.lecturer_id=? ORDER BY l.created_at DESC",(lid,)).fetchall()
                return render_template('lecturer_lectures.html', courses=courses, lectures=lectures)
        db.execute("INSERT INTO lectures (title,description,course_id,lecturer_id,audio_filename,audio_original) VALUES (?,?,?,?,?,?)",
            (title,description,course_id,lid,audio_filename,audio_original))
        db.commit(); flash('Lecture uploaded successfully!','success')
        return redirect(url_for('lecturer_lectures'))
    lectures = db.execute("SELECT l.*,c.name as course_name FROM lectures l JOIN courses c ON l.course_id=c.id WHERE l.lecturer_id=? ORDER BY l.created_at DESC",(lid,)).fetchall()
    return render_template('lecturer_lectures.html', courses=courses, lectures=lectures)

@app.route('/lecturer/lectures/delete/<int:lid_>', methods=['POST'])
def delete_lecture(lid_):
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    row = db.execute("SELECT * FROM lectures WHERE id=? AND lecturer_id=?",(lid_,lid)).fetchone()
    if row:
        if row['audio_filename']:
            p = os.path.join(UPLOAD_FOLDER, row['audio_filename'])
            if os.path.exists(p): os.remove(p)
        db.execute("DELETE FROM lectures WHERE id=?", (lid_,))
        db.commit(); flash('Lecture deleted.','info')
    return redirect(url_for('lecturer_lectures'))

# ── MATERIALS (files) ─────────────────────────────────────────────────────────
@app.route('/lecturer/materials', methods=['GET','POST'])
def lecturer_materials():
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    courses = db.execute("SELECT * FROM courses WHERE lecturer_id=?", (lid,)).fetchall()
    if request.method == 'POST':
        title       = request.form['title'].strip()
        description = request.form.get('description','').strip()
        course_id   = request.form['course_id']
        file        = request.files.get('material_file')
        file_filename = file_original = file_type = None
        if file and file.filename:
            if allowed_file(file.filename):
                file_original = file.filename
                ext  = file.filename.rsplit('.',1)[1].lower()
                file_type = ext
                safe = secure_filename(f"mat_{lid}_{int(datetime.now().timestamp())}.{ext}")
                file.save(os.path.join(UPLOAD_FOLDER, safe))
                file_filename = safe
            else:
                flash('Invalid file type. Use PDF, DOC, DOCX, TXT, PPT, PPTX or ODT.','error')
                materials = db.execute("SELECT m.*,c.name as course_name FROM materials m JOIN courses c ON m.course_id=c.id WHERE m.lecturer_id=? ORDER BY m.created_at DESC",(lid,)).fetchall()
                return render_template('lecturer_materials.html', courses=courses, materials=materials)
        db.execute("INSERT INTO materials (title,description,course_id,lecturer_id,file_filename,file_original,file_type) VALUES (?,?,?,?,?,?,?)",
            (title,description,course_id,lid,file_filename,file_original,file_type))
        db.commit(); flash('Material uploaded successfully!','success')
        return redirect(url_for('lecturer_materials'))
    materials = db.execute("SELECT m.*,c.name as course_name FROM materials m JOIN courses c ON m.course_id=c.id WHERE m.lecturer_id=? ORDER BY m.created_at DESC",(lid,)).fetchall()
    return render_template('lecturer_materials.html', courses=courses, materials=materials)

@app.route('/lecturer/materials/delete/<int:mid>', methods=['POST'])
def delete_material(mid):
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db(); lid = session['user_id']
    row = db.execute("SELECT * FROM materials WHERE id=? AND lecturer_id=?",(mid,lid)).fetchone()
    if row:
        if row['file_filename']:
            p = os.path.join(UPLOAD_FOLDER, row['file_filename'])
            if os.path.exists(p): os.remove(p)
        db.execute("DELETE FROM materials WHERE id=?", (mid,))
        db.commit(); flash('Material deleted.','info')
    return redirect(url_for('lecturer_materials'))

# ── FILE SERVING ──────────────────────────────────────────────────────────────
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    if not session.get('role'): return redirect(url_for('login'))
    return send_from_directory(UPLOAD_FOLDER, filename)

# ── STUDENT ───────────────────────────────────────────────────────────────────
@app.route('/student/dashboard')
def student_dashboard():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    courses       = db.execute("SELECT c.*,u.name as lecturer_name FROM courses c JOIN enrollments e ON c.id=e.course_id JOIN users u ON c.lecturer_id=u.id WHERE e.student_id=?", (sid,)).fetchall()
    course_id_list = [c['id'] for c in courses]
    placeholders   = ','.join('?' * len(course_id_list)) if course_id_list else '0'
    announcements = db.execute(f"SELECT a.*,c.name as course_name,u.name as lecturer_name FROM announcements a JOIN courses c ON a.course_id=c.id JOIN users u ON a.lecturer_id=u.id WHERE a.course_id IN ({placeholders}) ORDER BY a.created_at DESC LIMIT 6", course_id_list).fetchall()
    assignments   = db.execute(f"SELECT a.*,c.name as course_name FROM assignments a JOIN courses c ON a.course_id=c.id WHERE a.course_id IN ({placeholders}) ORDER BY a.due_date ASC", course_id_list).fetchall()
    return render_template('student_dashboard.html', courses=courses, announcements=announcements, assignments=assignments)

@app.route('/student/grades')
def student_grades():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    grades = db.execute("SELECT g.*,a.title,a.max_marks,a.due_date,c.name as course_name FROM grades g JOIN assignments a ON g.assignment_id=a.id JOIN courses c ON a.course_id=c.id WHERE g.student_id=? ORDER BY g.graded_at DESC",(sid,)).fetchall()
    return render_template('student_grades.html', grades=grades)

@app.route('/student/courses')
def student_courses():
    if session.get('role') != 'student': return redirect(url_for('login'))
    sid = session['user_id']
    courses = get_db().execute("SELECT c.*,u.name as lecturer_name FROM courses c JOIN enrollments e ON c.id=e.course_id JOIN users u ON c.lecturer_id=u.id WHERE e.student_id=?", (sid,)).fetchall()
    return render_template('student_courses.html', courses=courses)

@app.route('/student/lectures')
def student_lectures():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    course_id = request.args.get('course_id')
    courses   = db.execute("SELECT c.* FROM courses c JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=?", (sid,)).fetchall()
    if course_id:
        lectures = db.execute("SELECT l.*,c.name as course_name,u.name as lecturer_name FROM lectures l JOIN courses c ON l.course_id=c.id JOIN users u ON l.lecturer_id=u.id JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=? AND l.course_id=? ORDER BY l.created_at DESC", (sid, course_id)).fetchall()
    else:
        lectures = db.execute("SELECT l.*,c.name as course_name,u.name as lecturer_name FROM lectures l JOIN courses c ON l.course_id=c.id JOIN users u ON l.lecturer_id=u.id JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=? ORDER BY l.created_at DESC", (sid,)).fetchall()
    return render_template('student_lectures.html', lectures=lectures, courses=courses, selected_course=int(course_id) if course_id else None)

@app.route('/student/materials')
def student_materials():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    course_id = request.args.get('course_id')
    courses   = db.execute("SELECT c.* FROM courses c JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=?", (sid,)).fetchall()
    if course_id:
        materials = db.execute("SELECT m.*,c.name as course_name,u.name as lecturer_name FROM materials m JOIN courses c ON m.course_id=c.id JOIN users u ON m.lecturer_id=u.id JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=? AND m.course_id=? ORDER BY m.created_at DESC", (sid, course_id)).fetchall()
    else:
        materials = db.execute("SELECT m.*,c.name as course_name,u.name as lecturer_name FROM materials m JOIN courses c ON m.course_id=c.id JOIN users u ON m.lecturer_id=u.id JOIN enrollments e ON c.id=e.course_id WHERE e.student_id=? ORDER BY m.created_at DESC", (sid,)).fetchall()
    return render_template('student_materials.html', materials=materials, courses=courses, selected_course=int(course_id) if course_id else None)

# ── STUDENT ASSIGNMENT SUBMISSIONS ───────────────────────────────────────────
@app.route('/student/assignments')
def student_assignments():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    assignments = db.execute(
        "SELECT a.*,c.name as course_name,u.name as lecturer_name,"
        " s.id as sub_id, s.file_original, s.submitted_at as sub_date"
        " FROM assignments a"
        " JOIN courses c ON a.course_id=c.id"
        " JOIN users u ON a.lecturer_id=u.id"
        " JOIN enrollments e ON c.id=e.course_id AND e.student_id=?"
        " LEFT JOIN submissions s ON s.assignment_id=a.id AND s.student_id=?"
        " ORDER BY a.due_date ASC", (sid, sid)
    ).fetchall()
    return render_template('student_assignments.html', assignments=assignments)

@app.route('/student/assignments/<int:assignment_id>/submit', methods=['POST'])
def student_submit(assignment_id):
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    file = request.files.get('submission_file')
    note = request.form.get('note','').strip()
    if not file or not file.filename:
        flash('Please select a file to submit.', 'error')
        return redirect(url_for('student_assignments'))
    if not allowed_file(file.filename):
        flash('Invalid file type. Use PDF, DOC, DOCX, TXT, PPT, PPTX or ODT.', 'error')
        return redirect(url_for('student_assignments'))
    file_original = file.filename
    ext = file.filename.rsplit('.',1)[1].lower()
    safe = secure_filename(f"sub_{sid}_{assignment_id}_{int(datetime.now().timestamp())}.{ext}")
    file.save(os.path.join(UPLOAD_FOLDER, safe))
    db.execute(
        "INSERT INTO submissions (assignment_id,student_id,file_filename,file_original,file_type,note)"
        " VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(assignment_id,student_id) DO UPDATE SET"
        " file_filename=excluded.file_filename, file_original=excluded.file_original,"
        " file_type=excluded.file_type, note=excluded.note, submitted_at=datetime('now')",
        (assignment_id, sid, safe, file_original, ext, note)
    )
    db.commit()
    flash('Assignment submitted successfully!', 'success')
    return redirect(url_for('student_assignments'))

# ── STUDENT FOLLOW-UP AUDIO ───────────────────────────────────────────────────
@app.route('/student/lectures/<int:lecture_id>/followup', methods=['POST'])
def student_followup(lecture_id):
    if session.get('role') != 'student': return redirect(url_for('login'))
    db = get_db(); sid = session['user_id']
    file = request.files.get('followup_audio')
    question = request.form.get('question','').strip()
    if not file or not file.filename:
        flash('Please record or select an audio file.', 'error')
        return redirect(url_for('student_lectures'))
    if not allowed_audio(file.filename):
        flash('Invalid audio format. Use MP3, WAV, OGG, M4A or AAC.', 'error')
        return redirect(url_for('student_lectures'))
    audio_original = file.filename
    ext = file.filename.rsplit('.',1)[1].lower()
    safe = secure_filename(f"fup_{sid}_{lecture_id}_{int(datetime.now().timestamp())}.{ext}")
    file.save(os.path.join(UPLOAD_FOLDER, safe))
    db.execute(
        "INSERT INTO followup_audio (lecture_id,student_id,audio_filename,audio_original,question)"
        " VALUES (?,?,?,?,?)",
        (lecture_id, sid, safe, audio_original, question)
    )
    db.commit()
    flash('Your follow-up question has been sent to the lecturer!', 'success')
    return redirect(url_for('student_lectures'))

# ── LECTURER: VIEW SUBMISSIONS ────────────────────────────────────────────────
@app.route('/lecturer/grade/<int:assignment_id>/submissions')
def lecturer_submissions(assignment_id):
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db()
    assignment = db.execute(
        "SELECT a.*,c.name as course_name FROM assignments a JOIN courses c ON a.course_id=c.id WHERE a.id=?",
        (assignment_id,)
    ).fetchone()
    submissions = db.execute(
        "SELECT s.*,u.name as student_name,u.student_id as std_id,"
        " g.marks, g.feedback"
        " FROM submissions s"
        " JOIN users u ON s.student_id=u.id"
        " LEFT JOIN grades g ON g.student_id=s.student_id AND g.assignment_id=s.assignment_id"
        " WHERE s.assignment_id=?"
        " ORDER BY s.submitted_at DESC",
        (assignment_id,)
    ).fetchall()
    return render_template('lecturer_submissions.html', assignment=assignment, submissions=submissions)

# ── LECTURER: VIEW FOLLOW-UP AUDIO ───────────────────────────────────────────
@app.route('/lecturer/lectures/<int:lecture_id>/followups')
def lecturer_followups(lecture_id):
    if session.get('role') != 'lecturer': return redirect(url_for('login'))
    db = get_db()
    lecture = db.execute("SELECT l.*,c.name as course_name FROM lectures l JOIN courses c ON l.course_id=c.id WHERE l.id=?", (lecture_id,)).fetchone()
    followups = db.execute(
        "SELECT f.*,u.name as student_name,u.student_id as std_id"
        " FROM followup_audio f JOIN users u ON f.student_id=u.id"
        " WHERE f.lecture_id=? ORDER BY f.submitted_at DESC",
        (lecture_id,)
    ).fetchall()
    return render_template('lecturer_followups.html', lecture=lecture, followups=followups)

# ── STUDENT: DOWNLOAD GRADES REPORT ──────────────────────────────────────────
@app.route('/student/grades/download')
def student_grades_download():
    if session.get('role') != 'student': return redirect(url_for('login'))
    db  = get_db()
    sid = session['user_id']
    student = db.execute("SELECT * FROM users WHERE id=?", (sid,)).fetchone()
    grades  = db.execute(
        "SELECT g.*,a.title,a.max_marks,a.due_date,c.name as course_name,u.name as lecturer_name"
        " FROM grades g"
        " JOIN assignments a ON g.assignment_id=a.id"
        " JOIN courses c ON a.course_id=c.id"
        " JOIN users u ON c.lecturer_id=u.id"
        " WHERE g.student_id=? ORDER BY c.name, g.graded_at DESC", (sid,)
    ).fetchall()

    # ── Build PDF in memory ──────────────────────────────────────────────────
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

    # Colours matching the portal palette
    TEAL      = colors.HexColor('#1a5f5a')
    TEAL_DARK = colors.HexColor('#0f3d39')
    GOLD      = colors.HexColor('#c8973a')
    CREAM     = colors.HexColor('#f9f5ee')
    GREEN     = colors.HexColor('#2e7d4f')
    RED       = colors.HexColor('#b5302e')
    AMBER     = colors.HexColor('#d97706')
    LIGHT_GRAY = colors.HexColor('#f3f4f6')

    styles = getSampleStyleSheet()
    story  = []

    # Header block
    header_style = ParagraphStyle('header', fontSize=18, textColor=colors.white,
                                  fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=4)
    sub_style    = ParagraphStyle('sub',    fontSize=9,  textColor=colors.HexColor('#cce8e6'),
                                  fontName='Helvetica',  alignment=TA_CENTER, spaceAfter=2)

    header_data = [[
        Paragraph('IUIU Females Campus', header_style),
    ],[
        Paragraph('Islamic University in Uganda — Lecture Sharing Portal', sub_style),
    ],[
        Paragraph('Student Academic Grades Report', sub_style),
    ]]
    header_table = Table(header_data, colWidths=[17*cm])
    header_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), TEAL_DARK),
        ('TOPPADDING',    (0,0), (-1,0),  16),
        ('BOTTOMPADDING', (0,-1),(-1,-1), 16),
        ('LEFTPADDING',   (0,0), (-1,-1), 12),
        ('RIGHTPADDING',  (0,0), (-1,-1), 12),
        ('ROUNDEDCORNERS', [8]),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 0.4*cm))

    # Gold accent bar
    story.append(HRFlowable(width='100%', thickness=3, color=GOLD, spaceAfter=0.4*cm))

    # Student info box
    info_label = ParagraphStyle('il', fontSize=8, textColor=colors.HexColor('#6b7280'), fontName='Helvetica')
    info_value = ParagraphStyle('iv', fontSize=10, textColor=TEAL_DARK, fontName='Helvetica-Bold')
    generated  = datetime.now().strftime('%d %B %Y, %H:%M')

    info_data = [
        [Paragraph('STUDENT NAME', info_label), Paragraph(student['name'], info_value),
         Paragraph('STUDENT ID', info_label),   Paragraph(student['student_id'] or '—', info_value)],
        [Paragraph('USERNAME', info_label),      Paragraph(student['username'], info_value),
         Paragraph('REPORT GENERATED', info_label), Paragraph(generated, info_value)],
    ]
    info_table = Table(info_data, colWidths=[3.5*cm, 5*cm, 3.5*cm, 5*cm])
    info_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), CREAM),
        ('BOX',        (0,0), (-1,-1), 0.5, colors.HexColor('#ede8dc')),
        ('TOPPADDING',    (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING',   (0,0), (-1,-1), 10),
        ('RIGHTPADDING',  (0,0), (-1,-1), 10),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.5*cm))

    if not grades:
        story.append(Paragraph('No grades recorded yet.', styles['Normal']))
    else:
        # Summary stats
        total_marks   = sum(g['marks'] for g in grades)
        total_max     = sum(g['max_marks'] for g in grades)
        overall_pct   = round((total_marks / total_max) * 100) if total_max else 0
        if overall_pct >= 70:   overall_color = GREEN
        elif overall_pct >= 50: overall_color = AMBER
        else:                   overall_color = RED

        stat_label = ParagraphStyle('sl', fontSize=8,  textColor=colors.HexColor('#6b7280'), fontName='Helvetica', alignment=TA_CENTER)
        stat_value = ParagraphStyle('sv', fontSize=20, textColor=TEAL_DARK,  fontName='Helvetica-Bold', alignment=TA_CENTER)
        stat_pct   = ParagraphStyle('sp', fontSize=20, textColor=overall_color, fontName='Helvetica-Bold', alignment=TA_CENTER)

        summary_data = [[
            Paragraph(str(len(grades)), stat_value),
            Paragraph(f'{total_marks}', stat_value),
            Paragraph(f'{total_max}', stat_value),
            Paragraph(f'{overall_pct}%', stat_pct),
        ],[
            Paragraph('Graded Assignments', stat_label),
            Paragraph('Total Marks Earned', stat_label),
            Paragraph('Total Marks Available', stat_label),
            Paragraph('Overall Percentage', stat_label),
        ]]
        summary_table = Table(summary_data, colWidths=[4.25*cm]*4)
        summary_table.setStyle(TableStyle([
            ('BACKGROUND',    (0,0), (-1,-1), LIGHT_GRAY),
            ('BOX',           (0,0), (-1,-1), 0.5, colors.HexColor('#e5e7eb')),
            ('LINEAFTER',     (0,0), (2,1),   0.5, colors.HexColor('#d1d5db')),
            ('TOPPADDING',    (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
            ('LEFTPADDING',   (0,0), (-1,-1), 6),
            ('RIGHTPADDING',  (0,0), (-1,-1), 6),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 0.5*cm))

        # Grades table
        th = ParagraphStyle('th', fontSize=8, textColor=colors.white, fontName='Helvetica-Bold', alignment=TA_CENTER)
        td = ParagraphStyle('td', fontSize=8, textColor=TEAL_DARK,    fontName='Helvetica')
        tdc = ParagraphStyle('tdc', fontSize=8, textColor=TEAL_DARK,  fontName='Helvetica', alignment=TA_CENTER)

        table_data = [[
            Paragraph('#', th),
            Paragraph('Assignment', th),
            Paragraph('Course', th),
            Paragraph('Marks', th),
            Paragraph('%', th),
            Paragraph('Grade', th),
            Paragraph('Feedback', th),
            Paragraph('Date', th),
        ]]

        for i, g in enumerate(grades, 1):
            pct = round((g['marks'] / g['max_marks']) * 100) if g['max_marks'] else 0
            if pct >= 70:   letter = 'PASS'; gcolor = GREEN
            elif pct >= 50: letter = 'FAIR'; gcolor = AMBER
            else:           letter = 'FAIL'; gcolor = RED

            grade_para = ParagraphStyle(f'gp{i}', fontSize=8, textColor=gcolor, fontName='Helvetica-Bold', alignment=TA_CENTER)
            table_data.append([
                Paragraph(str(i), tdc),
                Paragraph(g['title'], td),
                Paragraph(g['course_name'], td),
                Paragraph(f"{g['marks']} / {g['max_marks']}", tdc),
                Paragraph(f'{pct}%', tdc),
                Paragraph(letter, grade_para),
                Paragraph(g['feedback'] or '—', td),
                Paragraph(g['graded_at'][:10], tdc),
            ])

        col_widths = [0.6*cm, 4*cm, 3.2*cm, 2*cm, 1.4*cm, 1.4*cm, 3*cm, 1.8*cm]
        grades_table = Table(table_data, colWidths=col_widths, repeatRows=1)

        row_styles = [
            ('BACKGROUND',    (0,0), (-1,0),   TEAL),
            ('TEXTCOLOR',     (0,0), (-1,0),   colors.white),
            ('GRID',          (0,0), (-1,-1),  0.3, colors.HexColor('#d1d5db')),
            ('TOPPADDING',    (0,0), (-1,-1),  5),
            ('BOTTOMPADDING', (0,0), (-1,-1),  5),
            ('LEFTPADDING',   (0,0), (-1,-1),  5),
            ('RIGHTPADDING',  (0,0), (-1,-1),  5),
            ('VALIGN',        (0,0), (-1,-1),  'MIDDLE'),
        ]
        for row_idx in range(1, len(table_data)):
            bg = colors.white if row_idx % 2 == 1 else LIGHT_GRAY
            row_styles.append(('BACKGROUND', (0, row_idx), (-1, row_idx), bg))

        grades_table.setStyle(TableStyle(row_styles))
        story.append(grades_table)

    # Footer
    story.append(Spacer(1, 0.6*cm))
    story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#ede8dc')))
    story.append(Spacer(1, 0.2*cm))
    footer_style = ParagraphStyle('foot', fontSize=7.5, textColor=colors.HexColor('#9ca3af'),
                                  fontName='Helvetica', alignment=TA_CENTER)
    story.append(Paragraph(
        'Islamic University in Uganda — Females Campus &bull; Lecture Sharing Portal &bull; '
        f'Generated on {generated}',
        footer_style
    ))

    doc.build(story)
    buffer.seek(0)

    safe_name = student['name'].replace(' ', '_')
    filename  = f"grades_{safe_name}_{datetime.now().strftime('%Y%m%d')}.pdf"
    response  = make_response(buffer.read())
    response.headers['Content-Type']        = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
