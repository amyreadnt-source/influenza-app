import streamlit as st
import numpy as np
import pandas as pd
import mysql.connector
import joblib
import warnings

warnings.filterwarnings("ignore")
st.set_page_config(page_title="Smart Lab CDSS - Wapipathum Hospital", layout="wide")

@st.cache_resource
def load_ai_models():
    try:
        model = joblib.load("xgboost_influenza_model.pkl")
        scaler = joblib.load("blood_scaler.pkl")
        return model, scaler
    except Exception as e:
        st.error(f"❌ ไม่สามารถโหลดไฟล์โมเดล AI (.pkl) ได้: {e}")
        return None, None

model, scaler = load_ai_models()

st.title("📊 ระบบสนับสนุนการตัดสินใจทางคลินิกอัจฉริยะ (Smart Lab CDSS)")
st.write("พัฒนาโดย: กีรติ เหลืองชัยศรี • โรงพยาบาลวาปีปทุม จังหวัดมหาสารคาม")

options_list = [
    "🔌 ดึงข้อมูลอัตโนมัติจากฐานข้อมูลโรงพยาบาล (Live HOSxP Query)", 
    "📝 ป้อนผลเลือดและข้อมูลทางคลินิกเอง (Manual CBC Input)"
]
app_mode = st.radio("เลือกช่องทางการคัดกรองโรค:", options=options_list, index=0, label_visibility="collapsed")
selected_index = options_list.index(app_mode)

def display_risk_results(probability, nlr_value):
    st.write("##### 🔮 ผลการวิเคราะห์ระดับความเสี่ยงทางคลินิก (AI Evaluation)")
    st.info(f"🧠 **[ผลวิเคราะห์วินิจฉัยจากระบบ AI]** โอกาสติดเชื้อไวรัสไข้หวัดใหญ่: **{probability:.2f} %** | ค่าอัตราส่วน NLR จริง: **{nlr_value:.2f}**")
    if probability >= 70.0:
        st.error("🚨 แนะนําทางการแพทย์: 🔴 ความเสี่ยงสูง (จํานวน WBC ลดต่ํา ร่วมกับภาวะ Lymphopenia และค่า NLR สูง แนะนําส่งตรวจ Rapid Influenza Test ทันที)")
    elif probability >= 40.0:
        st.warning("⚠️ ข้อแนะนำสนับสนุนการตัดสินใจ: 🟡 ความเสี่ยงปานกลาง (ควรติดตามเฝ้าระวังอาการอย่างใกล้ชิด)")
    else:
        st.success("🟢 แนะนําทางการแพทย์: 🟢 ความเสี่ยงต่ำ (พารามิเตอร์ CBC และอัตราส่วน NLR อยู่ในเกณฑ์ปกติ)")

if selected_index == 0:
    st.write("### 🔌 ดึงข้อมูลคัดกรองโรคอัตโนมัติจากฐานข้อมูลโรงพยาบาล (Live HOSxP Query)")
    
    # 🛠️ [IT แก้จุดที่ 1] ใส่ IP / User / Password ของเครื่องฐานข้อมูล HOSxP
    db_config = {
        "host": "127.0.0.1",
        "port": 3306,
        "user": "hosxp_user",
        "password": "hosxp_password",
        "database": "hosxp",
        "connect_timeout": 5
    }

    # 🛠️ [IT แก้จุดที่ 2] ใส่รหัส lab_items_code ของ CBC ใน HOSxP รพ.วาปีปทุม
    LAB_CODE_MAP = {
        'HCT': ['4', '104'], 'WBC': ['1', '101'], 'RBC': ['2', '102'], 'PLT': ['11', '111'],
        'MCV': ['5', '105'], 'MCH': ['6', '106'], 'MCHC': ['7', '107'], 'NEU': ['13', '113'],
        'EO': ['15', '115'], 'LYM': ['14', '114'], 'BASO': ['17', '117'], 'MONO': ['16', '116']
    }

    col_live1, col_live2 = st.columns([1, 1.5])
    with col_live1:
        st.write("##### 🔍 ค้นหาผู้ป่วยนอก")
        live_hn = st.text_input("ระบุรหัส HN ของผู้ป่วย:", value="").strip()
        process_btn = st.button("🔮 ดึงข้อมูลและประมวลผลด้วย AI", use_container_width=True, type="primary", key="live_query_btn")

    with col_live2:
        st.write("##### 💻 หน้าจอแสดงผลสารสนเทศด่านหน้าและการพยากรณ์โรค")
        vals = {'HCT': 40.0, 'WBC': 4200, 'RBC': 4.5, 'PLT': 250000, 'MCV': 85.0, 'MCH': 28.0, 
                'MCHC': 33.0, 'NEU': 60.0, 'EO': 2.0, 'LYM': 25.0, 'BASO': 0.5, 'MONO': 5.0}
        v_temp, v_age, found_data = 37.0, 35, False
        
        if process_btn and live_hn:
            hn_padded = live_hn.zfill(7) if len(live_hn) < 7 else live_hn
            conn, cursor = None, None
            try:
                conn = mysql.connector.connect(**db_config)
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT lab_order_number, vn, order_date FROM lab_head WHERE hn = %s ORDER BY lab_order_number DESC LIMIT 1", (hn_padded,))
                head_row = cursor.fetchone()

                if head_row:
                    order_num, vn = head_row['lab_order_number'], head_row['vn']
                    cursor.execute("SELECT lab_items_code, lab_order_result FROM lab_order WHERE lab_order_number = %s", (order_num,))
                    for r in cursor.fetchall():
                        try:
                            res_val = float(str(r['lab_order_result']).strip())
                            for key, code_list in LAB_CODE_MAP.items():
                                if str(r['lab_items_code']).strip() in code_list:
                                    vals[key] = int(res_val) if key in ['WBC', 'PLT'] else res_val
                                    found_data = True
                        except ValueError:
                            continue

                    if vn:
                        cursor.execute("SELECT temperature, age_y FROM opdscreen WHERE vn = %s LIMIT 1", (vn,))
                        opd_row = cursor.fetchone()
                        if opd_row:
                            if opd_row['temperature'] is not None: v_temp = float(opd_row['temperature'])
                            if opd_row['age_y'] is not None: v_age = int(opd_row['age_y'])
                    st.success(f"✅ ดึงข้อมูล HN {hn_padded} (ใบสั่งแล็บ {order_num}) เรียบร้อยแล้ว")
                else:
                    st.warning(f"⚠️ ไม่พบประวัติการตรวจแล็บสำหรับ HN {hn_padded}")
            except Exception as e:
                st.error(f"❌ เชื่อมต่อคลังข้อมูลผิดพลาด: {e}")
            finally:
                if cursor: cursor.close()
                if conn and conn.is_connected(): conn.close()

        st.write(f"**รหัสผู้ป่วยนอก:** `{live_hn}` | **อายุ:** {v_age} ปี | **อุณหภูมิแรกรับ:** {v_temp} °C")
        live_cbc_df = pd.DataFrame({
            'Parameters': ['Hct', 'Wbc', 'Rbc', 'Plt', 'MCV', 'MCH', 'MCHC', 'Neu', 'Eo', 'Lym', 'Baso', 'Mono', 'body_temp', 'Age'],
            'Value': [str(vals['HCT']), str(vals['WBC']), str(vals['RBC']), str(vals['PLT']), str(vals['MCV']), str(vals['MCH']), str(vals['MCHC']), str(vals['NEU']), str(vals['EO']), str(vals['LYM']), str(vals['BASO']), str(vals['MONO']), str(v_temp), str(v_age)],
            'Unit': ['%', 'เซลล์/ลบ.มม.', 'ล้านเซลล์/ลบ.มม.', 'เซลล์/ลบ.มม.', 'fL', 'pg', 'g/dL', '%', '%', '%', '%', '%', '°C', 'ปี']
        })
        st.table(live_cbc_df)

        if process_btn and found_data and model and scaler:
            try:
                features = np.array([[vals['HCT'], vals['WBC'], vals['RBC'], vals['PLT'], vals['MCV'], vals['MCH'], vals['MCHC'], vals['NEU'], vals['EO'], vals['LYM'], vals['BASO'], vals['MONO'], v_temp, v_age]])
                prob_raw = model.predict_proba(scaler.transform(features))
                display_risk_results(float(prob_raw[0][1] * 100), float(vals['NEU'] / vals['LYM']) if vals['LYM'] > 0 else 2.0)
            except Exception as e:
                st.error(f"❌ โมเดล AI ประมวลผลผิดพลาด: {e}")
elif selected_index == 1:
    st.write("### 📝 ป้อนผลเลือดและข้อมูลทางคลินิกเอง (Manual CBC Input)")
    col_grid1, col_grid2 = st.columns(2)
    with col_grid1:
        st.write("##### 🩸 ผลการตรวจดัชนีทางโลหิตวิทยา (CBC)")
        m_hct = st.number_input("1. Hct (%):", 10.0, 70.0, 40.00, 0.1, key="man_hct")
        m_wbc = st.number_input("2. Wbc (เซลล์/ลบ.มม.):", 100, 50000, 4200, 100, key="man_wbc")
        m_rbc = st.number_input("3. Rbc (ล้านเซลล์/ลบ.มม.):", 1.0, 10.0, 4.50, 0.01, key="man_rbc")
        m_plt = st.number_input("4. Plt (เซลล์/ลบ.มม.):", 10000, 1000000, 250000, 1000, key="man_plt")
        m_mcv = st.number_input("5. MCV (fL):", 50.0, 120.0, 85.0, 0.1, key="man_mcv")
        m_mch = st.number_input("6. MCH (pg):", 15.0, 40.0, 28.0, 0.1, key="man_mch")
        m_mchc = st.number_input("7. MCHC (g/dL):", 20.0, 50.0, 33.0, 0.1, key="man_mchc")

    with col_grid2:
        st.write("##### 🔬 อัตราส่วนเม็ดเลือดขาว & ข้อมูลทั่วไป")
        m_neu = st.number_input("8. Neu (%):", 0.0, 100.0, 60.0, 0.1, key="man_neu")
        m_eo = st.number_input("9. Eo (%):", 0.0, 100.0, 2.0, 0.1, key="man_eo")
        m_lym = st.number_input("10. Lym (%):", 0.0, 100.0, 25.0, 0.1, key="man_lym")
        m_baso = st.number_input("11. Baso (%):", 0.0, 100.0, 0.5, 0.1, key="man_baso")
        m_mono = st.number_input("12. Mono (%):", 0.0, 100.0, 5.0, 1.0, key="man_mono")
        m_temp = st.number_input("13. body_temp (°C):", 30.0, 45.0, 39.0, 0.1, key="man_temp")
        m_age = st.number_input("14. Age (ปี):", 0, 120, 34, 1, key="man_age")
        
    st.write("---")
    click_btn = st.button("🔮 กดปุ่มตรงนี้เพื่อประมวลผลความเสี่ยงด้วย AI", use_container_width=True, type="primary", key="manual_mode_trigger_btn")
    
    if "saved_m_prob" not in st.session_state: st.session_state.saved_m_prob = None
    if "saved_m_nlr" not in st.session_state: st.session_state.saved_m_nlr = None

    if click_btn and model and scaler:
        try:
            m_features = np.array([[m_hct, m_wbc, m_rbc, m_plt, m_mcv, m_mch, m_mchc, m_neu, m_eo, m_lym, m_baso, m_mono, m_temp, m_age]])
            m_prob_raw = model.predict_proba(scaler.transform(m_features))
            st.session_state.saved_m_prob = float(m_prob_raw[0][1] * 100)
            st.session_state.saved_m_nlr = float(m_neu / m_lym) if m_lym > 0 else 2.0
        except Exception as e:
            st.error(f"❌ โมเดล AI ประมวลผลผิดพลาด: {e}")

    if st.session_state.saved_m_prob is not None:
        display_risk_results(st.session_state.saved_m_prob, st.session_state.saved_m_nlr)
    else:
        st.info("💡 กรุณากรอกผลเลือดด้านบนให้เรียบร้อย แล้วกดปุ่มสีฟ้าเพื่อประมวลผลความเสี่ยง")
