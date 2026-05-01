import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = 'super_secret_portfolio_key'
DATABASE = 'database.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with app.app_context():
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        conn.commit()
        conn.close()

init_db()

def migrate_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    columns_to_add = [
        ("users", "bio", "TEXT DEFAULT ''"),
        ("users", "skills", "TEXT DEFAULT ''"),
        ("projects", "tags", "TEXT DEFAULT ''"),
    ]
    for table, column, col_type in columns_to_add:
        try:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()

migrate_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        
        hashed_password = generate_password_hash(password)
        
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute('INSERT INTO users (name, email, password) VALUES (?, ?, ?)', (name, email, hashed_password))
            conn.commit()
            flash('Account created! Please log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered.', 'error')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')
            
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM projects WHERE user_id = ? ORDER BY id DESC', (session['user_id'],))
    projects = cursor.fetchall()
    conn.close()
    return render_template('dashboard.html', projects=projects, user_name=session.get('user_name'))

@app.route('/add_project', methods=['GET', 'POST'])
@login_required
def add_project():
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        tags = request.form.get('tags', '')
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO projects (user_id, title, description, tags) VALUES (?, ?, ?, ?)', (session['user_id'], title, description, tags))
        conn.commit()
        conn.close()
        
        flash('Project added successfully.', 'success')
        return redirect(url_for('dashboard'))
        
    return render_template('add_project.html')

@app.route('/edit_project/<int:project_id>', methods=['GET', 'POST'])
@login_required
def edit_project(project_id):
    conn = get_db()
    cursor = conn.cursor()
    
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        tags = request.form.get('tags', '')
        
        # Verify ownership
        cursor.execute('SELECT user_id FROM projects WHERE id = ?', (project_id,))
        project = cursor.fetchone()
        
        if not project or project['user_id'] != session['user_id']:
            flash('You are not authorized to do that.', 'error')
            return redirect(url_for('dashboard'))
            
        cursor.execute('UPDATE projects SET title = ?, description = ?, tags = ? WHERE id = ?', (title, description, tags, project_id))
        conn.commit()
        conn.close()
        
        flash('Project updated.', 'success')
        return redirect(url_for('dashboard'))
        
    cursor.execute('SELECT * FROM projects WHERE id = ?', (project_id,))
    project = cursor.fetchone()
    conn.close()
    
    if not project or project['user_id'] != session['user_id']:
        flash('You are not authorized to do that.', 'error')
        return redirect(url_for('dashboard'))
        
    return render_template('edit_project.html', project=project)

@app.route('/delete_project/<int:project_id>', methods=['POST'])
@login_required
def delete_project(project_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT user_id FROM projects WHERE id = ?', (project_id,))
    project = cursor.fetchone()
    
    if not project or project['user_id'] != session['user_id']:
        flash('You are not authorized to do that.', 'error')
    else:
        cursor.execute('DELETE FROM projects WHERE id = ?', (project_id,))
        conn.commit()
        flash('Project deleted.', 'success')
        
    conn.close()
    return redirect(url_for('dashboard'))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    conn = get_db()
    cursor = conn.cursor()
    
    if request.method == 'POST':
        name = request.form['name']
        bio = request.form.get('bio', '')
        skills = request.form.get('skills', '')
        
        cursor.execute('UPDATE users SET name = ?, bio = ?, skills = ? WHERE id = ?', (name, bio, skills, session['user_id']))
        conn.commit()
        
        session['user_name'] = name
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('profile'))
        
    cursor.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],))
    user = cursor.fetchone()
    conn.close()
    
    return render_template('profile.html', user=user)

@app.route('/user/<int:user_id>')
def public_profile(user_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT name, bio, skills FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    
    if not user:
        flash('User not found.', 'error')
        return redirect(url_for('home'))
        
    cursor.execute('SELECT * FROM projects WHERE user_id = ? ORDER BY id DESC', (user_id,))
    projects = cursor.fetchall()
    conn.close()
    
    return render_template('public_profile.html', user=user, projects=projects)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    conn = get_db()
    cursor = conn.cursor()
    
    search_term = f"%{query}%"
    cursor.execute('''
        SELECT projects.*, users.name as user_name 
        FROM projects 
        JOIN users ON projects.user_id = users.id 
        WHERE projects.title LIKE ? OR projects.tags LIKE ?
        ORDER BY projects.id DESC
    ''', (search_term, search_term))
    
    projects = cursor.fetchall()
    conn.close()
    
    return render_template('search.html', projects=projects, query=query)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)
