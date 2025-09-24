import io
import json
import pandas as pd
import mysql.connector
import paho.mqtt.client as mqtt
from flask_cors import CORS
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file
from datetime import datetime, timedelta, date
from weather import get_weather_data
from flask_mysqldb import MySQL
from urllib.parse import urlparse
# from datetime import datetime


# ------------------------------------
# APP CONFIG
# ------------------------------------
app = Flask(__name__)
app.secret_key = 'rahasia123'

# Konfigurasi MySQL
app.config.update(
    MYSQL_HOST='localhost',
    MYSQL_USER='admin',
    MYSQL_PASSWORD='admin123',
    MYSQL_DB='ucob'
)
mysql = MySQL(app)

# Dummy login
USER = {
    "username": "admin",
    "password": "admin123"
}

# Lokasi kamera
LOKASI_KAMERA = {
    "Metro Indah Mall": "CAM1",
    "Braga": "CAM2",
    "Kawaluyaan": "CAM3",
    "Dago": "CAM4"
}


# ------------------------------------
# MQTT CONFIG
# ------------------------------------
# MQTT_BROKER = "192.168.5.114"
# MQTT_PORT = 1883
# MQTT_TOPICS = [
#     ("pedestrian/cam1", 0),
#     ("pedestrian/cam2", 0),
#     ("pedestrian/cam3", 0),
#     ("pedestrian/cam4", 0)
# ]
# MQTT_TOPIC = ["pedestrian/cam3","pedestrian/cam2", "pedestrian/cam1", "pedestrian/cam4"]
# latest_data = {
#     cam : {
#         "status": "STOP",
#         "count_middle": 0,
#         "waktu_crossing": 0,
#         "crossing_duration": 0,
#         "total_crossing": 0,
#         "camera": "cam3"  # Tambahkan informasi kamera
#     } for cam in MQTT_TOPIC
# }   # <---- WAJIB ADA

# === Insert ke DB ===
def insert_to_db(jumlah_penyebrang, durasi_penyebrangan, kamera):
    try:
        with app.app_context():   # 🔑 FIX disini
            cur = mysql.connection.cursor()
            waktu = datetime.now()
            query = """
                INSERT INTO data_terkini (waktu, jumlah_penyebrang, durasi_penyebrangan, kamera)
                VALUES (%s, %s, %s, %s)
            """
            cur.execute(query, (waktu, jumlah_penyebrang, durasi_penyebrangan, kamera))
            mysql.connection.commit()
            cur.close()
            print(f"[DB] Disimpan: {waktu}, {jumlah_penyebrang}, {durasi_penyebrangan}, {kamera}")
    except Exception as err:
        print(f"[DB ERROR] {err}")

# === Callback MQTT ===
def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        print(f"[MQTT] Diterima dari {msg.topic}:", payload)

        # 🔑 simpan ke latest_data
        global latest_data

        # lanjut proses simpan DB
        kamera = msg.topic.split("/")[-1]

        if payload != latest_data[msg.topic]:
            latest_data[msg.topic] = payload.copy()
            dur = float(latest_data[msg.topic]["crossing_duration"])
            total = int(latest_data[msg.topic]["total_crossing"])
            if dur > 0 and latest_data[msg.topic]["status"]=="STOP":
                with app.app_context():
                    insert_to_db(total, dur, kamera)
                print(f"[SAVE] {kamera} crossing={total}, dur={dur}")
            else:
                print(f"[SKIP] {kamera} dur={dur}")

    except Exception as e:
        print(f"[MQTT ERROR] {e}")


# Init MQTT
# mqtt_client = mqtt.Client()
# mqtt_client.on_message = on_message
# mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
# mqtt_client.subscribe(MQTT_TOPICS)
# mqtt_client.loop_start()

# ------------------------------------
# ROUTES AUTH
# ------------------------------------
@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        uname = request.form['username']
        pwd = request.form['password']
        if uname == USER['username'] and pwd == USER['password']:
            session['user'] = uname
            return redirect(url_for('index'))
        return render_template('login2.html', error="Username atau password salah")
    return render_template('login2.html')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))

# ------------------------------------
# ROUTE HALAMAN
# ------------------------------------
@app.route('/index')
def index():
    return render_template('index.html', LOKASI_KAMERA=LOKASI_KAMERA)


WeatherLoc={
    "Metro Indah Mall" : [-6.943813, 107.642165],
    "Braga" :	[-6.917464, 107.609348],
    "Kawaluyaan" : [-6.926922, 107.650837],
    "Dago":[-6.883070, 107.613317]
}
@app.route('/dashboard/<lokasi>')
def dashboard(lokasi):
    if 'user' not in session:
        return redirect(url_for('login'))
    weather = get_weather_data(WeatherLoc[lokasi][0],WeatherLoc[lokasi][1])
    kamera = LOKASI_KAMERA.get(lokasi, lokasi)

    # kirim tanggal sekarang ke template
    today_str = datetime.now().strftime('%d %B %Y')

    return render_template(
        'dashboard.html',
        lokasi=lokasi,
        kamera=kamera,
        weather=weather,
        today=today_str
    )
@app.route('/rekap/<lokasi>')
def rekap(lokasi):
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('rekaptesv2.html', lokasi=lokasi)

@app.route('/test-harian')
def test_harian():
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('test_harian.html')

# ------------------------------------
# API STATUS + DASHBOARD
# ------------------------------------
@app.route('/get_status')
def get_status():
    kamera = request.args.get("cam")  # contoh: Metro Indah Mall
    kamera = LOKASI_KAMERA.get(kamera).lower()  # hasil: cam1 / cam2 / dst

    cam = latest_data.get("pedestrian/" + kamera, {})  # aman walau kosong

    return jsonify({
        "status": cam.get("status", "UNKNOWN"),
        "count_middle": cam.get("count_middle", 0),
        "crossing_duration": int(cam.get("waktu_crossing") or 0),
    })

@app.route('/total_penyebrang')
def total_penyebrang():
    kamera = request.args.get("cam")
    kamera = LOKASI_KAMERA.get(kamera).lower()

    cursor = mysql.connection.cursor()
    query = """
        SELECT SUM(jumlah_penyebrang), AVG(durasi_penyebrangan)
        FROM data_terkini
        WHERE DATE(waktu) = %s AND kamera = %s
    """
    today = date.today()
    cursor.execute(query, (today, kamera))
    result = cursor.fetchone()
    cursor.close()

    total = result[0] if result[0] is not None else 0
    dur = round(result[1], 2) if result[1] is not None else 0  # <-- dibulatkan 2 angka

    return jsonify({"total_penyebrang": total, "avgdur": dur})

@app.route('/jam_sibuk')
def jam_sibuk():
    lokasi = request.args.get('cam')
    kamera_code = LOKASI_KAMERA.get(lokasi, lokasi)

    cur = mysql.connection.cursor()
    query = """
        SELECT jam
        FROM rekap_harian
        WHERE kamera = %s
          AND tanggal = CURDATE()
          AND jam_sibuk = 'YA'
        ORDER BY total_crossing DESC
        LIMIT 1
    """
    cur.execute(query, (kamera_code,))
    row = cur.fetchone()
    cur.close()

    if not row:
        return jsonify({"jam_sibuk": []})

    jam = row[0]
    jam_str = f"{jam:02d}:00"
    return jsonify({"jam_sibuk": [jam_str]})

# @app.route('/rekap-harian/<lokasi>')
# def rekap_harian_page(lokasi):
#     if 'user' not in session:
#         return redirect(url_for('login'))
#     if lokasi not in LOKASI_KAMERA:
#         return "Lokasi tidak ditemukan", 404
#     return render_template('chartdasboard.html', lokasi=lokasi)


# @app.route('/api/dashboard-summary/<lokasi>')
# def dashboard_summary(lokasi):
#     kamera = LOKASI_KAMERA.get(lokasi)
#     if not kamera:
#         return jsonify({"error": "Lokasi tidak ditemukan"}), 404

#     today_str = datetime.now().strftime('%Y-%m-%d')
#     cur = mysql.connection.cursor()

#     # --- Summary ---
#     cur.execute("""
#         SELECT SUM(total_crossing) AS total_crossing,
#                AVG(total_durasi) AS avg_duration
#         FROM rekap_harian
#         WHERE tanggal = %s AND kamera = %s
#     """, (today_str, kamera))
#     total_crossing, avg_duration = cur.fetchone() or (0, 0)
#     summary = {
#         'total_crossing': total_crossing or 0,
#         'avg_duration': round(avg_duration) if avg_duration else 0
#     }

#     cur.execute("""
#         SELECT jam, total_crossing
#         FROM rekap_harian
#         WHERE tanggal = %s AND kamera = %s
#         ORDER BY total_crossing DESC
#         LIMIT 1
#     """, (today_str, kamera))
#     peak = cur.fetchone()
#     summary['peak_hour'] = (
#         f"{peak[0]:02d}:00-{(peak[0] + 1) % 24:02d}:00" if peak else "Tidak ada data"
#     )
#     summary['lokasi'] = lokasi

#     # --- Data chart ---
#     cur.execute("""
#         SELECT jam, total_crossing, jam_sibuk
#         FROM rekap_harian
#         WHERE tanggal = %s AND kamera = %s
#         ORDER BY jam ASC
#     """, (today_str, kamera))
#     chart_data = [
#         {'jam': r[0], 'total_crossing': r[1], 'jam_sibuk': r[2]}
#         for r in cur.fetchall()
#     ]

#     cur.close()

#     return jsonify({
#         "summary": summary,
#         "chart": chart_data
#     })


@app.route('/api/index_stats')
def index_stats():
    cur = mysql.connection.cursor()

    # 🔄 bikin reverse dict (CAM1 -> "Metro Indah Mall")
    kamera_to_lokasi = {v.upper(): k for k, v in LOKASI_KAMERA.items()}

    # total lokasi
    cur.execute("SELECT COUNT(DISTINCT kamera) FROM data_terkini")
    total_lokasi = cur.fetchone()[0] or 0
    total_kamera = total_lokasi

    # Lokasi terpadat hari ini
    cur.execute("""
        SELECT kamera, SUM(jumlah_penyebrang) AS total_cross
        FROM data_terkini
        WHERE DATE(waktu) = CURDATE()
        GROUP BY kamera
        ORDER BY total_cross DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    lokasi_terpadat = kamera_to_lokasi.get(row[0].upper(), row[0]) if row else "-"

    # Lokasi tidak terpadat hari ini
    cur.execute("""
        SELECT kamera, SUM(jumlah_penyebrang) AS total_cross
        FROM data_terkini
        WHERE DATE(waktu) = CURDATE()
        GROUP BY kamera
        ORDER BY total_cross ASC
        LIMIT 1
    """)
    row = cur.fetchone()
    lokasi_tidak_terpadat = kamera_to_lokasi.get(row[0].upper(), row[0]) if row else "-"

    cur.close()

    return jsonify({
        "total_lokasi": total_lokasi,
        "total_kamera": total_kamera,
        "lokasi_terpadat": lokasi_terpadat,
        "lokasi_tidak_terpadat": lokasi_tidak_terpadat
})
# ------------------- API REKAP -------------------
@app.route('/api/harian')
def api_harian():
    lokasi = request.args.get('lokasi')
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return jsonify({"error": "Lokasi tidak ditemukan"}), 404

    # default tanggal = hari ini
    tanggal = request.args.get('tanggal', datetime.now().strftime('%Y-%m-%d'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT 
            HOUR(waktu) AS jam,
            SUM(jumlah_penyebrang) AS total_crossing,
            CASE 
                WHEN SUM(jumlah_penyebrang) > 0 
                THEN SUM(durasi_penyebrangan * jumlah_penyebrang) / SUM(jumlah_penyebrang)
                ELSE 0 
            END AS avg_durasi,
            SUM(durasi_penyebrangan * jumlah_penyebrang) AS total_durasi
        FROM data_terkini
        WHERE DATE(waktu) = %s AND kamera = %s
        GROUP BY HOUR(waktu)
        ORDER BY HOUR(waktu)
    """, (tanggal, kamera))
    rows = cur.fetchall()
    cur.close()

    data = []
    for row in rows:
        jam_int = row[0]               # contoh: 10
        jam_str = f"{jam_int:02d}.00"  # jadi "10.00"
        data.append({
            'jam': jam_str,
            'total_crossing': row[1],
            'avg_durasi': float(row[2]),   # rata-rata per orang
            'total_durasi': row[3]
        })

    return jsonify(data)
@app.route('/api/mingguan')
def api_mingguan():
    lokasi = request.args.get('lokasi')
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return jsonify({"error": "Lokasi tidak ditemukan"}), 404

    tanggal_str = request.args.get('tanggal', datetime.now().strftime('%Y-%m-%d'))
    tanggal = datetime.strptime(tanggal_str, '%Y-%m-%d')
    start_week = tanggal - timedelta(days=tanggal.weekday())
    end_week = start_week + timedelta(days=6)

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT hari, total_crossing, jam_tersibuk, total_durasi, tanggal
        FROM rekap_summary 
        WHERE tanggal BETWEEN %s AND %s 
          AND tipe_rekap = 'mingguan' 
          AND kamera = %s
        ORDER BY FIELD(hari, 'Senin','Selasa','Rabu','Kamis','Jumat','Sabtu','Minggu')
    """, (start_week.date(), end_week.date(), kamera))
    rows = cur.fetchall()
    cur.close()

    return jsonify([
        {'hari': row[0], 'total_crossing': row[1], 'jam_tersibuk': row[2] or 0, 'total_durasi': row[3], 'tanggal': row[4]} 
        for row in rows
    ])

@app.route('/api/bulanan')
def api_bulanan():
    lokasi = request.args.get('lokasi')
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return jsonify({"error": "Lokasi tidak ditemukan"}), 404

    bulan = request.args.get('tanggal', datetime.now().strftime('%Y-%m'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT tanggal, total_crossing, jam_tersibuk, total_durasi
        FROM rekap_summary
        WHERE DATE_FORMAT(tanggal, '%%Y-%%m') = %s
          AND tipe_rekap = 'bulanan' 
          AND kamera = %s
        ORDER BY tanggal
    """, (bulan, kamera))
    rows = cur.fetchall()
    cur.close()

    return jsonify([
        {'tanggal': row[0].strftime('%Y-%m-%d'), 'total_crossing': row[1], 'jam_tersibuk': row[2] or 0, 'total_durasi': row[3]} 
        for row in rows
    ])

# === API CUSTOM (GET) ===
@app.route('/api/custom', methods=['GET'])
def api_custom_get():
    lokasi = request.args.get('lokasi')
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return jsonify({"error": "Lokasi tidak ditemukan"}), 404

    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT tanggal, SUM(total_crossing), SUM(total_durasi), MAX(jam_tersibuk)
        FROM rekap_summary
        WHERE tipe_rekap = 'bulanan'
        AND kamera = %s
        AND tanggal BETWEEN %s AND %s
        GROUP BY tanggal
        ORDER BY tanggal
    """, (kamera, start_date, end_date))
    rows = cur.fetchall()
    cur.close()

    return jsonify([
        {
            'tanggal': row[0].strftime('%Y-%m-%d'),
            'total_crossing': row[1],
            'total_durasi': row[2],
            'jam_tersibuk': row[3] or 0
        } 
        for row in rows
    ])

# index api
@app.route('/api/index-summary')
def index_summary():
    today = date.today()
    cur = mysql.connection.cursor()

    # 1. Jumlah kamera (dari master daftar_kamera)
    cur.execute("SELECT COUNT(*) FROM rekap_harian")
    jumlah_kamera = cur.fetchone()[0] or 0
    jumlah_lokasi = jumlah_kamera

    # 2. Total crossing hari ini
    cur.execute("""
        SELECT SUM(total_crossing) 
        FROM rekap_harian
        WHERE tanggal = %s
    """, (today,))
    total_crossing = cur.fetchone()[0] or 0

    # 4. Jam sibuk (ambil jam yang jam_sibuk = 'ya')
    cur.execute("""
        SELECT jam
        FROM rekap_harian
        WHERE tanggal = %s AND jam_sibuk = 'ya'
    """, (today,))
    jam_sibuk_rows = cur.fetchall()
    jam_sibuk = [row[0] for row in jam_sibuk_rows] if jam_sibuk_rows else []

    cur.close()

    return jsonify({
        "jumlah_kamera": jumlah_kamera,
        "jumlah_lokasi": jumlah_lokasi,
        "total_crossing": total_crossing,
        "jam_sibuk": jam_sibuk
    })

# === API CUSTOM (POST untuk filter dashboard) ===
@app.route("/api/custom", methods=["POST"])
def api_custom_post():
    data = request.get_json()
    mode = data.get("mode")
    lokasi = data.get("lokasi")   # <<-- ambil lokasi
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return jsonify({"error": "Lokasi tidak ditemukan"}), 404

    cur = mysql.connection.cursor()

    query = ""
    params = []

    if mode == "tahun":
        query = """
            SELECT MONTH(waktu) as label, SUM(jumlah_penyebrang) as total_crossing
            FROM data_terkini
            WHERE YEAR(waktu)=%s AND kamera=%s
            GROUP BY MONTH(waktu)
        """
        params = [data["tahun"], kamera]

    elif mode == "bulan":
        query = """
            SELECT DAY(waktu) as label, SUM(jumlah_penyebrang) as total_crossing
            FROM data_terkini
            WHERE YEAR(waktu)=%s AND MONTH(waktu)=%s AND kamera=%s
            GROUP BY DAY(waktu)
        """
        params = [data["tahun"], data["bulan"], kamera]

    elif mode == "minggu":
        query = """
            SELECT DATE(waktu) as label, SUM(jumlah_penyebrang) as total_crossing
            FROM data_terkini
            WHERE DATE(waktu) BETWEEN %s AND %s AND kamera=%s
            GROUP BY DATE(waktu)
        """
        params = [data["start_date"], data["end_date"], kamera]

    elif mode == "hari":
        query = """
            SELECT HOUR(waktu) as label, SUM(jumlah_penyebrang) as total_crossing
            FROM data_terkini
            WHERE DATE(waktu)=%s AND kamera=%s
            GROUP BY HOUR(waktu)
        """
        params = [data["tanggal"], kamera]

    elif mode == "jam":
        query = """
            SELECT MINUTE(waktu) as label, SUM(jumlah_penyebrang) as total_crossing
            FROM data_terkini
            WHERE DATE(waktu)=%s AND HOUR(waktu)=%s AND kamera=%s
            GROUP BY MINUTE(waktu)
        """
        params = [data["tanggal"], data["jam"], kamera]

    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()

    labels = [str(r[0]) for r in rows]
    total_crossing = [r[1] for r in rows]

    jam_sibuk = None
    if rows:
        max_row = max(rows, key=lambda r: r[1])
        jam_sibuk = str(max_row[0])

    return jsonify({
        "labels": labels,
        "total_crossing": total_crossing,
        "jam_sibuk": jam_sibuk
    })
@app.route('/api/rekap/custom/<lokasi>', methods=['POST'])
def rekap_custom_api(lokasi):
    try:
        data = request.get_json()
        print("Data yang diterima:", data)
        
        if not data:
            return jsonify({"error": "Permintaan tidak memiliki format JSON yang valid"}), 400

        kamera = LOKASI_KAMERA.get(lokasi)
        if not kamera:
            return jsonify({"error": "Lokasi tidak ditemukan"}), 404

        start_date = data.get('start_date')
        end_date = data.get('end_date')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        days = data.get('days', [])
        start_month = data.get('start_month')
        end_month = data.get('end_month')
        start_year = data.get('start_year')
        end_year = data.get('end_year')

        # --- Buat query dinamis ---
        query = """
            SELECT tanggal, jam, total_crossing, total_durasi, jam_sibuk
            FROM rekap_harian
            WHERE kamera = %s
        """
        params = [kamera]
        
        # Filter berdasarkan tanggal
        if start_date and end_date:
            query += " AND tanggal BETWEEN %s AND %s"
            params.extend([start_date, end_date])

        # Filter berdasarkan waktu (jam)
        if start_time and end_time:
            query += " AND jam BETWEEN %s AND %s"
            params.extend([start_time, end_time])

        # Filter berdasarkan hari
        if days:
            day_map = {'Senin': 2, 'Selasa': 3, 'Rabu': 4, 'Kamis': 5, 'Jumat': 6, 'Sabtu': 7, 'Minggu': 1}
            day_numbers = [day_map[d] for d in days if d in day_map]
            
            if day_numbers:
                day_placeholders = ', '.join(['%s'] * len(day_numbers))
                query += f" AND DAYOFWEEK(tanggal) IN ({day_placeholders})"
                params.extend(day_numbers)

        # Filter berdasarkan bulan
        if start_month and end_month:
            # Pastikan bulan dalam format angka (1-12)
            query += " AND MONTH(tanggal) BETWEEN %s AND %s"
            params.extend([start_month, end_month])

        # Filter berdasarkan tahun
        if start_year and end_year:
            query += " AND YEAR(tanggal) BETWEEN %s AND %s"
            params.extend([start_year, end_year])

        query += " ORDER BY tanggal, jam"

        cur = mysql.connection.cursor()
        cur.execute(query, tuple(params))
        rows = cur.fetchall()

        if not rows:
            return jsonify({"warn": "datakosong"})

        columns = [desc[0] for desc in cur.description]
        result = [dict(zip(columns, row)) for row in rows]
        cur.close()
        query = """
            SELECT
                DATE(waktu) AS tanggal,
                HOUR(waktu) AS jam,
                AVG(jumlah_penyebrang) AS rata_rata_penyebrang,
                AVG(durasi_penyebrangan) AS rata_rata_durasi
            FROM data_terkini
            WHERE
                kamera = %s 
            GROUP BY
                tanggal, jam
            ORDER BY
                tanggal, jam;
        """
        params = [kamera]
        cur2 = mysql.connection.cursor()
        cur2.execute(query, tuple(params))
        rows = cur2.fetchall()
        if not rows:
            return jsonify({"warn": "datakosong"})
        columns2 = [desc[0] for desc in cur2.description]
        avg_data = [dict(zip(columns2, row)) for row in rows]
        # Buat dict untuk avg_data
        avg_dict = {(row['tanggal'], row['jam']): row for row in avg_data}

        # Gabung ke result
        for row in result:
            key = (row['tanggal'], row['jam'])
            if key in avg_dict:
                row.update(avg_dict[key])  # tambahin rata-rata ke row

        cur2.close()
        return jsonify({"success": True, "data": result})

    except Exception as e:
        print(f"Error pada rekap_custom_api: {e}")
        return jsonify({"error": "Terjadi kesalahan pada server"}), 500


# ------------------------------------
# EXPORT EXCEL
# ------------------------------------
def export_to_excel(data, columns, filename, sheet_name='Sheet1'):
    df = pd.DataFrame(data, columns=columns)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name=filename, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/export/harian/<lokasi>')
def export_harian_excel(lokasi):
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return "Lokasi tidak ditemukan", 404

    tanggal = request.args.get('tanggal', datetime.now().strftime('%Y-%m-%d'))
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT jam, total_crossing, jam_sibuk, total_durasi 
        FROM rekap_harian 
        WHERE tanggal = %s AND kamera = %s
        ORDER BY jam
    """, (tanggal, kamera))
    rows = cur.fetchall()
    print("data_to_excel"+str(rows))
    cur.close()
    return export_to_excel(rows, ['Jam', 'Total Crossing', 'Jam Sibuk', 'Total Durasi'], f"rekap_harian_{lokasi}_{tanggal}.xlsx", 'Rekap Harian')

@app.route('/export/mingguan/<lokasi>')
def export_mingguan_excel(lokasi):
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return "Lokasi tidak ditemukan", 404

    tanggal_str = request.args.get('tanggal', datetime.now().strftime('%Y-%m-%d'))
    tanggal = datetime.strptime(tanggal_str, '%Y-%m-%d')
    start_week = tanggal - timedelta(days=tanggal.weekday())
    end_week = start_week + timedelta(days=6)

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT hari, total_crossing, jam_tersibuk, total_durasi 
        FROM rekap_summary 
        WHERE tanggal BETWEEN %s AND %s 
          AND tipe_rekap = 'mingguan' 
          AND kamera = %s
        ORDER BY FIELD(hari, 'Senin','Selasa','Rabu','Kamis','Jumat','Sabtu','Minggu')
    """, (start_week.date(), end_week.date(), kamera))
    rows = cur.fetchall()
    cur.close()
    return export_to_excel(rows, ['Hari', 'Total Crossing', 'Jam Tersibuk', 'Total Durasi'], f"rekap_mingguan_{lokasi}_{start_week.strftime('%Y%m%d')}_to_{end_week.strftime('%Y%m%d')}.xlsx", 'Rekap Mingguan')

@app.route('/export/bulanan/<lokasi>')
def export_bulanan_excel(lokasi):
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return "Lokasi tidak ditemukan", 404

    bulan = request.args.get('tanggal', datetime.now().strftime('%Y-%m'))
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT tanggal, total_crossing, jam_tersibuk, total_durasi
        FROM rekap_summary
        WHERE DATE_FORMAT(tanggal, '%%Y-%%m') = %s
          AND tipe_rekap = 'bulanan' 
          AND kamera = %s
        ORDER BY tanggal
    """, (bulan, kamera))
    rows = cur.fetchall()
    cur.close()
    return export_to_excel(rows, ['Tanggal', 'Total Crossing', 'Jam Tersibuk', 'Total Durasi'], f"rekap_bulanan_{lokasi}_{bulan.replace('-', '')}.xlsx", 'Rekap Bulanan')

@app.route('/export/custom/<lokasi>')
def export_custom_excel(lokasi):
    print("DEBUG URL:", request.url)
    print("DEBUG ARGS:", request.args)
    kamera = LOKASI_KAMERA.get(lokasi)
    if not kamera:
        return "Lokasi tidak ditemukan", 404

    # Ambil parameter start dan end date dari query string
    start_date = request.args.get('start')
    end_date = request.args.get('end')

    if not start_date or not end_date:
        return "Parameter start dan end wajib diisi", 400

    try:
        start = datetime.strptime(start_date, '%Y-%m-%d')
        end = datetime.strptime(end_date, '%Y-%m-%d')
    except ValueError:
        return "Format tanggal salah. Gunakan YYYY-MM-DD", 400

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT tanggal, total_crossing, jam_tersibuk, total_durasi
        FROM rekap_summary
        WHERE tanggal BETWEEN %s AND %s
          AND tipe_rekap = 'bulanan' -- atau sesuaikan jika tipenya bukan bulanan
          AND kamera = %s
        ORDER BY tanggal
    """, (start.date(), end.date(), kamera))
    rows = cur.fetchall()
    cur.close()

    filename = f"rekap_custom_{lokasi}_{start.strftime('%Y%m%d')}_to_{end.strftime('%Y%m%d')}.xlsx"
    return export_to_excel(rows, ['Tanggal', 'Total Crossing', 'Jam Tersibuk', 'Total Durasi'], filename, 'Rekap Custom')

@app.route("/info")
def info():
    # render_template cari file di folder "templates/info.html"
    referer = request.headers.get("Referer", "")
    page_name = "unknown"

    if referer:
        path = urlparse(referer).path  # ambil path dari referer
        # Contoh: "/" atau "/dashboard" atau "/lokasi/xyz"
        if path == "/":
            page_name = "index"
        else:
            page_name = path.strip("/")  # buang "/" depan belakang, misal "dashboard" / "lokasi/xyz"
    return render_template("info.html", page_name=page_name)

# (API harian, mingguan, bulanan, custom, export Excel lo taruh sama persis kayak versi yang udah lo kasih tadi)  
# @app.route('/api/rekap2/custom/<lokasi>', methods=['POST'])
# def rekap_custom_api2(lokasi):
#     try:
#         data = request.get_json()
#         print("Data yang diterima:", data)
        
#         if not data:
#             return jsonify({"error": "Permintaan tidak memiliki format JSON yang valid"}), 400

#         kamera = LOKASI_KAMERA.get(lokasi)
#         if not kamera:
#             return jsonify({"error": "Lokasi tidak ditemukan"}), 404

#         start_date = data.get('start_date')
#         end_date = data.get('end_date')
#         start_time = data.get('start_time')
#         end_time = data.get('end_time')
#         days = data.get('days', [])
#         start_month = data.get('start_month')
#         end_month = data.get('end_month')
#         start_year = data.get('start_year')
#         end_year = data.get('end_year')

#         # --- Buat query dinamis ---
#         query = """
#             SELECT tanggal, jam, total_crossing, total_durasi, jam_sibuk
#             FROM rekap_harian
#             WHERE kamera = %s
#         """
#         params = [kamera]
        
#         if start_date and end_date:
#             query += " AND tanggal BETWEEN %s AND %s"
#             params.extend([start_date, end_date])

#         if start_time and end_time:
#             query += " AND jam BETWEEN %s AND %s"
#             params.extend([start_time, end_time])

#         if days:
#             day_map = {'Senin': 2, 'Selasa': 3, 'Rabu': 4, 'Kamis': 5, 'Jumat': 6, 'Sabtu': 7, 'Minggu': 1}
#             day_numbers = [day_map[d] for d in days if d in day_map]
#             if day_numbers:
#                 placeholders = ','.join(['%s'] * len(day_numbers))
#                 query += f" AND DAYOFWEEK(tanggal) IN ({placeholders})"
#                 params.extend(day_numbers)

#         if start_month and end_month:
#             query += " AND MONTH(tanggal) BETWEEN %s AND %s"
#             params.extend([start_month, end_month])

#         if start_year and end_year:
#             query += " AND YEAR(tanggal) BETWEEN %s AND %s"
#             params.extend([start_year, end_year])

#         query += " ORDER BY tanggal, jam"

#         cur = mysql.connection.cursor()
#         cur.execute(query, tuple(params))
#         rows = cur.fetchall()
#         columns = [desc[0] for desc in cur.description]
#         result = [dict(zip(columns, row)) for row in rows]
#         cur.close()

#         if not rows:
#             return jsonify({"warn": "datakosong"})

#         return jsonify({"success": True, "data": result})

#     except Exception as e:
#         print(f"Error pada rekap_custom_api: {e}")
#         return jsonify({"error": "Terjadi kesalahan pada server"}), 500
@app.route('/api/rekap2/custom/<lokasi>', methods=['POST'])
def rekap_custom_api2(lokasi):
    try:
        data = request.get_json()
        print("Data yang diterima:", data)
        
        if not data:
            return jsonify({"error": "Permintaan tidak memiliki format JSON yang valid"}), 400

        kamera = LOKASI_KAMERA.get(lokasi)
        if not kamera:
            return jsonify({"error": "Lokasi tidak ditemukan"}), 404

        start_date = data.get('start_date')
        end_date = data.get('end_date')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        days = data.get('days', [])
        start_month = data.get('start_month')
        end_month = data.get('end_month')
        start_year = data.get('start_year')
        end_year = data.get('end_year')
        periode = data.get("mode")
        months = data.get("months")
        print(periode)
        # # --- Query utama dari rekap_harian ---
        # query = """
        #     SELECT tanggal, jam, total_crossing, total_durasi, jam_sibuk
        #     FROM rekap_harian
        #     WHERE kamera = %s
        # """
        # params = [kamera]
        
        # # Filter tanggal
        # if start_date and end_date:
        #     query += " AND tanggal BETWEEN %s AND %s"
        #     params.extend([start_date, end_date])

        # # Filter waktu (jam)
        # if start_time and end_time:
        #     query += " AND jam BETWEEN %s AND %s"
        #     params.extend([start_time, end_time])

        # # Filter hari
        # if days:
        #     day_map = {'Senin': 2, 'Selasa': 3, 'Rabu': 4, 'Kamis': 5, 'Jumat': 6, 'Sabtu': 7, 'Minggu': 1}
        #     day_numbers = [day_map[d] for d in days if d in day_map]
        #     if day_numbers:
        #         placeholders = ','.join(['%s'] * len(day_numbers))
        #         query += f" AND DAYOFWEEK(tanggal) IN ({placeholders})"
        #         params.extend(day_numbers)

        # # Filter bulan
        # if start_month and end_month:
        #     query += " AND MONTH(tanggal) BETWEEN %s AND %s"
        #     params.extend([start_month, end_month])

        # # Filter tahun
        # if start_year and end_year:
        #     query += " AND YEAR(tanggal) BETWEEN %s AND %s"
        #     params.extend([start_year, end_year])

        # query += " ORDER BY tanggal, jam"
                # === CASE: filter per bulan (rekap mingguan) ===
        if periode== "bulan" :
            if months:
                query = """
                    SELECT 
                        YEAR(tanggal) AS tahun,
                        MONTH(tanggal) AS bulan,
                        WEEK(tanggal, 1) AS minggu,
                        SUM(total_crossing) AS total_crossing,
                        SUM(total_durasi) AS total_durasi,
                        MAX(jam_sibuk) AS jam_sibuk
                    FROM rekap_harian
                    WHERE kamera = %s
                    AND MONTH(tanggal) BETWEEN %s AND %s
                    AND YEAR(tanggal) = %s
                    GROUP BY tahun, bulan, minggu
                    ORDER BY tahun, bulan, minggu
                """
                params = [kamera, months, months, start_year]
                query_avg = """
                    SELECT
                        YEAR(waktu) AS tahun,
                        MONTH(waktu) AS bulan,
                        WEEK(waktu, 1) AS minggu,
                        AVG(jumlah_penyebrang) AS rata_rata_penyebrang,
                        AVG(durasi_penyebrangan) AS rata_rata_durasi
                    FROM data_terkini
                    WHERE kamera = %s
                    AND MONTH(waktu) BETWEEN %s AND %s
                    AND YEAR(waktu) = %s
                    GROUP BY tahun, bulan, minggu
                    ORDER BY tahun, bulan,minggu
                """
                params_avg = [kamera, months, months, start_year]
            else:
                query = """
                    SELECT 
                        YEAR(tanggal) AS tahun,
                        MONTH(tanggal) AS bulan,
                        WEEK(tanggal, 1) AS minggu,
                        SUM(total_crossing) AS total_crossing,
                        SUM(total_durasi) AS total_durasi,
                        MAX(jam_sibuk) AS jam_sibuk
                    FROM rekap_harian
                    WHERE kamera = %s
                    AND MONTH(tanggal) BETWEEN %s AND %s
                    AND YEAR(tanggal) = %s
                    GROUP BY tahun, bulan, minggu
                    ORDER BY tahun, bulan, minggu
                """
                params = [kamera, start_month, end_month, start_year]
                query_avg = """
                    SELECT
                        YEAR(waktu) AS tahun,
                        MONTH(waktu) AS bulan,
                        WEEK(waktu, 1) AS minggu,
                        AVG(jumlah_penyebrang) AS rata_rata_penyebrang,
                        AVG(durasi_penyebrangan) AS rata_rata_durasi
                    FROM data_terkini
                    WHERE kamera = %s
                    AND MONTH(waktu) BETWEEN %s AND %s
                    AND YEAR(waktu) = %s
                    GROUP BY tahun, bulan, minggu
                    ORDER BY tahun, bulan,minggu
                """
                params_avg = [kamera, start_month, end_month, start_year]
            cur = mysql.connection.cursor()
            cur.execute(query, tuple(params))
            rows = cur.fetchall()

            if not rows:
                return jsonify({"warn": "datakosong"})

            columns = [desc[0] for desc in cur.description]
            result = [dict(zip(columns, row)) for row in rows]
            cur.close()

            # --- Query rata-rata crossing & durasi dari data_terkini ---
            

            cur2 = mysql.connection.cursor()
            cur2.execute(query_avg, tuple(params_avg))
            rows_avg = cur2.fetchall()
            columns2 = [desc[0] for desc in cur2.description]
            avg_data = [dict(zip(columns2, row)) for row in rows_avg]
            cur2.close()

            # Buat dict agar bisa digabung
            avg_dict = {(row['tahun'], row['minggu']): row for row in avg_data}

            for row in result:
                key = (row['tahun'], row['minggu'])
                if key in avg_dict:
                    row.update(avg_dict[key])

            return jsonify({"success": True, "data": result})


        # === CASE: filter per tahun (rekap bulanan) ===
        elif start_year and end_year:
            query = """
                SELECT 
                    YEAR(tanggal) AS tahun,
                    MONTH(tanggal) AS bulan,
                    SUM(total_crossing) AS total_crossing,
                    SUM(total_durasi) AS total_durasi,
                    MAX(jam_sibuk) AS jam_sibuk
                FROM rekap_harian
                WHERE kamera = %s
                  AND YEAR(tanggal) BETWEEN %s AND %s
                GROUP BY tahun, bulan
                ORDER BY tahun, bulan
            """
            params = [kamera, start_year, end_year]

            cur = mysql.connection.cursor()
            cur.execute(query, tuple(params))
            rows = cur.fetchall()

            if not rows:
                return jsonify({"warn": "datakosong"})

            columns = [desc[0] for desc in cur.description]
            result = [dict(zip(columns, row)) for row in rows]
            cur.close()

            # --- Query rata-rata crossing & durasi dari data_terkini ---
            query_avg = """
                SELECT
                    YEAR(waktu) AS tahun,
                    MONTH(waktu) AS bulan,
                    AVG(jumlah_penyebrang) AS rata_rata_penyebrang,
                    AVG(durasi_penyebrangan) AS rata_rata_durasi
                FROM data_terkini
                WHERE kamera = %s
                AND YEAR(waktu) BETWEEN %s AND %s
                GROUP BY tahun, bulan
                ORDER BY tahun, bulan
            """
            params_avg = [kamera, start_year, end_year]

            cur2 = mysql.connection.cursor()
            cur2.execute(query_avg, tuple(params_avg))
            rows_avg = cur2.fetchall()
            columns2 = [desc[0] for desc in cur2.description]
            avg_data = [dict(zip(columns2, row)) for row in rows_avg]
            cur2.close()

            # Buat dict agar bisa digabung
            avg_dict = {(row['tahun'], row['bulan']): row for row in avg_data}

            # Gabungkan rata-rata ke result
            for row in result:
                key = (row['tahun'], row['bulan'])
                if key in avg_dict:
                    row.update(avg_dict[key])

            return jsonify({"success": True, "data": result})

        # === CASE: default (harian/jam detail) ===
        else:
            query = """
                SELECT tanggal, jam, total_crossing, total_durasi, jam_sibuk
                FROM rekap_harian
                WHERE kamera = %s
            """
            params = [kamera]

            if start_date and end_date:
                query += " AND tanggal BETWEEN %s AND %s"
                params.extend([start_date, end_date])

            if start_time and end_time:
                query += " AND jam BETWEEN %s AND %s"
                params.extend([start_time, end_time])
            # Filter bulan (kalau ada)
            if start_month and end_month:
                query += " AND MONTH(tanggal) BETWEEN %s AND %s"
                params.extend([int(start_month), int(end_month)])
            if start_year:
                print(start_year)
                query += " AND YEAR(tanggal) = %s"
                params.append(int(start_year))

            if days:
                day_map = {'Senin': 2, 'Selasa': 3, 'Rabu': 4, 'Kamis': 5, 'Jumat': 6, 'Sabtu': 7, 'Minggu': 1}
                day_numbers = [day_map[d] for d in days if d in day_map]
                if day_numbers:
                    placeholders = ','.join(['%s'] * len(day_numbers))
                    query += f" AND DAYOFWEEK(tanggal) IN ({placeholders})"
                    params.extend(day_numbers)

            query += " ORDER BY tanggal, jam"

            cur = mysql.connection.cursor()
            cur.execute(query, tuple(params))
            rows = cur.fetchall()

            if not rows:
                return jsonify({"warn": "datakosong"})

            columns = [desc[0] for desc in cur.description]
            result = [dict(zip(columns, row)) for row in rows]
            cur.close()

            # --- Query rata-rata crossing & durasi dari data_terkini ---
            query_avg = """
                SELECT
                    DATE(waktu) AS tanggal,
                    HOUR(waktu) AS jam,
                    AVG(jumlah_penyebrang) AS rata_rata_penyebrang,
                    AVG(durasi_penyebrangan) AS rata_rata_durasi
                FROM data_terkini
                WHERE kamera = %s
                GROUP BY tanggal, jam
                ORDER BY tanggal, jam
            """
            params_avg = [kamera]

            cur2 = mysql.connection.cursor()
            cur2.execute(query_avg, tuple(params_avg))
            rows_avg = cur2.fetchall()
            columns2 = [desc[0] for desc in cur2.description]
            avg_data = [dict(zip(columns2, row)) for row in rows_avg]
            cur2.close()

            # Buat dict agar bisa digabung
            avg_dict = {(row['tanggal'], row['jam']): row for row in avg_data}

            # Gabungkan rata-rata ke result
            for row in result:
                key = (row['tanggal'], row['jam'])
                if key in avg_dict:
                    row.update(avg_dict[key])

            return jsonify({"success": True, "data": result})

    except Exception as e:
        print(f"Error pada rekap_custom_api: {e}")
        return jsonify({"error": "Terjadi kesalahan pada server"}), 500

# ------------------------------------
# FORCE (publish ke MQTT)
# ------------------------------------
@app.route('/force')
def force():
    topic = request.args.get("topic")
    msg = request.args.get("msg")
    topic = LOKASI_KAMERA.get(topic).lower()
    print("Lokasi Force: "+topic+" msg: "+msg)

    result = mqtt_client.publish('force/'+topic, msg)
    if result[0] == 0:
        print("[FORCE] Publish OK")
    else:
        print("[FORCE] Publish gagal")
    return "OK", 200

# ------------------------------------
# RUN APP
# ------------------------------------
if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000, debug=True)
