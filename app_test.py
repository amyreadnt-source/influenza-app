        if process_btn and live_hn:
            conn, cursor = None, None
            try:
                conn = mysql.connector.connect(**db_config)
                cursor = conn.cursor(dictionary=True)

                # ค้นหา HN แบบยืดหยุ่น (รองรับทั้งแบบมี 0 นำหน้าและไม่มี 0 นำหน้า)
                hn_7 = live_hn.zfill(7)
                hn_9 = live_hn.zfill(9)
                cursor.execute("""
                    SELECT lab_order_number, hn, vn, order_date 
                    FROM lab_head 
                    WHERE hn IN (%s, %s, %s) 
                    ORDER BY lab_order_number DESC LIMIT 1
                """, (live_hn, hn_7, hn_9))
                head_row = cursor.fetchone()

                if head_row:
                    order_num, vn = head_row['lab_order_number'], head_row['vn']
                    st.info(f"🔎 พบใบสั่งแล็บล่าสุด: เลขที่ `{order_num}` | HN ในระบบ: `{head_row['hn']}` | วันที่: `{head_row['order_date']}`")
                    
                    cursor.execute("SELECT lab_items_code, lab_order_result FROM lab_order WHERE lab_order_number = %s", (order_num,))
                    raw_labs = cursor.fetchall()
                    
                    # แสดงรายการรหัสแล็บดิบทั้งหมดที่ดึงได้จาก HOSxP เพื่อเช็คเทียบ LAB_CODE_MAP
                    with st.expander("🛠️ ดูรหัสแล็บดิบที่ดึงได้จาก HOSxP (สำหรับ IT เช็คเทียบ)"):
                        st.write(raw_labs)

                    for r in raw_labs:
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
                    
                    if found_data:
                        st.success("✅ จับคู่ค่าเลือดสำเร็จ!")
                    else:
                        st.warning("⚠️ พบใบสั่งแล็บ แต่รหัส lab_items_code ไม่ตรงกับ LAB_CODE_MAP (กดดูรหัสดิบด้านบนเพื่อนำไปแก้ในโค้ด)")
                else:
                    st.warning(f"⚠️ ไม่พบประวัติในตาราง lab_head สำหรับ HN `{live_hn}` / `{hn_7}` / `{hn_9}`")
            except Exception as e:
                st.error(f"❌ เชื่อมต่อคลังข้อมูลผิดพลาด: {e}")
            finally:
                if cursor: cursor.close()
                if conn and conn.is_connected(): conn.close()
