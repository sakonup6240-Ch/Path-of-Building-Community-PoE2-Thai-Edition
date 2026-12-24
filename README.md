# Path of Building Community (PoE2) — Thai Edition 🇹🇭

โปรแกรมคำนวณบิลด์ **Path of Building Community สำหรับ Path of Exile 2** ฉบับภาษาไทย โดยยังคง Engine คำนวณและรูปแบบ Build Code (`pobb.in` / XML) เป็นภาษาอังกฤษมาตรฐาน 100% ใช้ร่วมกับผู้เล่นทั่วโลกได้ทันที

---

## ⬇️ ดาวน์โหลดและเริ่มใช้งาน (สำหรับผู้เล่นทั่วไป)

ไม่ต้องติดตั้ง Python, Git หรือโปรแกรมเสริมใดๆ โหลดไฟล์เดียวแตกไฟล์เล่นได้เลย:

### 👉 [**ดาวน์โหลด PathOfBuilding-PoE2-Thai-Portable.zip (เวอร์ชันล่าสุด)**](https://github.com/sakonup6240-Ch/Path-of-Building-Community-PoE2-Thai-Edition/releases/latest/download/PathOfBuilding-PoE2-Thai-Portable.zip)

*(หรือเลือกดูทุกเวอร์ชันได้ที่หน้า [Releases](https://github.com/sakonup6240-Ch/Path-of-Building-Community-PoE2-Thai-Edition/releases))*

### วิธีใช้งานใน 3 ขั้นตอน
1. **ดาวน์โหลด** ไฟล์ `PathOfBuilding-PoE2-Thai-Portable.zip` จากลิงก์ด้านบน
2. **แตกไฟล์ (Extract)** ออกมาไว้ในโฟลเดอร์ใดก็ได้ (เช่น `D:\PoB2-Thai\`) — *อย่าดับเบิลคลิกรันจากข้างในไฟล์ `.zip` โดยตรง*
3. ดับเบิลคลิกไฟล์ **`Path of Building-PoE2.exe`** เพื่อเปิดโปรแกรมได้เลย
   - *หมายเหตุ*: หาก Windows SmartScreen แจ้งเตือน "Windows protected your PC" (เนื่องจากเป็นโปรแกรมคอมไพล์เองที่ไม่ได้ซื้อใบรับรอง) ให้กด **More info** → **Run anyway**

---

## ✨ ฟีเจอร์หลัก

- **คำแปลภาษาไทยตรงตามเกมจริง (Official Thai)** — ดึงข้อมูลโดยตรงจากไฟล์เกม Path of Exile 2 (Passive Skill Tree, สกิล, เจมเสริม, ไอเทม, ยูนิค, ม็อดทั้งหมด)
- **เรนเดอร์ภาษาไทยคมชัดไม่ซ้อนทับ** — ใช้เอนจิน Windows DirectWrite พร้อมฟอนต์ `Noto Sans Thai` ในตัว สระ/วรรณยุกต์ไม่ลอยและตัดคำไทยถูกต้อง
- **สลับภาษา `TH ↔ EN` ทันที** — กดปุ่ม **`ภาษา: ไทย (TH)`** ที่มุมล่างซ้าย (จดจำค่าไว้ใน `Settings.xml`)
- **กด `Alt` ค้างเพื่อแอบดูภาษาอังกฤษ** — ชี้เมาส์บนสกิลทรี / เจม / ไอเทม แล้วกด `Alt` ค้างไว้เพื่อเทียบคำอธิบายต้นฉบับภาษาอังกฤษได้ตลอดเวลา
- **ค้นหา 2 ภาษา ลื่นไหลไม่หน่วง** — ค้นหาในสกิลทรีและเจมได้ทั้งภาษาไทยและภาษาอังกฤษพร้อมกัน (ใช้ O(1) Index + Cache)
- **ก๊อปปี้ไอเทมจากเกมภาษาไทยมาวางได้ทันที (`Ctrl+C` → `Ctrl+V`)** — แปลงไอเทมภาษาไทยกลับเป็นรูปแบบมาตรฐานอังกฤษให้คำนวณอัตโนมัติในหน้า Items
- **ใช้ร่วมกับ `pobb.in` ได้ 100%** — นำเข้า/ส่งออกโค้ดบิลด์ข้ามกับ PoB2 ภาษาอังกฤษได้โดยไม่เพี้ยน
- **ป้องกันการอัพเดททับภาษาไทย** — โหมด Portable ปิด Auto-Update จากต้นฉบับให้แล้ว และมีปุ่ม **`อัพเดท (GitHub)`** มุมล่างซ้ายเพื่อเช็คเวอร์ชันใหม่

### วิธีย้ายบิลด์เมื่ออัพเดทเวอร์ชันใหม่
เพียงแตกไฟล์เวอร์ชันใหม่ลงโฟลเดอร์ใหม่ แล้วคัดลอกโฟลเดอร์ **`Builds/`** และไฟล์ **`Settings.xml`** จากโฟลเดอร์เดิมมาวางทับครับ

---

## 🛠️ สำหรับผู้พัฒนา / ผู้ดูแลโปรเจกต์

ดูรายละเอียดโครงสร้างโค้ด, การดึงข้อมูลภาษาไทยใหม่เมื่อเกมอัพเดท (`tools/extract_thai_data.py`), และการทดสอบ LuaJIT (`tools/run_lua_tests.py`) ได้ที่ [README_THAI.md](README_THAI.md)

### วิธีออกเวอร์ชันใหม่บน GitHub Releases (อัตโนมัติใน 1 คลิก)
1. *(เมื่อเกม PoE2 มีแพตช์ใหม่)* อัพเดทข้อมูลภาษาไทย:
   ```powershell
   python tools/extract_thai_data.py --game-dir auto
   python tools/test_extractor.py
   python tools/run_lua_tests.py
   ```
2. Push การเปลี่ยนแปลงขึ้น `main` แล้วสร้าง Tag รูปแบบ `v*-thai*` (เช่น `v0.27.0-thai.2`):
   ```powershell
   git tag v0.27.0-thai.2
   git push origin v0.27.0-thai.2
   ```
   *(หรือไปที่แท็บ **Actions** → **Build & Release PoB2 Thai Portable** → กด **Run workflow**)*
3. GitHub Actions จะคอมไพล์ `SimpleGraphic.dll` ภาษาไทย รันชุดทดสอบ แพ็กไฟล์ `PathOfBuilding-PoE2-Thai-Portable.zip` และเผยแพร่ขึ้นหน้า **Releases** ให้อัตโนมัติ

---

## 📜 สัญญาอนุญาต (License)
อ้างอิงจาก [Path of Building Community (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) ภายใต้สัญญาอนุญาต [MIT License](LICENSE.md)
