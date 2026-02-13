from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_wtf.csrf import CSRFProtect
import sqlite3
import os
import json
from datetime import datetime
from openai import OpenAI

app = Flask(__name__)
app.secret_key = "hackathon-secret-key"



# Enable CSRF protection
csrf = CSRFProtect(app)

DATABASE = 'health_records.db'

# OpenAI Setup - from blueprint:python_openai integration
# the newest OpenAI model is "gpt-5" which was released August 7, 2025.
# do not change this unless explicitly requested by the user
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

def init_db():
    """Initialize the database with health records table"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS health_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            weight REAL NOT NULL,
            height REAL NOT NULL,
            bmi REAL NOT NULL,
            disease TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()

def calculate_bmi(weight, height):
    """Calculate BMI from weight (kg) and height (cm)"""
    height_m = height / 100  # Convert cm to meters
    return round(weight / (height_m ** 2), 2)

def get_bmi_category(bmi):
    """Categorize BMI into underweight, normal, overweight, or obese"""
    if bmi < 18.5:
        return "Underweight"
    elif bmi <= 25:
        return "Normal"
    elif bmi <= 30:
        return "Overweight"
    else:
        return "Obese"

def generate_health_tip(bmi, age, category, disease=None):
    """Generate personalized health tip using OpenAI with model fallback and timeout"""
    if not openai_client:
        return "AI health tips are not available. Please configure your OpenAI API key."
    
    try:
        # Privacy note: Only sending age, BMI, category, and disease (if provided)
        disease_info = f" They have {disease}." if disease and disease.strip() else ""
        
        prompt = f"""You are a helpful health advisor. Provide a brief, encouraging health tip 
        for someone with these details:
        - Age: {age} years
        - BMI: {bmi} ({category})
        {disease_info}
        
        Give practical advice in 2-3 sentences. Be supportive and focus on actionable steps. 
        Respond in JSON format with this structure: {{"tip": "your health advice here"}}"""
        
        # Try latest model first, fall back to known stable models
        models_to_try = ["gpt-5", "gpt-4o", "gpt-4"]
        
        for model in models_to_try:
            try:
                response = openai_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "You are a supportive health advisor providing brief, practical tips."},
                        {"role": "user", "content": prompt}
                    ],
                    response_format={"type": "json_object"},
                    timeout=30  # 30 second timeout
                )
                
                content = response.choices[0].message.content
                if content:
                    result = json.loads(content)
                    return result.get("tip", "Stay healthy and consult with healthcare professionals for personalized advice.")
                
            except Exception as model_error:
                print(f"Model {model} failed: {model_error}")
                continue  # Try next model
        
        # If all models fail
        return "Stay healthy and consult with healthcare professionals for personalized advice."
        
    except Exception as e:
        print(f"Error generating health tip: {e}")
        return "Stay healthy! Remember to maintain a balanced diet, exercise regularly, and consult healthcare professionals for personalized advice."

def get_health_statistics():
    """Calculate health statistics from database"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Get all records
    cursor.execute('SELECT * FROM health_records ORDER BY created_at DESC')
    records = cursor.fetchall()
    
    if not records:
        return {
            'total_records': 0,
            'average_bmi': 0,
            'underweight_count': 0,
            'overweight_count': 0,
            'records': []
        }
    
    # Calculate statistics
    total_records = len(records)
    total_bmi = sum(record[5] for record in records)  # BMI is at index 5
    average_bmi = round(total_bmi / total_records, 2)
    
    underweight_count = len([r for r in records if r[5] < 18.5])
    overweight_count = len([r for r in records if r[5] > 25])
    
    # Format records for display
    formatted_records = []
    for record in records:
        formatted_records.append({
            'id': record[0],
            'name': record[1],
            'age': record[2],
            'weight': record[3],
            'height': record[4],
            'bmi': record[5],
            'category': get_bmi_category(record[5]),
            'disease': record[6] if record[6] else 'None',
            'created_at': record[7]
        })
    
    conn.close()
    
    return {
        'total_records': total_records,
        'average_bmi': average_bmi,
        'underweight_count': underweight_count,
        'overweight_count': overweight_count,
        'records': formatted_records
    }

@app.route('/')
def index():
    """Home page with form and records display"""
    stats = get_health_statistics()
    return render_template('index.html', stats=stats)

@app.route('/add_record', methods=['POST'])
def add_record():
    """Add a new health record"""
    try:
        name = request.form['name'].strip()
        age = int(request.form['age'])
        weight = float(request.form['weight'])
        height = float(request.form['height'])
        disease = request.form.get('disease', '').strip()
        
        # Validate inputs
        if not name or age <= 0 or weight <= 0 or height <= 0:
            flash('Please provide valid inputs for all required fields.', 'error')
            return redirect(url_for('index'))
        
        # Calculate BMI
        bmi = calculate_bmi(weight, height)
        
        # Insert into database
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO health_records (name, age, weight, height, bmi, disease)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, age, weight, height, bmi, disease if disease else None))
        
        conn.commit()
        conn.close()
        
        flash(f'Health record for {name} added successfully! BMI: {bmi} ({get_bmi_category(bmi)})', 'success')
        
    except ValueError:
        flash('Please enter valid numbers for age, weight, and height.', 'error')
    except Exception as e:
        flash('An error occurred while adding the record. Please try again.', 'error')
    
    return redirect(url_for('index'))

@app.route('/records')
def records():
    """Display all records page"""
    stats = get_health_statistics()
    return render_template('records.html', stats=stats)

@app.route('/edit_record/<int:record_id>', methods=['GET', 'POST'])
def edit_record(record_id):
    """Edit an existing health record"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM health_records WHERE id = ?', (record_id,))
    record = cursor.fetchone()
    
    if not record:
        flash('Record not found.', 'error')
        return redirect(url_for('records'))
    
    if request.method == 'POST':
        try:
            name = request.form['name'].strip()
            age = int(request.form['age'])
            weight = float(request.form['weight'])
            height = float(request.form['height'])
            disease = request.form.get('disease', '').strip()
            
            # Validate inputs
            if not name or age <= 0 or weight <= 0 or height <= 0:
                flash('Please provide valid inputs for all required fields.', 'error')
                return redirect(url_for('edit_record', record_id=record_id))
            
            # Calculate BMI
            bmi = calculate_bmi(weight, height)
            
            # Update record in database
            cursor.execute('''
                UPDATE health_records 
                SET name = ?, age = ?, weight = ?, height = ?, bmi = ?, disease = ?
                WHERE id = ?
            ''', (name, age, weight, height, bmi, disease if disease else None, record_id))
            
            conn.commit()
            conn.close()
            
            flash(f'Health record for {name} updated successfully! BMI: {bmi} ({get_bmi_category(bmi)})', 'success')
            return redirect(url_for('records'))
            
        except ValueError:
            flash('Please enter valid numbers for age, weight, and height.', 'error')
        except Exception as e:
            flash('An error occurred while updating the record. Please try again.', 'error')
    
    conn.close()
    return render_template('edit_record.html', record={
        'id': record[0],
        'name': record[1],
        'age': record[2],
        'weight': record[3],
        'height': record[4],
        'bmi': record[5],
        'disease': record[6] if record[6] else ''
    })

@app.route('/delete_record/<int:record_id>', methods=['POST'])
def delete_record(record_id):
    """Delete a health record"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # First check if record exists
        cursor.execute('SELECT name FROM health_records WHERE id = ?', (record_id,))
        record = cursor.fetchone()
        
        if not record:
            flash('Record not found.', 'error')
        else:
            cursor.execute('DELETE FROM health_records WHERE id = ?', (record_id,))
            conn.commit()
            flash(f'Health record for {record[0]} deleted successfully.', 'success')
        
        conn.close()
    except Exception as e:
        flash('An error occurred while deleting the record. Please try again.', 'error')
    
    return redirect(url_for('records'))

@app.route('/health_tip/<int:record_id>')
def health_tip(record_id):
    """Get AI-generated health tip for a specific record"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM health_records WHERE id = ?', (record_id,))
    record = cursor.fetchone()
    conn.close()
    
    if not record:
        return jsonify({'error': 'Record not found'}), 404
    
    # Extract record data
    name = record[1]
    age = record[2]
    bmi = record[5]
    disease = record[6]
    category = get_bmi_category(bmi)
    
    # Generate health tip
    tip = generate_health_tip(bmi, age, category, disease)
    
    return jsonify({
        'name': name,
        'bmi': bmi,
        'category': category,
        'tip': tip
    })

if __name__ == '__main__':
    init_db()
    # Security: Disable debug mode for production  
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    print(f"Starting Flask app with debug={debug_mode}")
    app.run(host='0.0.0.0', port=5000, debug=debug_mode)