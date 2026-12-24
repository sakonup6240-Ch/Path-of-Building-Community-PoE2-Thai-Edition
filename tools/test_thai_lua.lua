-- End-to-end LuaJIT verification tests for PoB2 Thai Edition (with REAL Official PoE2 Thai data!)

package.path = "src/?.lua;" .. package.path

-- Minimal host stubs matching SimpleGraphic's runtime environment
local altHeld = false
function IsKeyDown(key)
	if key == "ALT" then
		return altHeld
	end
	return false
end

function PLoadModule(modName)
	local ok, res = pcall(require, modName)
	if not ok then
		return res
	end
	return nil, res
end

local i18n = require("Modules/I18n")

local function assertEq(actual, expected, label)
	if actual ~= expected then
		error(string.format("[FAIL] %s\n  expected: %q\n  actual:   %q", label, tostring(expected), tostring(actual)))
	end
end

local function assertTrue(cond, label)
	if not cond then
		error("[FAIL] " .. label)
	end
end

-- 1. Verify Official PoE2 Thai datasets loaded cleanly in LuaJIT
local gsCount = 0
for _ in pairs(i18n.game) do gsCount = gsCount + 1 end
assertTrue(gsCount > 20000, "Official GameStrings loaded (>20k entries), got " .. gsCount)
assertTrue(#i18n.statDynamic > 20000, "Official dynamic StatTemplates loaded (>20k), got " .. #i18n.statDynamic)

-- Verify GGG <size:37>{...} markup was cleanly stripped
assertEq(i18n.LookupGameThai("Fireball"), "บอลไฟ", "Official Fireball stripped of <size:37>{}")
assertEq(i18n.LookupGameThai("Spark"), "ประกายสายฟ้า", "Official Spark stripped of <size:37>{}")

-- 2. UI Translation + Color Escape Preservation + Trailing Colon
assertEq(i18n.T("Options"), "ตั้งค่า", "UI button exact")
assertEq(i18n.T("^7Options"), "^7ตั้งค่า", "UI button with color code")
assertEq(i18n.T("^x50E050Update Ready"), "^x50E050พร้อมอัปเดต", "UI color-prefixed key")
assertEq(i18n.T("Level:"), "เลเวล:", "UI trailing colon")
assertEq(i18n.T("Total DPS:"), "DPS รวม:", "UI inferred colon")

-- 3. Real Official PoE2 Dynamic Stat Translation (Forward EN -> TH)
assertEq(i18n.TranslateTooltipLine("+58 to maximum Life"), "พลังชีวิตสูงสุด +58", "Official PoE2 maximum Life")
assertEq(i18n.TranslateTooltipLine("^x8888FFAdds 12 to 24 Fire Damage"), "^x8888FFเสริมความเสียหาย ไฟ 12 ถึง 24", "Official PoE2 Fire Damage with color")
assertEq(
	i18n.TranslateTooltipLine("+25% to Cold Resistance ^8(Not supported in PoB yet)"),
	"ค่าต้านทาน น้ำแข็ง +25% ^8(ยังไม่รองรับการคำนวณใน PoB)",
	"Official PoE2 Cold Resistance with unsupported suffix"
)
assertEq(i18n.TranslateTooltipLine("Quality: +20%"), "คุณภาพ: +20%", "Key: Value tooltip line")

-- 4. Alt-Peek English & TH/EN Language Toggle
altHeld = true
assertEq(i18n.GetDisplayStateKey(), "th:alt", "Alt-peek state key")
assertEq(i18n.TranslateTooltipLine("+58 to maximum Life"), "+58 to maximum Life", "Alt-peek shows EN")
altHeld = false
assertEq(i18n.GetDisplayStateKey(), "th", "Normal Thai state key")
assertEq(i18n.TranslateTooltipLine("+58 to maximum Life"), "พลังชีวิตสูงสุด +58", "Back to Thai after releasing Alt")

i18n.ToggleLanguage()
assertEq(i18n.IsThai(), false, "Toggle to EN")
assertEq(i18n.T("Options"), "Options", "UI returns EN when lang=en")
i18n.ToggleLanguage()
assertEq(i18n.IsThai(), true, "Toggle back to TH")

-- 5. Real Official PoE2 Thai Item Clipboard Reverse Parser (Ctrl+C from PoE2 Thai -> Canonical EN)
local rubyRingTh = i18n.LookupGameThai("Ruby Ring") or "แหวนทับทิม"
i18n.reverseNames[rubyRingTh] = "Ruby Ring"

local thaiItem = table.concat({
	"ชนิดไอเทม: แหวน",
	"ระดับความหายาก: แรร์",
	"วงแหวนแห่งพายุ",
	rubyRingTh,
	"--------",
	"เงื่อนไข:",
	"เลเวล: 42",
	"--------",
	"เลเวลไอเทม: 65",
	"--------",
	"มอบสกิล: เลเวล 14 บอลไฟ",
	"--------",
	"ค่าต้านทาน ไฟ +24% (ม็อดแฝง)",
	"--------",
	"พลังชีวิตสูงสุด +58",
	"ค่าต้านทาน น้ำแข็ง +32%",
	"เสริมความเสียหาย ไฟ 12 ถึง 24",
	"เพิ่มความเร็วในการโจมตี 15%",
	"--------",
	"มีมลทิน",
}, "\r\n")

local enItem = i18n.TranslateThaiItemToEnglish(thaiItem)
local expectedEn = table.concat({
	"Item Class: Rings",
	"Rarity: Rare",
	"Thai Rare Item",
	"Ruby Ring",
	"--------",
	"Requirements:",
	"Level: 42",
	"--------",
	"Item Level: 65",
	"--------",
	"Grants Skill: Level 14 Fireball",
	"--------",
	"+24% to Fire Resistance (implicit)",
	"--------",
	"+58 to maximum Life",
	"+32% to Cold Resistance",
	"Adds 12 to 24 Fire Damage",
	"15% increased Attack Speed",
	"--------",
	"Corrupted",
}, "\n")

assertEq(enItem, expectedEn, "Full real official PoE2 Thai Rare item reverse translation")

-- 6. Range Stat Mods (Unique/Rare DB), Inline Color Configs & Dynamic Tooltip/Comparison Phrases
assertEq(i18n.TranslateTooltipLine("+(40-60) to maximum Life"), "พลังชีวิตสูงสุด +(40-60)", "Range single-arg stat")
assertEq(i18n.TranslateTooltipLine("Adds (10-15) to (20-30) Fire Damage"), "เสริมความเสียหาย ไฟ (10-15) ถึง (20-30)", "Range two-arg stat")
assertEq(i18n.T("Are you always on Full ^xE05030Life?"), "พลังชีวิตเต็มตลอดเวลาหรือไม่?", "Config label with inline color code")
assertEq(i18n.TranslateTooltipLine("^7Equipping this item will give you:"), "^7การสวมใส่ไอเทมนี้จะให้ผล:", "Item compare header")
assertEq(i18n.TranslateTooltipLine("Requires Level 42, 50 Str, 30 Dex"), "เงื่อนไข: เลเวล 42, ความแข็งแกร่ง 50, ความคล่องแคล่ว 30", "Requirements dynamic line")
assertEq(i18n.TranslateTooltipLine("Grants Skill: Level 14 Fireball"), "มอบสกิล: เลเวล 14 บอลไฟ", "Grants Skill dynamic line")
assertEq(i18n.TranslateTooltipLine("  +12.5% Total DPS (+1,234.5)"), "  +12.5% DPS รวม (+1,234.5)", "Comparison delta stat line")
assertEq(i18n.TranslateTooltipLine("3 points to allocate"), "ใช้ 3 แต้มในการอัป", "Passive allocate count")
assertEq(i18n.TranslateTooltipLine("Cast Time: 0.70 sec"), "เวลาร่าย: 0.70 วินาที", "Cast time dynamic line")

-- 7. Non-Thai English item passes through completely untouched
local plainEn = "Rarity: Normal\nRuby Ring\n--------\n+20% to Fire Resistance (implicit)"
assertEq(i18n.TranslateThaiItemToEnglish(plainEn), plainEn, "English item passthrough")

-- 7b. Real PoE2 Thai client clipboard quirks: ความหายาก, ZWSP (\u200B), single-line Requires,
--     official Grants Skill order ("บอลไฟ เลเวล 14"), English "(implicit)" tag, and Magic item base matching
local zwsp = "\226\128\139"
local realPoe2Item = table.concat({
	"ชนิดไอเทม: ไม้พลองวรยุทธ์",
	"ความหายาก: แรร์",
	"พายุ" .. zwsp .. "คลั่ง",
	"Ruby Ring" .. zwsp,
	"--------",
	"ค่าคุณภาพ: +20% (augmented)",
	"โอกาสบล็อค: 26%",
	"จำนวนครั้งการโจมตีต่อวินาที: 1.45 (augmented)",
	"เวลารีโหลด: 0.75 วิ",
	"--------",
	"ต้องการ: เลเวล 65, 118 ความแข็งแกร่ง, 56 ความฉลาด (ไม่ตรงตามเงื่อนไข)",
	"--------",
	"รู: S S",
	"--------",
	"ให้สกิล: " .. (i18n.game["Fireball"] or "บอลไฟ") .. " เลเวล 14",
	"--------",
	i18n.TranslateStatLineThai("+24% to Fire Resistance") .. " (implicit)",
	"--------",
	"ถูกสะท้อน",
	"พิสุทธิ์",
}, "\r\n")

local realPoe2En = i18n.TranslateThaiItemToEnglish(realPoe2Item)
local expectedRealPoe2En = table.concat({
	"Item Class: Quarterstaves",
	"Rarity: Rare",
	"Thai Rare Item",
	"Ruby Ring",
	"--------",
	"Quality: +20% (augmented)",
	"Block chance: 26%",
	"Attacks per Second: 1.45 (augmented)",
	"Reload Time: 0.75 sec",
	"--------",
	"Requires: Level 65, 118 Str, 56 Int (unmet)",
	"--------",
	"Sockets: S S",
	"--------",
	"Grants Skill: Level 14 Fireball",
	"--------",
	"+24% to Fire Resistance (implicit)",
	"--------",
	"Mirrored",
	"Sanctified",
}, "\n")
assertEq(realPoe2En, expectedRealPoe2En, "Real PoE2 Thai clipboard quirks (ความหายาก, ZWSP, Requires, English implicit tag)")
assertTrue(not realPoe2En:find("?", 1, true), "Translated Thai item must not contain '?'")

local magicThaiItem = table.concat({
	"ชนิดไอเทม: ไม้พลองวรยุทธ์",
	"ความหายาก: เมจิก",
	"อันทรงพลัง สุ่มไม้พลองวรยุทธ์ แห่งเปลวเพลิง",
}, "\n")
local magicEn = i18n.TranslateThaiItemToEnglish(magicThaiItem)
assertEq(magicEn, "Item Class: Quarterstaves\nRarity: Magic\nRandom Quarterstaff", "Thai Magic item base type extraction")

-- 8. Performance benchmark: simulate translating 10,000 passive tree stat lines (mixed matched + unmatched)
local benchLines = {
	"+10 to Strength",
	"+58 to maximum Life",
	"15% increased Attack Speed",
	"Adds 12 to 24 Fire Damage",
	"+(40-60) to maximum Life",
	"20% increased Physical Damage with Two Handed Melee Weapons",
	"Some custom passive line that has no dynamic template 99%",
	"+12% to Fire Resistance",
	"10% increased Movement Speed",
	"25% increased Critical Hit Chance",
}
local t0 = os.clock()
for i = 1, 10000 do
	-- Use unique numbers on first 2000 calls to measure cold skeleton lookup, then warm cache
	local line = benchLines[(i % #benchLines) + 1]
	if i <= 2000 then
		line = line:gsub("10", tostring(i), 1)
	end
	i18n.TranslateStatLineThai(line)
end
local elapsedMs = (os.clock() - t0) * 1000
assertTrue(elapsedMs < 150, string.format("10k passive stat translations must be <150ms, took %.1fms", elapsedMs))

print(string.format("[PASS] All LuaJIT Thai tests passed! (GameStrings=%d, DynamicStats=%d, 10k bench=%.1fms)", gsCount, #i18n.statDynamic, elapsedMs))
