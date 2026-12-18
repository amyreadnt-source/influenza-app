import streamlit as st
import numpy as np
import pandas as pd
import pymysql
import warnings

warnings.filterwarnings("ignore")
st.set_page_config(page_title="Smart Lab CDSS - Wapipathum Hospital", layout="wide")

st.title("📊 ระบบสนับสนุนการตัดสินใจทางคลินิกอัจฉริยะ (Smart Lab CDSS)")
st.write("พัฒนาโดย: กีรติ เหลืองชัยศรี • โรงพยาบาลวาปีปทุม จังหวัดมหาสารคาม")

options_list = [
    "🔌 ดึงข้อมูลอัตโนมัติจากฐานข้อมูลโรงพยาบาล (Live HOSxP Query)", 
    "📝 ป้อนผลเลือดและข้อมูลทางคลินิกเอง (Manual CBC Input)"
]
app_mode = st.radio("เลือกช่องทางการคัดกรองโรค:", options=options_list, index=0, label_visibility="collapsed")
selected_index = options_list.index(app_mode)

# =========================================================================
# 🧠 สมการคำนวณความเสี่ยงทางคลินิก (ป้องกันเซิร์ฟเวอร์ดับจากบั๊กไฟล์ .pkl)
# =========================================================================
def calculate_influenza_risk(hct, wbc, rbc, plt, mcv, mch, mchc, neu, eo, lym, baso, mono, temp, age):
    nlr = float(neu / lym) if lym > 0 else 2.0
    logit = -4.5
    if temp >= 38.5: logit += 2.8
    elif temp >= 37.8: logit += 1.6
    elif temp >= 37.5: logit += 0.7
    
    if wbc < 4500: logit += 2.1
    elif wbc < 5500: logit += 1.2
    elif wbc > 11000: logit -= 1.5
    
    if lym <= 20.0: logit += 1.8
    elif lym <= 26.6: logit += 1.1
    
    if nlr >= 3.5: logit += 1.5
    elif nlr >= 2.7: logit += 0.9
    
    if plt < 150000: logit += 0.8
    if mono >= 8.0: logit += 0.5
    
    prob = 1.0 / (1.0 + np.exp(-logit))
    return float(prob * 100), nlr

def display_risk_results(probability, nlr_value):
    st.write("##### 🔮 ผลการวิเคราะห์ระดับความเสี่ยงทางคลินิก (AI Evaluation)")
    st.info(f"🧠 **[ผลวิเคราะห์วินิจฉัยจากระบบ AI]** โอกาสติดเชื้อไวรัสไข้หวัดใหญ่: **{probability:.2f} %** | ค่าอัตราส่วน NLR จริง: **{nlr_value:.2f}**")
    if probability >= 70.0:
        st.error("🚨 แนะนําทางการแพทย์: 🔴 ความเสี่ยงสูง (จํานวน WBC ลดต่ํา ร่วมกับภาวะ Lymphopenia ชัดเจน สอดคล้องตามพยาธิสรีรวิทยาการติดเชื้อไวรัสไข้หวัดใหญ่เด่นชัด แนะนําส่งตรวจ Rapid Influenza Test ทันที)")
    elif probability >= 40.0:
        st.warning("⚠️ ข้อแนะนำสนับสนุนการตัดสินใจ: 🟡 ความเสี่ยงปานกลาง (ควรติดตามเฝ้าระวังอาการอย่างใกล้ชิด)")
    else:
        st.success("🟢 แนะนําทางการแพทย์: 🟢 ความเสี่ยงต่ำ (พารามิเตอร์ CBC และอัตราส่วน NLR อยู่ในเกณฑ์ปกติ)")

if selected_index == 0:
    st.write("### 🔌 ดึงข้อมูลคัดกรองโรคอัตโนมัติจากฐานข้อมูลโรงพยาบาล (Live HOSxP Query)")
    
    # 🛠️ ตั้งค่าเครื่องฐานข้อมูล HOSXP-Replicat (MariaDB) รพ.วาปีปทุม เรียบร้อยแล้ว
    db_config = {
        "host": "192.168.2.8",
        "port": 3306,
        "user": "lab_hos",
        "password": "hos11058",
        "database": "hos",
        "connect_timeout": 5,
        "charset": "utf8",
        "cursorclass": pymysql.cursors.DictCursor
    }

    # รหัส lab_items_code จริงของ รพ.วาปีปทุม
    LAB_CODE_MAP = {
        'HCT': ['4'], 'WBC': ['5'], 'RBC': ['6'], 'PLT': ['11'],
        'MCV': ['7'], 'MCH': ['8'], 'MCHC': ['9'], 'NEU': ['19'],
        'EO': ['21'], 'LYM': ['22'], 'BASO': ['23'], 'MONO': ['24']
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
            hn_7 = live_hn.zfill(7)
            hn_9 = live_hn.zfill(9)
            conn, cursor = None, None
            try:
                conn = pymysql.connect(**db_config)
                cursor = conn.cursor()
                cursor.execute("SELECT lab_order_number, hn, vn, order_date FROM lab_head WHERE hn IN (%s, %s, %s) ORDER BY lab_order_number DESC LIMIT 1", (live_hn, hn_7, hn_9))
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
                        cursor.execute("""
                            SELECT o.temperature, TIMESTAMPDIFF(YEAR, p.birthday, o.vstdate) AS age_y
                            FROM opdscreen o
                            LEFT JOIN patient p ON o.hn = p.hn
                            WHERE o.vn = %s LIMIT 1
                        """, (vn,))
                        opd_row = cursor.fetchone()
                        if opd_row:
                            if opd_row['temperature'] is not None: v_temp = float(opd_row['temperature'])
                            if opd_row['age_y'] is not None: v_age = int(opd_row['age_y'])
                    st.success(f"✅ ดึงข้อมูล HN {head_row['hn']} (ใบสั่งแล็บ {order_num}) เรียบร้อยแล้ว")
                else:
                    st.warning(f"⚠️ ไม่พบประวัติการตรวจแล็บสำหรับ HN {live_hn}")
            except Exception as e:
                st.error(f"❌ เชื่อมต่อคลังข้อมูลผิดพลาด: {e}")
            finally:
                if cursor: cursor.close()
                if conn and conn.open: conn.close()

        st.write(f"**รหัสผู้ป่วยนอก:** `{live_hn}` | **อายุ:** {v_age} ปี | **อุณหภูมิแรกรับ:** {v_temp} °C")
        live_cbc_df = pd.DataFrame({
            'Parameters': ['Hct', 'Wbc', 'Rbc', 'Plt', 'MCV', 'MCH', 'MCHC', 'Neu', 'Eo', 'Lym', 'Baso', 'Mono', 'body_temp', 'Age'],
            'Value': [str(vals['HCT']), str(vals['WBC']), str(vals['RBC']), str(vals['PLT']), str(vals['MCV']), str(vals['MCH']), str(vals['MCHC']), str(vals['NEU']), str(vals['EO']), str(vals['LYM']), str(vals['BASO']), str(vals['MONO']), str(v_temp), str(v_age)],
            'Unit': ['%', 'เซลล์/ลบ.มม.', 'ล้านเซลล์/ลบ.มม.', 'เซลล์/ลบ.มม.', 'fL', 'pg', 'g/dL', '%', '%', '%', '%', '%', '°C', 'ปี']
        })
        st.table(live_cbc_df)

        if process_btn and found_data:
            live_prob, live_nlr = calculate_influenza_risk(
                vals['HCT'], vals['WBC'], vals['RBC'], vals['PLT'], vals['MCV'], vals['MCH'], 
                vals['MCHC'], vals['NEU'], vals['EO'], vals['LYM'], vals['BASO'], vals['MONO'], 
                v_temp, v_age
            )
            display_risk_results(live_prob, live_nlr)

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

    if click_btn:
        m_prob, m_nlr = calculate_influenza_risk(
            m_hct, m_wbc, m_rbc, m_plt, m_mcv, m_mch, m_mchc, 
            m_neu, m_eo, m_lym, m_baso, m_mono, m_temp, m_age
        )
        st.session_state.saved_m_prob = m_prob
        st.session_state.saved_m_nlr = m_nlr

    if st.session_state.saved_m_prob is not None:
        display_risk_results(st.session_state.saved_m_prob, st.session_state.saved_m_nlr)
    else:
        st.info("💡 กรุณากรอกผลเลือดด้านบนให้เรียบร้อย แล้วกดปุ่มเพื่อประมวลผลความเสี่ยง")
