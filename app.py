from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_cors import CORS
import mysql.connector
import bcrypt
import datetime
from datetime import datetime
import os
app = Flask(__name__)
app.secret_key = 'your_secret_key'
CORS(app)

# MySQL connection pooling setup
import os

mysql_pool = mysql.connector.pooling.MySQLConnectionPool(
    pool_name="mypool",
    pool_size=5,
    pool_reset_session=True,
    host=os.getenv("MYSQLHOST", "localhost"),
    user=os.getenv("MYSQLUSER", "root"),
    password=os.getenv("MYSQLPASSWORD", "Rimjhim04"),
    database=os.getenv("MYSQLDATABASE", "fitnessmanagement"),
    port=int(os.getenv("MYSQLPORT", 3306))
)

# Home Page
@app.route('/')
def index():
    return render_template('index.html')

# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        age = request.form['age']
        gender = request.form['gender']
        email = request.form['email']
        password = request.form['password']
        contact = request.form['contact']
        role = request.form.get('role', 'user')

        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        try:
            conn = mysql_pool.get_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT * FROM Users WHERE Email = %s", (email,))
            existing_user = cursor.fetchone()

            if existing_user:
                error = "An account with this email already exists."
                return render_template('register.html', error=error)

            cursor.execute("""
                INSERT INTO Users (Name, Age, Gender, Email, Password, Contact, Role)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (name, age, gender, email, hashed_password.decode('utf-8'), contact, role))

            conn.commit()
            cursor.close()
            conn.close()

            return redirect('/login')

        except mysql.connector.Error as e:
            return f"Database error: {e}"

    return render_template('register.html')

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        try:
            conn = mysql_pool.get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM Users WHERE Email = %s", (email,))
            user = cursor.fetchone()
            cursor.close()
            conn.close()

            if user and bcrypt.checkpw(password.encode('utf-8'), user['Password'].encode('utf-8')):
                session['user_id'] = user['UserID']
                session['name'] = user['Name']
                session['role'] = user['Role']

                if user['Role'] == 'admin':
                    return redirect('/admin_dashboard')
                elif user['Role'] == 'trainer':
                    return redirect('/trainer_dashboard')
                else:
                    return redirect('/dashboard')

            else:
                return render_template('login.html', error='Invalid credentials.')

        except mysql.connector.Error as e:
            return f"Database error: {e}"

    return render_template('login.html')

# Dashboard
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    if session.get('role') == 'trainer':
        return redirect('/trainer_dashboard')

    user_id = session['user_id']
    try:
        conn = mysql_pool.get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM Workouts WHERE UserID = %s", (user_id,))
        workouts = cursor.fetchall()

        cursor.execute("SELECT * FROM HealthMetrics WHERE UserID = %s", (user_id,))
        health_metrics = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) AS total_workouts, SUM(CaloriesBurned) AS total_calories FROM Workouts WHERE UserID = %s", (user_id,))
        workout_stats = cursor.fetchone()

        cursor.execute("SELECT AVG(SleepHours) AS avg_sleep, AVG(HeartRate) AS avg_heart_rate FROM HealthMetrics WHERE UserID = %s", (user_id,))
        health_stats = cursor.fetchone()

        insights = {
            'total_workouts': workout_stats['total_workouts'] or 0,
            'total_calories': workout_stats['total_calories'] or 0,
            'avg_sleep': round(health_stats['avg_sleep'], 2) if health_stats['avg_sleep'] else 0,
            'avg_heart_rate': round(health_stats['avg_heart_rate'], 2) if health_stats['avg_heart_rate'] else 0
        }

        cursor.close()
        conn.close()

        return render_template('user_dashboard.html',
                               user={'Name': session['name']},
                               workouts=workouts,
                               health_metrics=health_metrics,
                               insights=insights)

    except mysql.connector.Error as e:
        return f"Database error: {e}"

@app.route('/trainer_dashboard')
def trainer_dashboard():
    if 'user_id' not in session or session.get('role') != 'trainer':
        return redirect('/login')

    try:
        conn = mysql_pool.get_connection()
        cursor = conn.cursor(dictionary=True)

        # Total Users Trained
        cursor.execute("SELECT COUNT(DISTINCT UserID) AS total_users_trained FROM Workouts")
        total_users_trained = cursor.fetchone()['total_users_trained']

        # Today’s Workouts Logged
        cursor.execute("SELECT COUNT(*) AS todays_workouts FROM Workouts WHERE DATE(Date) = CURDATE()")
        todays_workouts = cursor.fetchone()['todays_workouts']

        # Average Sleep (last 7 days)
        cursor.execute("""
            SELECT ROUND(AVG(SleepHours), 2) AS avg_sleep
            FROM HealthMetrics
            WHERE Date >= CURDATE() - INTERVAL 7 DAY
        """)
        avg_sleep = cursor.fetchone()['avg_sleep'] or 0

        # Fetch all users (for dropdown)
        cursor.execute("SELECT UserID, Name FROM Users WHERE Role = 'user'")
        users = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template("trainer_dashboard.html",
                               trainer=session['name'],
                               total_users_trained=total_users_trained,
                               todays_workouts=todays_workouts,
                               avg_sleep=avg_sleep,
                               users=users)  # 👈 Pass users to template

    except mysql.connector.Error as e:
        return f"Database error: {str(e)}"

@app.route('/add_workout', methods=['POST'])
def add_workout():
    conn = None
    cursor = None
    try:
        user_id = request.form['user_id']
        exercise_type = request.form['exercise_type']
        duration = int(request.form['duration'])
        calories_burned = int(request.form['calories_burned'])

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()
        query = """
            INSERT INTO Workouts (UserID, ExerciseType, Duration, CaloriesBurned, Date)
            VALUES (%s, %s, %s, %s, CURDATE())
        """
        cursor.execute(query, (user_id, exercise_type, duration, calories_burned))
        conn.commit()
        flash('Workout added successfully!', 'success')

    except Exception as e:
        print("Error adding workout:", e)
        flash('Failed to add workout.', 'danger')

    finally:
        if cursor: cursor.close()
        if conn: conn.close()

    return redirect('/trainer_dashboard')


@app.route('/add_health', methods=['POST'])
def add_health():
    conn = None
    cursor = None
    try:
        user_id = request.form['user_id']
        steps = int(request.form['steps'])
        heart_rate = int(request.form['heart_rate'])
        sleep_hours = float(request.form['sleep_hours'])
        bmi = float(request.form['bmi'])

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()
        query = """
            INSERT INTO HealthMetrics (UserID, StepsCount, HeartRate, SleepHours, BMI, Date)
            VALUES (%s, %s, %s, %s, %s, CURDATE())
        """
        cursor.execute(query, (user_id, steps, heart_rate, sleep_hours, bmi))
        conn.commit()
        flash('Health metrics added successfully!', 'success')

    except Exception as e:
        print("Error adding health metrics:", e)
        flash('Failed to add health metrics.', 'danger')

    finally:
        if cursor: cursor.close()
        if conn: conn.close()

    return redirect('/trainer_dashboard')

@app.route('/add_diet', methods=['POST'])
def add_diet():
    conn = None
    cursor = None
    try:
        user_id = request.form['user_id']
        food_item = request.form['food_item']
        calories_consumed = int(request.form['calories_consumed'])

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()
        query = """
            INSERT INTO Diet (UserID, FoodItem, CaloriesConsumed, Date)
            VALUES (%s, %s, %s, CURDATE())
        """
        cursor.execute(query, (user_id, food_item, calories_consumed))
        conn.commit()
        flash('Diet added successfully!', 'success')

    except Exception as e:
        print("Error adding diet:", e)
        flash('Failed to add diet.', 'danger')

    finally:
        if cursor: cursor.close()
        if conn: conn.close()

    return redirect('/trainer_dashboard')



@app.route('/view_user_data')
def view_user_data():
    if 'user_id' not in session or session.get('role') != 'trainer':
        return redirect('/login')

    user_id = request.args.get('user_id')
    if not user_id:
        return "User ID missing in request", 400

    try:
        conn = mysql_pool.get_connection()
        cursor = conn.cursor(dictionary=True)

        # Fetch user info
        cursor.execute("SELECT * FROM Users WHERE UserID = %s", (user_id,))
        user = cursor.fetchone()

        if not user:
            return "User not found", 404

        # Fetch workouts
        cursor.execute("SELECT * FROM Workouts WHERE UserID = %s", (user_id,))
        workouts = cursor.fetchall()

        # Fetch diet
        cursor.execute("SELECT * FROM Diet WHERE UserID = %s", (user_id,))
        diet = cursor.fetchall()

        # Fetch health metrics
        cursor.execute("SELECT * FROM HealthMetrics WHERE UserID = %s", (user_id,))
        health_metrics = cursor.fetchall()
        return render_template(
            'view_user_data.html',
            user=user,
            workouts=workouts,
            diet=diet,
            health_metrics=health_metrics
        )

    except mysql.connector.Error as e:
        return f"Database error: {str(e)}"
    finally:
        cursor.close()
        conn.close()

@app.route('/edit_workout/<int:workout_id>', methods=['GET', 'POST'])
def edit_workout(workout_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        exercise_type = request.form['exercise_type']
        duration = request.form['duration']
        calories_burned = request.form['calories_burned']
        date = request.form['date']

        try:
            update_query = """
                UPDATE Workouts
                SET ExerciseType = %s, Duration = %s, CaloriesBurned = %s, Date = %s
                WHERE WorkoutID = %s
            """
            cursor.execute(update_query, (exercise_type, duration, calories_burned, date, workout_id))
            conn.commit()
            flash('Workout updated successfully!', 'success')
        except Exception as e:
            conn.rollback()
            flash(f'Error updating workout: {str(e)}', 'danger')
        finally:
            cursor.close()
            conn.close()
        return redirect(url_for('trainer_dashboard'))

    else:
        cursor.execute("SELECT * FROM Workouts WHERE WorkoutID = %s", (workout_id,))
        workout = cursor.fetchone()
        cursor.close()
        conn.close()

        if workout and workout['Date']:
            # Convert datetime.date to string for HTML input
            workout['Date'] = workout['Date'].strftime('%Y-%m-%d')

        return render_template('edit_workout.html', workout=workout)
    
@app.route('/delete_workout/<int:workout_id>', methods=['POST', 'GET'])
def delete_workout(workout_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("DELETE FROM Workouts WHERE WorkoutID = %s", (workout_id,))
        conn.commit()
        message = "Workout deleted successfully."
    except Exception as e:
        print("Delete error:", e)
        message = "Error deleting workout."
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('trainer_dashboard'))

@app.route('/edit_health/<int:metric_id>', methods=['GET', 'POST'])
def edit_health(metric_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        steps = request.form['steps']
        heart_rate = request.form['heart_rate']
        sleep_hours = request.form['sleep_hours']
        bmi = request.form['bmi']
        date = request.form['date']

        try:
            update_query = """
                UPDATE HealthMetrics
                SET StepsCount = %s, HeartRate = %s, SleepHours = %s, BMI = %s, Date = %s
                WHERE MetricID = %s
            """
            cursor.execute(update_query, (steps, heart_rate, sleep_hours, bmi, date, metric_id))
            conn.commit()
            flash('Health metric updated successfully!', 'success')
        except Exception as e:
            conn.rollback()
            flash(f'Error updating health metric: {str(e)}', 'danger')
        finally:
            cursor.close()
            conn.close()
        return redirect(url_for('trainer_dashboard'))

    else:
        cursor.execute("SELECT * FROM HealthMetrics WHERE MetricID = %s", (metric_id,))
        health = cursor.fetchone()
        cursor.close()
        conn.close()

        # Format the date for HTML input value (yyyy-mm-dd)
        if health and 'Date' in health:
            health['Date'] = datetime.strptime(str(health['Date']), '%Y-%m-%d').strftime('%Y-%m-%d')

        return render_template("edit_health.html", health=health, message="Health metric updated!", success=True)
    
@app.route('/delete_health/<int:metric_id>', methods=['POST', 'GET'])
def delete_health(metric_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("DELETE FROM HealthMetrics WHERE MetricID = %s", (metric_id,))
        conn.commit()
        print(f"Deleted health metric with ID {metric_id}")
    except Exception as e:
        print("Delete health metric error:", e)
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('trainer_dashboard'))


@app.route('/edit_diet/<int:diet_id>', methods=['GET', 'POST'])
def edit_diet(diet_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        food_item = request.form['food_item']
        calories = request.form['calories']
        date = request.form['date']

        try:
            update_query = """
                UPDATE Diet
                SET FoodItem = %s, CaloriesConsumed = %s, Date = %s
                WHERE DietID = %s
            """
            cursor.execute(update_query, (food_item, calories, date, diet_id))
            conn.commit()
            flash('Diet entry updated successfully!', 'success')
        except Exception as e:
            conn.rollback()
            flash(f'Error updating diet entry: {str(e)}', 'danger')
        finally:
            cursor.close()
            conn.close()
        return redirect(url_for('trainer_dashboard'))

    else:
        cursor.execute("SELECT * FROM Diet WHERE DietID = %s", (diet_id,))
        diet = cursor.fetchone()
        cursor.close()
        conn.close()

        if diet and diet['Date']:
            diet['Date'] = diet['Date'].strftime('%Y-%m-%d')

        return render_template('edit_diet.html', diet=diet)
    
@app.route('/delete_diet/<int:diet_id>', methods=['POST', 'GET'])
def delete_diet(diet_id):
    conn = mysql_pool.get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("DELETE FROM Diet WHERE DietID = %s", (diet_id,))
        conn.commit()
        message = "Diet entry deleted successfully."
    except Exception as e:
        print("Delete diet error:", e)
        message = "Error deleting diet entry."
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('trainer_dashboard'))

# Diet Logging
@app.route('/log_diet', methods=['POST'])
def log_diet():
    if 'user_id' not in session or session['role'] != 'trainer':
        return redirect('/login')

    try:
        user_id = request.form['user_id']
        food_item = request.form['food_item']
        calories = request.form['calories']

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO Diet (UserID, FoodItem, CaloriesConsumed, Date)
            VALUES (%s, %s, %s, NOW())
        """, (user_id, food_item, calories))

        conn.commit()
        cursor.close()
        conn.close()

        flash('Diet entry logged successfully!', 'success')
        return redirect('/trainer_dashboard')

    except Exception as e:
        print("Error logging diet:", e)
        flash(f"Error logging diet: {str(e)}", 'danger')
        return redirect('/trainer_dashboard')


# Admin Dashboard
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect('/login')

    try:
        conn = mysql_pool.get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT u.Name, SUM(w.CaloriesBurned) AS total_calories
            FROM Users u
            JOIN Workouts w ON u.UserID = w.UserID
            GROUP BY u.UserID
            ORDER BY total_calories DESC
            LIMIT 5
        """)
        top_users = cursor.fetchall()

        cursor.execute("""
            SELECT u.Gender, ROUND(AVG(h.BMI), 2) AS avg_bmi
            FROM Users u
            JOIN HealthMetrics h ON u.UserID = h.UserID
            GROUP BY u.Gender
        """)
        bmi_by_gender = cursor.fetchall()

        cursor.execute("""
            SELECT FoodItem, COUNT(*) AS count
            FROM Diet
            GROUP BY FoodItem
            ORDER BY count DESC
            LIMIT 5
        """)
        popular_foods = cursor.fetchall()

        cursor.execute("""
            SELECT DATE(Date) AS log_date, SUM(CaloriesConsumed) AS total_calories
            FROM Diet
            WHERE Date >= CURDATE() - INTERVAL 7 DAY
            GROUP BY log_date
            ORDER BY log_date ASC
        """)
        calorie_trend = cursor.fetchall()

        cursor.execute("SELECT * FROM Users")
        all_users = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template("admin_dashboard.html",
                               admin=session['name'],
                               top_users=top_users,
                               bmi_by_gender=bmi_by_gender,
                               popular_foods=popular_foods,
                               calorie_trend=calorie_trend,
                               users=all_users)

    except mysql.connector.Error as e:
        return f"Database error: {str(e)}"


@app.route('/admin_add_user', methods=['POST'])
def admin_add_user():
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect('/login')

    name = request.form['name']
    age = request.form['age']
    gender = request.form['gender']
    email = request.form['email']
    contact = request.form['contact']
    password = request.form['password']
    role = request.form['role']

    try:
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO Users (Name, Age, Gender, Email, Contact, Password, Role)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (name, age, gender, email, contact, hashed_password, role))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect('/admin_dashboard')

    except mysql.connector.Error as err:
        return f"Error adding user: {err}"

    
@app.route("/admin_delete_user", methods=["POST"])
def admin_delete_user():
    try:
        email = request.form["email"]

        conn = mysql_pool.get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM Users WHERE Email = %s", (email,))
        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('admin_dashboard'))

    except Exception as e:
        print("Admin delete user error:", e)
        return "Error deleting user"

# Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# Diet Plans Page (for Trainers)
@app.route('/diet_plans')
def diet_plans():
    if 'user_id' not in session or session.get('role') != 'trainer':
        return redirect('/login')

    goal = request.args.get('goal', 'weight_loss')
    return render_template('diet_plans.html', trainer_name=session['name'], goal=goal)

if __name__ == '__main__':
    app.run()