import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for
from werkzeug.utils import secure_filename
import PyPDF2
import google.generativeai as genai
import markdown

app = Flask(__name__)

# --- CONFIGURATION ---
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# !!! IMPORTANT: REPLACE THIS WITH YOUR GOOGLE GEMINI API KEY !!!
genai.configure(api_key="")

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect('resume_db.sqlite')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS candidates 
                 (id INTEGER PRIMARY KEY, name TEXT, filename TEXT, analysis TEXT)''')
    conn.commit()
    conn.close()

# Initialize DB on start
init_db()

# --- HELPER: EXTRACT TEXT FROM PDF ---
def extract_text_from_pdf(pdf_path):
    text = ""
    try:
        with open(pdf_path, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            for page in reader.pages:
                text += page.extract_text()
    except Exception as e:
        return str(e)
    return text

# --- AI FUNCTION 1: COMPARE RESUME VS JOB DESCRIPTION ---
# --- UPDATE THIS FUNCTION IN app.py ---

def compare_resume_jd(resume_text, jd_text):
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    # We instruct the AI to format links like this: [Link Text](URL)
    prompt = f"""
    Act as a Technical Career Coach.
    I will provide a RESUME and a JOB DESCRIPTION (JD).
    
    Generate a detailed **FINAL REPORT**. 
    
    **IMPORTANT:** When recommending resources, provide **CLICKABLE DIRECT LINKS**. 
    Use the format: `[Click here to watch](https://www.youtube.com/results?search_query=search+term)`
    
    Strictly follow this structure:

    # FINAL CANDIDATE REPORT
    
    ## 1. Job Description Summary
    (2-sentence summary of the role).

    ## 2. Skills Analysis
    * **✅ Match Percentage:** (Score out of 100%)
    * **❌ Missing Skills:** (List skills missing).

    ## 3. 🎓 Learning Roadmap & Direct Links
    For EACH missing skill, provide resources with **DIRECT LINKS**:
    
    * **[Skill Name]**:
        * **YouTube:** [Search Tutorials](https://www.youtube.com/results?search_query=FILL_IN_SKILL_NAME)
        * **Udemy:** [Find Courses](https://www.udemy.com/courses/search/?q=FILL_IN_SKILL_NAME)
        * **Official Docs/GitHub:** (Provide the direct official URL, e.g., https://react.dev/learn)
    
    ## 4. Final Verdict
    ("Select" or "Reject" with reason).

    RESUME TEXT:
    {resume_text}
    
    JOB DESCRIPTION:
    {jd_text}
    """
    
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"AI Error: {str(e)}"

# --- AI FUNCTION 2: CAREER ADVICE (NO JD REQUIRED) ---
def get_career_advice(resume_text):
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    prompt = f"""
    Act as a Senior Career Counselor.
    Analyze the following RESUME and determine the best career path.
    
    Provide the output in this Markdown structure:
    
    1. **The Perfect Job Match**: (Name the #1 best role for them)
    2. **Why this role?**: Explain why their specific skills fit this role best.
    3. **Top 3 Alternative Roles**: List 3 other titles they could apply for.
    4. **Recommended Skill Upgrades**: What 1 or 2 skills should they learn next to get a higher salary?

    RESUME TEXT:
    {resume_text}
    """
    
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"AI Error: {str(e)}"

# --- ROUTES ---

@app.route('/')
def index():
    conn = sqlite3.connect('resume_db.sqlite')
    c = conn.cursor()
    c.execute("SELECT * FROM candidates")
    candidates = c.fetchall()
    conn.close()
    return render_template('index.html', candidates=candidates)

@app.route('/upload', methods=['POST'])
def upload_resume():
    if 'resume' not in request.files:
        return "No file part"
    file = request.files['resume']
    name = request.form['name']
    
    if file.filename == '':
        return "No selected file"
        
    if file:
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        conn = sqlite3.connect('resume_db.sqlite')
        c = conn.cursor()
        c.execute("INSERT INTO candidates (name, filename, analysis) VALUES (?, ?, ?)", 
                  (name, filename, "Not Analyzed Yet"))
        conn.commit()
        conn.close()
        
        return redirect(url_for('index'))

@app.route('/prepare_analysis/<int:candidate_id>')
def prepare_analysis(candidate_id):
    conn = sqlite3.connect('resume_db.sqlite')
    c = conn.cursor()
    c.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,))
    candidate = c.fetchone()
    conn.close()
    return render_template('input_jd.html', candidate=candidate)

@app.route('/analyze_match', methods=['POST'])
def analyze_match():
    candidate_id = request.form['candidate_id']
    jd_text = request.form['job_description']
    
    conn = sqlite3.connect('resume_db.sqlite')
    c = conn.cursor()
    c.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,))
    candidate = c.fetchone()
    
    if candidate:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], candidate[2])
        resume_text = extract_text_from_pdf(file_path)
        
        # Run AI Analysis (Match vs JD)
        analysis_result = compare_resume_jd(resume_text, jd_text)
        
        # Convert Markdown to HTML
        html_analysis = markdown.markdown(analysis_result)
        
        # Update DB
        c.execute("UPDATE candidates SET analysis = ? WHERE id = ?", (html_analysis, candidate_id))
        conn.commit()
        conn.close()
        
        return render_template('result.html', candidate=candidate, analysis=html_analysis)
    
    return "Error: Candidate not found"

@app.route('/recommend_roles/<int:candidate_id>')
def recommend_roles(candidate_id):
    conn = sqlite3.connect('resume_db.sqlite')
    c = conn.cursor()
    c.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,))
    candidate = c.fetchone()
    
    if candidate:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], candidate[2])
        resume_text = extract_text_from_pdf(file_path)
        
        # Run AI Analysis (Career Advice)
        advice_result = get_career_advice(resume_text)
        
        # Convert Markdown to HTML
        html_advice = markdown.markdown(advice_result)
        
        # Render advice template
        return render_template('career_advice.html', candidate=candidate, advice=html_advice)
    
    return "Error: Candidate not found"

if __name__ == '__main__':
    app.run(debug=True)