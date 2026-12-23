-- Path of Building (PoE2) - Thai Item Clipboard Reverse Parser
-- Converts Thai item text copied from the PoE2 Thai client (Ctrl+C) into
-- canonical English PoB2 item text so Item.lua & ModParser calculate 100% accurately
-- and Build XML / pobb.in exports stay 100% compatible with English PoB2.

local t_insert = table.insert
local t_concat = table.concat
local s_match = string.match
local s_gsub = string.gsub

local ThaiItemParser = {}

local AFFIX_TAG_MAP = {
	["(ม็อดแฝง)"] = "(implicit)",
	["(เอนแชนต์)"] = "(enchant)",
	["(รูน)"] = "(rune)",
	["(แตกหัก)"] = "(fractured)",
	["(คราฟต์)"] = "(crafted)",
	["(มลทิน)"] = "(mutated)",
	["(ลบหลู่)"] = "(desecrated)",
}

local VALUE_TAG_REPLACEMENTS = {
	["%(เสริมพลัง%)"] = "(augmented)",
	["%(ไฟ%)"] = "(fire)",
	["%(น้ำแข็ง%)"] = "(cold)",
	["%(สายฟ้า%)"] = "(lightning)",
	["%(เคออส%)"] = "(chaos)",
	["%(กายภาพ%)"] = "(physical)",
	["%(ไม่ตรงตามเงื่อนไข%)"] = "(unmet)",
}

local function trim(s)
	return (s_gsub(s, "^%s*(.-)%s*$", "%1"))
end

local function formatEnTemplate(enTpl, captures, thOrder)
	local byIdx = {}
	for i, slot in ipairs(thOrder) do
		byIdx[slot] = captures[i]
	end
	return (s_gsub(enTpl, "{(%d+)}", function(idxStr)
		local v = byIdx[tonumber(idxStr)]
		return v ~= nil and v or ("{" .. idxStr .. "}")
	end))
end

local function translateValueTags(val)
	local out = val
	for pat, rep in pairs(VALUE_TAG_REPLACEMENTS) do
		out = s_gsub(out, pat, rep)
	end
	return out
end

local function lookupReverseName(thText, i18nRef)
	if not thText or thText == "" then
		return nil
	end
	return i18nRef.reverseNames[thText] or i18nRef.reverseHeaders[thText]
end

local function translateModLineToEnglish(line, i18nRef)
	local trimmed = trim(line)
	if trimmed == "" then
		return trimmed
	end

	-- Extract trailing affix tag e.g. " (ม็อดแฝง)" -> " (implicit)"
	local core = trimmed
	local enTag = ""
	for thTag, mappedTag in pairs(AFFIX_TAG_MAP) do
		if core:sub(-#thTag) == thTag then
			core = trim(core:sub(1, -#thTag - 1))
			enTag = " " .. mappedTag
			break
		end
	end

	-- 1. Static exact match
	local exact = i18nRef.statStaticThToEn[core]
	if exact then
		return exact .. enTag
	end

	-- 2. Dynamic stat template reverse match (O(1) skeleton hash lookup)
	local revBucket = i18nRef.statReverseBySkeleton and i18nRef.ToStatSkeleton and i18nRef.statReverseBySkeleton[i18nRef.ToStatSkeleton(core)]
	if revBucket then
		for i = 1, #revBucket do
			local rule = revBucket[i]
			local captures = { s_match(core, rule.thPat) }
			if captures[1] ~= nil then
				return formatEnTemplate(rule.en, captures, rule.thOrder) .. enTag
			end
		end
	end

	-- 3. Standalone header/flag fallback
	local hdr = i18nRef.reverseHeaders[core]
	if hdr then
		return hdr .. enTag
	end

	return trimmed
end

local function translateLine(line, sectionIdx, lineInSection, rarityEn, i18nRef)
	local trimmed = trim(line)
	if trimmed == "" or trimmed == "--------" then
		return trimmed
	end

	-- Ignore GGG advanced copy modifier metadata blocks e.g. "{ คำนำหน้า ... }"
	if trimmed:sub(1, 1) == "{" and trimmed:sub(-1) == "}" then
		return nil
	end

	-- Exact standalone flags (Corrupted, Mirrored, Unidentified, Requirements:)
	local noColon = trimmed:sub(-1) == ":" and trimmed:sub(1, -2) or trimmed
	if trimmed:sub(-1) == ":" then
		local hdr = i18nRef.reverseHeaders[noColon]
		if hdr then
			return hdr .. ":"
		end
	else
		local exactHdr = i18nRef.reverseHeaders[trimmed]
		if exactHdr then
			return exactHdr
		end
	end

	-- Key: Value lines (e.g., "ประเภทไอเทม: แหวน", "ระดับความหายาก: หายาก", "คุณภาพ: +20%")
	local key, val = s_match(trimmed, "^([^:]+):%s*(.+)$")
	if key and val then
		local kTrim = trim(key)
		local vTrim = trim(val)
		local enKey = i18nRef.reverseHeaders[kTrim]
		if enKey then
			if enKey == "Grants Skill" then
				-- e.g. "มอบสกิล: เลเวล 14 ลูกบอลไฟ" -> "Grants Skill: Level 14 Fireball"
				local lvl, skillTh = s_match(vTrim, "^เลเวล%s+(%d+)%s+(.+)$")
				if lvl and skillTh then
					local skillEn = lookupReverseName(trim(skillTh), i18nRef) or trim(skillTh)
					return "Grants Skill: Level " .. lvl .. " " .. skillEn
				end
			end
			local enVal
			if enKey == "Item Class" or enKey == "Rarity" then
				enVal = i18nRef.reverseHeaders[vTrim] or i18nRef.reverseNames[vTrim]
			else
				enVal = lookupReverseName(vTrim, i18nRef)
			end
			if enVal then
				return enKey .. ": " .. enVal
			end
			return enKey .. ": " .. translateValueTags(vTrim)
		end
	end

	-- Section 1: Item Name & Base Type lines
	if sectionIdx == 1 then
		local directName = lookupReverseName(trimmed, i18nRef)
		if directName then
			return directName
		end
		-- Handle "ยอดเยี่ยม <BaseName>" (Superior base items)
		local supRest = s_match(trimmed, "^ยอดเยี่ยม%s+(.+)$")
		if supRest then
			local baseEn = lookupReverseName(trim(supRest), i18nRef)
			if baseEn then
				return "Superior " .. baseEn
			end
		end
		-- For Rare item names (first title line after Rarity), preserve safe ASCII placeholder
		-- if it contains Thai characters so Item.lua never turns the title into "????"
		if rarityEn == "Rare" and lineInSection == 3 then
			return "Thai Rare Item"
		end
	end

	-- Modifier lines (sections >= 2)
	return translateModLineToEnglish(trimmed, i18nRef)
end

function ThaiItemParser.TranslateThaiItemToEnglish(raw, i18nRef)
	if type(raw) ~= "string" or raw == "" then
		return raw
	end
	i18nRef = i18nRef or i18n
	if not i18nRef or not i18nRef.IsThaiText(raw) then
		return raw
	end

	-- Strip UTF-8 BOM and normalize line endings
	local normalized = raw:gsub("^\239\187\191", ""):gsub("\r\n", "\n"):gsub("\r", "\n")

	local outLines = {}
	local sectionIdx = 1
	local lineInSection = 0
	local rarityEn = nil

	for line in (normalized .. "\n"):gmatch("([^\n]*)\n") do
		local trimmed = trim(line)
		if trimmed == "--------" then
			t_insert(outLines, "--------")
			sectionIdx = sectionIdx + 1
			lineInSection = 0
		else
			lineInSection = lineInSection + 1
			local translated = translateLine(line, sectionIdx, lineInSection, rarityEn, i18nRef)
			if translated ~= nil then
				if sectionIdx == 1 then
					local rVal = s_match(translated, "^Rarity:%s*(.+)$")
					if rVal then
						rarityEn = rVal
					end
				end
				t_insert(outLines, translated)
			end
		end
	end

	return t_concat(outLines, "\n")
end

return ThaiItemParser
