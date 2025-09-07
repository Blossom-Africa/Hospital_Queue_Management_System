# File: app.py

import streamlit as st
import pandas as pd
import numpy as np
import os
import random
import requests
import sqlite3
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import qrcode
from PIL import Image
from io import BytesIO
from sklearn.linear_model import LinearRegression

# ------------------ Audio Configuration ------------------
AUDIO_DIR = "audio"
AUDIO_FILES = {
    "english": "Welcome_Sound.mp3",
    "twi": "Welcome_Sound.mp3", 
    "card": "card_number.mp3",
    "nhis": "NHIS_number.mp3",
    "name": "name.mp3",
    "phone": "Phone_number.mp3",
    "sex": "Sex.mp3",
    "dept": "department.mp3",
    "momo": "momo_number.mp3"
}

# ------------------ Initialization ------------------
def init_session_state():
    if "page" not in st.session_state:
        st.session_state.page = "landing"
        st.session_state.language = "English"
        st.session_state.paystack_key = os.getenv("PAYSTACK_SECRET", "")
        st.session_state.admin_logged_in = False

def init_db():
    conn = sqlite3.connect('hospital.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_number TEXT, nhis_number TEXT,
                name TEXT, phone_number TEXT,
                sex TEXT, department TEXT,
                momo_number TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER, ticket_number TEXT,
                room_number INTEGER, doctors_name TEXT,
                queue_position INTEGER, issue_date TIMESTAMP,
                FOREIGN KEY(patient_id) REFERENCES patients(id))''')
    conn.commit()
    conn.close()

# ------------------ Utilities ------------------
def get_all_patients():
    conn = sqlite3.connect('hospital.db')
    df = pd.read_sql_query("SELECT * FROM patients", conn)
    conn.close()
    return df.to_dict(orient="records")

def get_all_tickets():
    conn = sqlite3.connect('hospital.db')
    df = pd.read_sql_query("SELECT * FROM tickets", conn)
    conn.close()
    return df.to_dict(orient="records")

def train_demand_model(data):
    data['ordinal_date'] = pd.to_datetime(data['date']).map(datetime.toordinal)
    X = data[['ordinal_date']]
    y = data['demand']
    model = LinearRegression()
    model.fit(X, y)
    return model

def predict_demand(model, dates):
    ordinals = [d.toordinal() for d in dates]
    return model.predict(np.array(ordinals).reshape(-1, 1)).astype(int).tolist()

def generate_pdf_ticket(patient, ticket):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.drawString(100, 750, f"Hospital Ticket")
    c.drawString(100, 730, f"Name: {patient['name']}")
    c.drawString(100, 710, f"Card Number: {patient['card_number']}")
    c.drawString(100, 690, f"NHIS: {patient['nhis_number']}")
    c.drawString(100, 670, f"Department: {patient['department']}")
    c.drawString(100, 650, f"Doctor: {ticket['doctors_name']}")
    c.drawString(100, 630, f"Room: {ticket['room_number']}")
    c.drawString(100, 610, f"Queue Position: {ticket['queue_position']}")
    c.drawString(100, 590, f"Issued: {ticket['issue_date']}")
    c.save()
    buffer.seek(0)
    return buffer

# ------------------ Audio ------------------
def audio_player(audio_key):
    if audio_key not in AUDIO_FILES:
        st.warning(f"No audio file for key: {audio_key}")
        return
    audio_path = os.path.join(AUDIO_DIR, AUDIO_FILES[audio_key])
    if not os.path.exists(audio_path):
        st.warning(f"Audio file not found: {audio_path}")
        return
    try:
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
        st.audio(audio_bytes, format="mpeg")
    except Exception as e:
        st.error(f"Error playing audio: {str(e)}")

# ------------------ Payment ------------------
def initialize_payment(momo_number, amount, secret_key):
    debug_info = {"status": "init", "error": None}
    if not secret_key or not secret_key.startswith("sk_"):
        debug_info["error"] = "Invalid API key format"
        return None, debug_info
    if momo_number.startswith("0"):
        formatted_phone = "+233" + momo_number[1:]
    else:
        formatted_phone = momo_number
    url = "https://api.paystack.co/transaction/initialize"
    headers = {"Authorization": f"Bearer {secret_key}", "Content-Type": "application/json"}
    data = {
        "email": "patient@hospital.com",
        "amount": amount * 100,
        "currency": "GHS",
        "mobile_money": {"phone": formatted_phone, "provider": "mtn"}
    }
    try:
        response = requests.post(url, headers=headers, json=data)
        debug_info["response"] = {"status_code": response.status_code, "text": response.text}
        if response.status_code == 200:
            debug_info["status"] = "success"
            return response.json()['data']['authorization_url'], debug_info
        else:
            debug_info["status"] = "failed"
            debug_info["error"] = response.json().get('message', 'Unknown error')
            return None, debug_info
    except Exception as e:
        debug_info["status"] = "exception"
        debug_info["error"] = str(e)
        return None, debug_info

# ------------------ DB ------------------
def add_patient(patient):
    conn = sqlite3.connect('hospital.db')
    c = conn.cursor()
    c.execute('''INSERT INTO patients 
                (card_number, nhis_number, name, phone_number, sex, department, momo_number) 
                VALUES (?, ?, ?, ?, ?, ?, ?)''',
              (patient['card_number'], patient['nhis_number'], patient['name'], 
               patient['phone_number'], patient['sex'], patient['department'], 
               patient['momo_number']))
    patient_id = c.lastrowid
    conn.commit()
    conn.close()
    return patient_id

# ------------------ Pages ------------------
def landing_page():
    st.title("🏥 Hospital Queue Management System")
    audio_player("english")
    audio_player("twi")
    st.subheader("Choose Your Language")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Select English"):
            st.session_state.language = "English"
            st.session_state.page = "registration"
            st.rerun()
    with col2:
        if st.button("Select Twi"):
            st.session_state.language = "Twi"
            st.session_state.page = "registration"
            st.rerun()

def registration_page():
    lang = st.session_state.language
    st.title("Patient Registration" if lang == "English" else "Nkrataa Ho Nkrataa")

    with st.form("patient_form"):
        if lang == "Twi":
            audio_player("card")
        card_number = st.text_input("Enter hospital card number:")
        if lang == "Twi":
            audio_player("nhis")
        nhis_number = st.text_input("Enter NHIS card number:")
        if lang == "Twi":
            audio_player("name")
        name = st.text_input("Enter name:")
        if lang == "Twi":
            audio_player("phone")
        phone_number = st.text_input("Enter phone number (10 digits):")
        if lang == "Twi":
            audio_player("sex")
        sex = st.selectbox("Sex:", ["Select", "Female", "Male"])
        if lang == "Twi":
            audio_player("dept")
        dept_choice = st.selectbox("Department:", ['1','2','3','4','5','6','7'],
            format_func=lambda x: {
                '1': 'General Practitioner (GP)',
                '2': 'Dermatologist','3': 'Dentist','4': 'Nutritionist',
                '5': 'ENT Specialist','6': 'Gynecologist','7': 'ANC (Antenatal Care)'
            }[x])
        if lang == "Twi":
            audio_player("momo")
        momo_number = st.text_input("Enter MoMo number:")

        if st.form_submit_button("Submit"):
            if len(phone_number) != 10 or not phone_number.isdigit():
                st.error("Phone number must be 10 digits")
            else:
                patient = {
                    "card_number": card_number, "nhis_number": nhis_number,
                    "name": name, "phone_number": phone_number,
                    "sex": sex, "department": {
                        '1': 'General Practitioner (GP)',
                        '2': 'Dermatologist','3': 'Dentist','4': 'Nutritionist',
                        '5': 'ENT Specialist','6': 'Gynecologist','7': 'ANC (Antenatal Care)'
                    }[dept_choice], "momo_number": momo_number
                }
                patient_id = add_patient(patient)
                st.session_state.patient = patient
                st.session_state.ticket = {
                    "patient_id": patient_id,
                    "ticket_number": f"TKT-{datetime.now().strftime('%Y%m%d')}-{patient_id}",
                    "room_number": random.randint(1, 7),
                    "doctors_name": random.choice([
                        'Dr. Baffoe', 'Dr. Nettey', 'Dr. Sognon',
                        'Dr. Sarfo', 'Dr. Amoako', 'Dr. Sarpong', 'Dr. Agyemang'
                    ]),
                    "queue_position": random.randint(1, 15),
                    "issue_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                st.session_state.page = "ticket"
                st.rerun()

def ticket_page():
    patient = st.session_state.patient
    ticket = st.session_state.ticket
    lang = st.session_state.language
    st.title("Your Hospital Ticket" if lang == "English" else "Wo Tiketi")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Patient Information")
        st.write(f"**Name:** {patient['name']}")
        st.write(f"**Card Number:** {patient['card_number']}")
        st.write(f"**NHIS Number:** {patient['nhis_number']}")
        st.write(f"**Phone:** {patient['phone_number']}")
        st.write(f"**Sex:** {patient['sex']}")
        st.write(f"**Department:** {patient['department']}")
    with col2:
        st.subheader("Ticket Details")
        st.write(f"**Ticket Number:** {ticket['ticket_number']}")
        st.write(f"**Room Number:** {ticket['room_number']}")
        st.write(f"**Doctor:** {ticket['doctors_name']}")
        st.write(f"**Queue Position:** #{ticket['queue_position']}")
        st.write(f"**Issue Time:** {ticket['issue_date']}")
        pdf_buffer = generate_pdf_ticket(patient, ticket)
        st.download_button(
            label="Download Ticket",
            data=pdf_buffer,
            file_name=f"hospital_ticket_{ticket['ticket_number']}.pdf",
            mime="application/pdf"
        )
        st.subheader("Payment")
        test_mode = st.checkbox("Enable Test Mode (No real payment)")
        if st.button("Pay with Mobile Money (GHS 20)"):
            if test_mode:
                st.success("TEST MODE: Payment would be processed successfully")
                st.session_state.payment_link = "https://hospital-system.com/payment/success"
            else:
                payment_link, debug_info = initialize_payment(
                    patient['momo_number'], 20, st.session_state.paystack_key)
                with st.expander("Payment Debug Information"):
                    st.json(debug_info)
                if payment_link:
                    st.session_state.payment_link = payment_link
                    st.success("Payment initialized successfully!")
                    st.markdown(f"Please complete your payment [here]({payment_link})")
                else:
                    st.error("Payment initialization failed. Please try again.")

def admin_dashboard():
    st.title("Admin Dashboard")
    st.subheader("Payment API Configuration")
    new_key = st.text_input("Paystack Secret Key", value=st.session_state.paystack_key, type="password")
    if st.button("Update API Key"):
        st.session_state.paystack_key = new_key
        st.success("API key updated")
    st.subheader("Patient Records")
    patients = get_all_patients()
    if patients:
        st.dataframe(pd.DataFrame(patients))
    else:
        st.info("No patient records found")
    st.subheader("Ticket Records")
    tickets = get_all_tickets()
    if tickets:
        st.dataframe(pd.DataFrame(tickets))
    else:
        st.info("No ticket records found")
    st.subheader("Demand Forecasting")
    dates = pd.date_range(end=datetime.today(), periods=30).tolist()
    demands = np.random.randint(50, 200, size=30).tolist()
    data = pd.DataFrame({"date": dates, "demand": demands})
    model = train_demand_model(data)
    future_dates = pd.date_range(start=datetime.today(), periods=7).tolist()
    predictions = predict_demand(model, future_dates)
    forecast_df = pd.DataFrame({"Date": future_dates, "Predicted Patients": predictions})
    st.dataframe(forecast_df)
    chart_data = pd.DataFrame({
        "Date": dates + future_dates,
        "Patients": demands + predictions,
        "Type": ["Historical"] * len(dates) + ["Forecast"] * len(future_dates)
    })
    st.line_chart(chart_data.set_index("Date"))

# ------------------ Main ------------------
def main():
    init_session_state()
    init_db()
    with st.sidebar:
        st.subheader("Admin Login")
        if not st.session_state.admin_logged_in:
            admin_pass = st.text_input("Password", type="password")
            if st.button("Login"):
                if admin_pass == os.getenv("ADMIN_PASSWORD", "admin123"):
                    st.session_state.admin_logged_in = True
                    st.session_state.page = "admin"
                    st.rerun()
                else:
                    st.error("Incorrect password")
        else:
            st.success("Admin logged in")
            if st.button("Logout"):
                st.session_state.admin_logged_in = False
                st.session_state.page = "landing"
                st.rerun()
        st.subheader("System Status")
        st.write(f"Language: {st.session_state.language}")
        st.write(f"Paystack Key: {'Configured' if st.session_state.paystack_key else 'Not Set'}")
        st.write(f"Patients in DB: {len(get_all_patients())}")

    if st.session_state.page == "landing":
        landing_page()
    elif st.session_state.page == "registration":
        registration_page()
    elif st.session_state.page == "ticket":
        ticket_page()
    elif st.session_state.page == "admin":
        admin_dashboard()

if __name__ == "__main__":
    main()
