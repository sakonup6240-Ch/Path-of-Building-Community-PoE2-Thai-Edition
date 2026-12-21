# Path of Building Community (PoE2) — Thai Edition

โปรเจกต์พัฒนา **Path of Building Community (PoE2)** ภาษาไทยแบบครบวงจร โดยคง Engine คำนวณและรูปแบบ Build Code (`pobb.in` / XML) เป็นภาษาอังกฤษมาตรฐาน 100%

## โครงสร้างโปรเจกต์

- `SimpleGraphic/` — Fork ของ `PathOfBuilding-SimpleGraphic` ที่อัปเกรดเพิ่ม:
  - **Windows DirectWrite Renderer** (`engine/render/r_font_dwrite.cpp`) พร้อม OpenGL ES 3.0 Texture Array Atlas Cache สำหรับเรนเดอร์สระ/วรรณยุกต์ไทยและตัดคำภาษาไทย (`WrapString`)
  - **UTF-8 Keyboard Input** (`ui_main.cpp`) แก้ `KE_CHAR` ให้ส่งรหัส UTF-8 เต็มรูปแบบไปยัง Lua `OnChar`
  - **GitHub Actions CI** (`.github/workflows/main.yml`) รองรับ `workflow_dispatch` สำหรับ Build `SimpleGraphic.dll` บน `windows-latest` โดยไม่ต้องลง C++ toolchain ในเครื่อง
- `PathOfBuilding-PoE2/` — Fork ของ `PathOfBuilding-PoE2` พร้อมชั้นภาษาไทยแบบแยกส่วน (Thin Hooks):
  - `src/Modules/I18n.lua` — ระบบแปล UI, ข้อมูลเกม, ปุ่มสลับภาษา `TH / EN`, โหมดกด `Alt` ค้างดู Tooltip ภาษาอังกฤษ
  - `src/Modules/ThaiItemParser.lua` — ตัวแปลย้อนกลับสำหรับวางไอเทมที่ `Ctrl+C` มาจากเกม PoE2 ภาษาไทย (`Ctrl+V` → Canonical EN)
  - `src/Data/Thai/` — ตารางคำแปล `UI.lua`, `GameStrings.lua`, `ReverseNames.lua`, `StatTemplates.lua`
  - แก้ `EditControl.lua` ให้รองรับ UTF-8 Paste / Backspace / Delete และรองรับค้นหา 2 ภาษา (`PassiveTreeView.lua`, `GemSelectControl.lua`)
- `tools/` — สคริปต์ดึงข้อมูลและทดสอบอัตโนมัติ:
  - `extract_thai_data.py` — ดึงข้อมูล Official Thai จากไฟล์เกม PoE2 ในเครื่อง (`.datc64` + `.csd`) หรือ Web Fallback (`poe2db.tw/th`)
  - `test_extractor.py` — Unit tests สำหรับตัวดึงข้อมูล
  - `run_lua_tests.py` + `test_thai_lua.lua` — รัน LuaJIT จริง (`runtime/lua51.dll`) ตรวจ syntax ทุกไฟล์และทดสอบ i18n + Reverse Item Parser

---

## ขั้นตอนการใช้งานจริง

### 1. Build `SimpleGraphic.dll` ผ่าน GitHub Actions
1. Push โฟลเดอร์ `SimpleGraphic/` ขึ้น GitHub Repository ของคุณ
2. เปิดแท็บ **Actions** → เลือก **Build SimpleGraphic Thai DLL** → กด **Run workflow**
3. เมื่อ Build เสร็จ ดาวน์โหลด Artifact `SimpleGraphic-x64-windows.dll` แล้วนำไปวางแทนที่ไฟล์:
   `PathOfBuilding-PoE2/runtime/SimpleGraphic.dll`
4. *(แนะนำ)* วางไฟล์ฟอนต์ `NotoSansThai-Regular.ttf` / `NotoSansThai-Bold.ttf` (หรือ `Sarabun-Regular.ttf`) ไว้ที่ `PathOfBuilding-PoE2/runtime/SimpleGraphic/Fonts/` (หากไม่วาง โปรแกรมจะใช้ฟอนต์ `Leelawadee UI` ของ Windows อัตโนมัติ)

### 2. ดึงคำแปล Official Thai ครบทั้งเกม (ทุกแพตช์)
- **วิธีหลัก (จากไฟล์เกม PoE2 ในเครื่อง — แม่นยำ 100%):**
  1. วาง `bun_extract_file.exe` ไว้ที่ `PathOfBuilding-PoE2/src/Export/ggpk/bun_extract_file.exe`
  2. รันคำสั่ง:
     ```powershell
     python tools/extract_thai_data.py --game-dir auto
     ```
     หรือระบุโฟลเดอร์เกมเอง:
     ```powershell
     python tools/extract_thai_data.py --game-dir "D:\SteamLibrary\steamapps\common\Path of Exile 2"
     ```
- **วิธีสำรอง (Web Fallback จาก poe2db.tw/th):**
  ```powershell
  python tools/extract_thai_data.py --web-fallback
  ```

### 3. รันชุดทดสอบ
```powershell
python tools/test_extractor.py
python tools/run_lua_tests.py
```

### 4. การใช้งานในโปรแกรม
- คลิกปุ่ม **`ภาษา: ไทย (TH)`** มุมล่างซ้ายเพื่อสลับภาษา `TH ↔ EN` ทันที (บันทึกค่าใน `Settings.xml` อัตโนมัติ)
- กดปุ่ม **`Alt` ค้างไว้** ขณะชี้ Passive / Skill / Item Tooltip เพื่อสลับดูต้นฉบับภาษาอังกฤษทันที
- ค้นหาใน Passive Tree และ Gem Selector ได้ทั้งภาษาไทยและภาษาอังกฤษพร้อมกัน
- กด `Ctrl+C` ไอเทมจากเกม PoE2 ภาษาไทย แล้วกด `Ctrl+V` ในหน้า Items เพื่อแปลงกลับเป็น Canonical EN และคำนวณทันที
