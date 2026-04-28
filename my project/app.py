from flask import Flask, render_template, request, redirect, flash, session
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime

app = Flask(__name__)
app.secret_key = '63553208'

DB_CONFIG = {
    'host': 'localhost',
    'database': 'myapp_db',
    'user': 'postgres',
    'password': '63553208',
    'port': '5432'
}

def get_db_connection():
    try:
        conn = psycopg2.connect(
            host=DB_CONFIG['host'],
            database=DB_CONFIG['database'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            port=DB_CONFIG['port'],
            cursor_factory=RealDictCursor
        )
        return conn
    except Exception as e:
        print(f"Ошибка подключения к БД: {e}")
        flash("Не удалось подключиться к базе данных", "error")
        return None

@app.route('/')
def index():
    return render_template('register.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fio = request.form['fio']
        phone = request.form['phone']
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        if not conn:
            return redirect('/')

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM users WHERE phone = %s OR email = %s",
                    (phone, email)
                )
                existing_user = cursor.fetchone()

                if existing_user:
                    flash('Пользователь с таким телефоном или email уже существует!')
                    return redirect('/register')

                cursor.execute(
                    "INSERT INTO users (fio, phone, email, password, role) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                    (fio, phone, email, password, 'user')
                )
                user_id = cursor.fetchone()['id']
                conn.commit()

                session['user_id'] = user_id
                session['fio'] = fio
                session['email'] = email
                session['phone'] = phone
                session['role'] = 'user'

                flash('Регистрация успешна! Добро пожаловать!')
            return redirect('/glavnaya')
        except Exception as e:
            print(f"Ошибка при регистрации: {e}")
            flash('Произошла ошибка при регистрации', 'error')
            conn.rollback()
        finally:
            conn.close()
    else:
        return render_template('register.html')

@app.route('/login', methods=['POST'])
def login():
    login_data = request.form['login']
    password = request.form['password']
    robot_check = request.form.get('robot')

    if not robot_check:
        flash('Пожалуйста, подтвердите, что вы не робот!')
        return redirect('/')

    conn = get_db_connection()
    if not conn:
        return redirect('/')

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM users WHERE phone = %s OR email = %s",
                (login_data, login_data)
            )
            user = cursor.fetchone()

            if user and user['password'] == password:
                session['user_id'] = user['id']
                session['fio'] = user['fio']
                session['email'] = user['email']
                session['phone'] = user['phone']
                session['role'] = user['role']  # Сохраняем роль

                return redirect('/glavnaya')
            else:
                flash('Неверный логин или пароль!')
    except Exception as e:
        print(f"Ошибка при входе: {e}")
    finally:
        conn.close()

    return redirect('/')

@app.route('/glavnaya')
def glavnaya():
    if 'user_id' not in session:
        flash('Для доступа к этой странице необходимо войти в систему')
        return redirect('/')

    conn = get_db_connection()
    if not conn:
        return redirect('/')

    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT fio, email, phone, role FROM users WHERE id = %s",
                (session['user_id'],)
            )
            user_data = cursor.fetchone()
    except Exception as e:
        print(f"Ошибка загрузки данных пользователя: {e}")
        user_data = None
    finally:
        conn.close()

    # Определяем, показывать ли кнопку экспертизы
    show_expertise_button = (session.get('email') == 'kuzikov06@inbox.ru')

    return render_template('glavnaya.html', user=user_data, show_expertise_button=show_expertise_button)

@app.route('/akk')
def account():
    if 'user_id' not in session:
        flash('Для доступа к странице аккаунта необходимо войти в систему')
        return redirect('/')

    conn = get_db_connection()
    user_data = None
    requests_data = []

    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT fio, email, phone FROM users WHERE id = %s",
                    (session['user_id'],)
                )
                user = cursor.fetchone()
                if user:
                    user_data = {
                'fio': user['fio'],
                'email': user['email'],
                'phone': user['phone']
            }

                cursor.execute(
                    "SELECT r.id, r.request_text, r.status, r.created_at, "
            "COALESCE(resp.response_text, '') as response_text "
            "FROM requests r "
            "LEFT JOIN responses resp ON r.id = resp.request_id "
            "WHERE r.user_id = %s "
            "ORDER BY r.created_at DESC",
            (session['user_id'],)
                )
                requests_data = cursor.fetchall()
        except Exception as e:
            print(f"Ошибка загрузки данных аккаунта: {e}")
        finally:
            conn.close()

    return render_template('akk.html', user=user_data, requests=requests_data)

@app.route('/podat', methods=['GET', 'POST'])
def podat():
    if 'user_id' not in session:
        flash('Для подачи заявки необходимо войти в систему')
        return redirect('/')

    if request.method == 'POST':
        # Получаем данные из формы
        fio = request.form.get('fio', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        request_text = request.form.get('request_text', '').strip()

        # Валидация данных
        if not all([fio, email, phone, request_text]):
            flash('Все поля формы обязательны для заполнения!', 'error')
            return render_template('podat.html', user={
                'fio': fio,
                'email': email,
                'phone': phone
            })

        conn = get_db_connection()
        if not conn:
            flash('Ошибка подключения к базе данных', 'error')
            return redirect('/podat')

        try:
            with conn.cursor() as cursor:
                # Сохраняем заявку в БД
                cursor.execute(
                    "INSERT INTO requests (user_id, fio, email, phone, request_text, status, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (session['user_id'], fio, email, phone, request_text, 'новая', datetime.now())
                )
                result = cursor.fetchone()
                if result is None:
                    raise Exception("Не удалось получить ID созданной заявки")
                request_id = result['id']
                conn.commit()

            # Эти строки выполняются только если try завершился успешно
            flash(f'Заявка успешно отправлена! Номер заявки: #{request_id}')
            return redirect('/akk')  # Перенаправляем на страницу аккаунта
        except Exception as e:
            print(f"Критическая ошибка при сохранении заявки: {e}")
            flash(f'Произошла ошибка при отправке заявки: {str(e)}', 'error')
            try:
                conn.rollback()
            except:
                pass  # Игнорируем ошибки при откате
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass  # Игнорируем ошибки при закрытии

    # Отображаем форму заявки
    user_data = {
        'fio': session.get('fio', ''),
        'email': session.get('email', ''),
        'phone': session.get('phone', '')
    }
    return render_template('podat.html', user=user_data)

@app.route('/expertises')
def expertises():
    """Страница экспертиз — доступна только администратору kuzikov06@inbox.ru"""
    if 'user_id' not in session or session.get('email') != 'kuzikov06@inbox.ru':
        flash('Доступ запрещён: требуется быть администратором (kuzikov06@inbox.ru)')
        return redirect('/glavnaya')

    conn = get_db_connection()
    requests_data = []

    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT r.id, r.fio, r.request_text, r.status, r.created_at, "
            "u.fio as user_fio, COALESCE(resp.response_text, '') as response_text "
            "FROM requests r "
            "JOIN users u ON r.user_id = u.id "
            "LEFT JOIN responses resp ON r.id = resp.request_id "
            "ORDER BY r.created_at DESC"
                )
                requests_data = cursor.fetchall()
        except Exception as e:
            print(f"Ошибка загрузки заявок для экспертизы: {e}")
            flash('Ошибка при загрузке заявок', 'error')
        finally:
            conn.close()

    return render_template('expertises.html', requests=requests_data)

@app.route('/admin/respond/<int:request_id>', methods=['GET', 'POST'])
def admin_respond(request_id):
    """Обработка ответа администратора на заявку"""
    if 'user_id' not in session or session.get('email') != 'kuzikov06@inbox.ru':
        flash('Доступ запрещён: требуется быть администратором (kuzikov06@inbox.ru)')
        return redirect('/glavnaya')

    if request.method == 'POST':
        response_text = request.form.get('response_text', '').strip()

        if not response_text:
            flash('Текст ответа не может быть пустым!', 'error')
            return redirect(f'/admin/respond/{request_id}')

        conn = get_db_connection()
        if not conn:
            flash('Ошибка подключения к базе данных', 'error')
            return redirect(f'/admin/respond/{request_id}')

        try:
            with conn.cursor() as cursor:
                # Сохраняем ответ
                cursor.execute(
                    "INSERT INTO responses (request_id, admin_id, response_text) VALUES (%s, %s, %s)",
                    (request_id, session['user_id'], response_text)
                )

                # Обновляем статус заявки
                cursor.execute(
                    "UPDATE requests SET status = 'обработана' WHERE id = %s",
            (request_id,)
                )
                conn.commit()

                flash('Ответ успешно отправлен! Заявка обновлена.')
                return redirect('/expertises')
        except Exception as e:
            print(f"Ошибка при сохранении ответа: {e}")
            flash(f'Произошла ошибка при отправке ответа: {str(e)}', 'error')
            try:
                conn.rollback()
            except:
                pass
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    # Получаем данные заявки для отображения
    conn = get_db_connection()
    request_data = None

    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT r.*, u.fio as user_fio FROM requests r "
            "JOIN users u ON r.user_id = u.id WHERE r.id = %s",
            (request_id,)
                )
                request_data = cursor.fetchone()
        except Exception as e:
            print(f"Ошибка загрузки заявки: {e}")
        finally:
            conn.close()

    if not request_data:
        flash('Заявка не найдена!', 'error')
        return redirect('/expertises')

    return render_template('admin_respond.html', request=request_data)

@app.route('/logout')
def logout():
    session.clear()
    flash('Вы успешно вышли из системы')
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
