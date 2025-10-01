from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
import pandas as pd
from datetime import datetime

app = Flask(__name__)
app.secret_key = "clave_secreta_ch_yaku"

# ----------------- Configuración de base de datos SQLite -----------------
BASE = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE, "agua.db")
db = SQLAlchemy(app)

# ----------------- Configuración de login -----------------
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)

# ----------------- Modelo Usuario -----------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)

# ----------------- Cargar usuario -----------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ----------------- Función para calcular deuda -----------------
CUOTA_MENSUAL = 3  # soles por mes

def calcular_deuda(mes_pagado, ano_pagado):
    hoy = datetime.now()
    anio_actual = hoy.year
    mes_actual = hoy.month

    try:
        ano_pagado = int(ano_pagado)
        mes_pagado = int(mes_pagado)
    except:
        return 0, "Sin datos", 0

    # Fecha del último pago
    ultimo_pago = datetime(ano_pagado, mes_pagado, 1)
    fecha_actual = datetime(anio_actual, mes_actual, 1)

    # Diferencia en meses
    meses = (fecha_actual.year - ultimo_pago.year) * 12 + (fecha_actual.month - ultimo_pago.month)
    if meses < 0:
        meses = 0

    deuda = meses * CUOTA_MENSUAL

    # Estado según meses de deuda
    if meses <= 0:
        estado = "Al día"
    elif meses > 3:
        estado = "Corte"
    else:
        estado = "Debe"

    return deuda, estado, meses

# ----------------- Función para leer un CSV de manzana -----------------
def leer_manzana(manzana):
    file_path = os.path.join(BASE, f"manzana_{manzana.lower()}.csv")
    residentes = []

    if os.path.exists(file_path):
        df = pd.read_csv(file_path, encoding="utf-8").fillna("")

        # Normalizar nombres de columnas
        df.columns = [c.strip().lower() for c in df.columns]

        if "anual" in df.columns:
            df.rename(columns={"anual": "ano"}, inplace=True)
        if "año" in df.columns:
            df.rename(columns={"año": "ano"}, inplace=True)

        # Convertir a lista de residentes
        for _, row in df.iterrows():
            deuda, estado, meses = calcular_deuda(row.get("mes", 0), row.get("ano", 0))
            residentes.append({
                "lote": row.get("lote", ""),
                "nombre": row.get("nombre", ""),
                "dni": row.get("dni", ""),
                "mes": row.get("mes", ""),
                "ano": row.get("ano", ""),
                "deuda": deuda,
                "estado": estado,
                "manzana": manzana.upper()
            })

    return residentes

# ----------------- Ruta principal -----------------
@app.route("/", methods=["GET"])
@login_required
def inicio():
    manzana = request.args.get("manzana", "b").lower()
    query = request.args.get("q", "").strip().lower()

    residentes = leer_manzana(manzana)

    # Filtrar búsqueda
    if query:
        residentes = [
            r for r in residentes
            if query in str(r["nombre"]).lower()
            or query in str(r["lote"]).lower()
            or query in str(r["dni"]).lower()
            or query in str(r["ano"]).lower()
        ]

    return render_template("residentes.html", nombre=current_user.username, residentes=residentes, manzana=manzana.upper())

# ----------------- Ruta para ver deuda -----------------
@app.route("/deuda/<manzana>/<lote>")
@login_required
def deuda(manzana, lote):
    file_path = os.path.join(BASE, f"manzana_{manzana.lower()}.csv")

    if not os.path.exists(file_path):
        flash("No se encontró la base de datos.", "danger")
        return redirect(url_for("inicio", manzana=manzana))

    df = pd.read_csv(file_path, encoding="utf-8").fillna("")
    df.columns = [c.strip().lower() for c in df.columns]
    if "anual" in df.columns:
        df.rename(columns={"anual": "ano"}, inplace=True)
    if "año" in df.columns:
        df.rename(columns={"año": "ano"}, inplace=True)

    residente = df[df["lote"].astype(str) == str(lote)].to_dict(orient="records")
    if not residente:
        flash("Residente no encontrado.", "danger")
        return redirect(url_for("inicio", manzana=manzana))

    r = residente[0]

    # Calcular deuda
    deuda, estado, meses = calcular_deuda(r.get("mes", 0), r.get("ano", 0))

    return render_template("deuda.html", residente=r, deuda=deuda, estado=estado, meses=meses, manzana=manzana)

# ----------------- Ruta para actualizar pago -----------------
@app.route("/actualizar/<manzana>/<lote>", methods=["GET", "POST"])
@login_required
def actualizar(manzana, lote):
    file_path = os.path.join(BASE, f"manzana_{manzana.lower()}.csv")
    df = pd.read_csv(file_path, encoding="utf-8").fillna("")

    df.columns = [c.strip().lower() for c in df.columns]
    if "anual" in df.columns:
        df.rename(columns={"anual": "ano"}, inplace=True)
    if "año" in df.columns:
        df.rename(columns={"año": "ano"}, inplace=True)

    if request.method == "POST":
        nuevo_mes = int(request.form["mes"])
        nuevo_ano = int(request.form["ano"])

        df.loc[df["lote"] == int(lote), "mes"] = nuevo_mes
        df.loc[df["lote"] == int(lote), "ano"] = nuevo_ano

        df.to_csv(file_path, index=False, encoding="utf-8")

        flash("Registro actualizado correctamente.", "success")
        return redirect(url_for("inicio", manzana=manzana))

    residente = df[df["lote"] == int(lote)].to_dict(orient="records")[0]
    return render_template("actualizar.html", residente=residente, manzana=manzana)

# ----------------- Login -----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Has iniciado sesión correctamente.", "success")
            return redirect(url_for("inicio"))
        else:
            flash("Usuario o contraseña incorrectos.", "danger")
    return render_template("login.html")

# ----------------- Registro -----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if User.query.first():
        flash("Ya existe un usuario. Inicia sesión.", "info")
        return redirect(url_for("login"))

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        if not username or not password:
            flash("Todos los campos son obligatorios.", "warning")
            return redirect(url_for("register"))

        hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
        new_user = User(username=username, password=hashed_pw)
        db.session.add(new_user)
        db.session.commit()
        flash("Usuario registrado con éxito. Ahora inicia sesión.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

# ----------------- Logout -----------------
@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Has cerrado sesión.", "info")
    return redirect(url_for("login"))

# ----------------- Exportar a CSV -----------------
@app.route("/exportar")
@login_required
def exportar():
    manzana = request.args.get("manzana", "b").lower()
    tipo = request.args.get("tipo", "todos")
    file_path = os.path.join(BASE, f"manzana_{manzana}.csv")

    if not os.path.exists(file_path):
        flash("No hay datos para exportar.", "warning")
        return redirect(url_for("inicio"))

    df = pd.read_csv(file_path, encoding="utf-8").fillna("")
    df.columns = [c.strip().lower() for c in df.columns]

    if "anual" in df.columns:
        df.rename(columns={"anual": "ano"}, inplace=True)
    if "año" in df.columns:
        df.rename(columns={"año": "ano"}, inplace=True)

    if tipo == "deudores":
        hoy = datetime.now()
        df["meses_deuda"] = (hoy.year - df["ano"]) * 12 + (hoy.month - df["mes"])
        df = df[df["meses_deuda"] > 0]

    export_file = os.path.join(BASE, f"exportado_{manzana}.csv")
    df.to_csv(export_file, index=False)

    return send_file(export_file, as_attachment=True)

# ----------------- Inicialización -----------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True, host="0.0.0.0", port=5000)
