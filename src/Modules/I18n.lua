-- Path of Building (PoE2) - Thai Localization (i18n) Module
-- Keeps the core calculation engine & Build XML 100% canonical English while
-- providing fast display-only Thai translation, TH/EN toggling, Alt-to-peek EN
-- tooltips, bilingual search, and Thai item clipboard reverse parsing.

local t_insert = table.insert
local t_concat = table.concat
local s_gsub = string.gsub
local s_match = string.match
local s_find = string.find

i18n = {
	lang = "th",          -- "th" or "en"
	altPeekEnabled = true,
	ui = {},
	game = {},
	reverseHeaders = {},
	reverseNames = {},
	reverseBaseItems = {},
	statStaticEnToTh = {},
	statStaticThToEn = {},
	statDynamic = {},
	-- Fast O(1) skeleton hash indexes for dynamic stat templates (forward EN->TH & reverse TH->EN)
	statBySkeleton = {},
	statReverseBySkeleton = {},
	_cache = {},
	_cacheCount = 0,
	_statCache = {},
	_statCacheCount = 0,
	_maxCache = 24000,
}

local function toStatSkeleton(str)
	-- Normalise placeholders ({0}, {1}) and numbers/ranges (58, -12.5, (40-60), +25) -> "#"
	-- so any stat line hashes directly in O(1) to the 1-3 matching template rules.
	return (str
		:gsub("{%d+}", "#")
		:gsub("%([%+%-]?%d+%.?%d*%-%d+%.?%d*%)", "#")
		:gsub("%d+%.?%d*", "#")
		:gsub("[%+%-%s]*#", "#"))
end

i18n.ToStatSkeleton = toStatSkeleton

local function safeLoadTable(modPath)
	if PLoadModule then
		local err, tbl = PLoadModule(modPath)
		if not err and type(tbl) == "table" then
			return tbl
		end
	else
		local ok, tbl = pcall(require, modPath:gsub("/", "."))
		if ok and type(tbl) == "table" then
			return tbl
		end
	end
	return nil
end

local function extractAnchorWord(enTpl)
	-- Pick the first purely-alphabetic English word (>= 3 chars) from the template
	-- to bucket dynamic rules so runtime tooltip translation avoids O(N) scans.
	for word in enTpl:gmatch("[A-Za-z][A-Za-z]+") do
		if #word >= 3 then
			return word:lower()
		end
	end
	return nil
end

function i18n.Load()
	i18n.ui = safeLoadTable("Data/Thai/UI") or {}
	i18n.game = safeLoadTable("Data/Thai/GameStrings") or {}

	local rev = safeLoadTable("Data/Thai/ReverseNames")
	if rev then
		i18n.reverseHeaders = rev.headers or {}
		i18n.reverseNames = rev.names or {}
		i18n.reverseBaseItems = rev.baseItems or {}
	end

	local stats = safeLoadTable("Data/Thai/StatTemplates")
	if stats then
		i18n.statStaticEnToTh = stats.staticEnToTh or {}
		i18n.statStaticThToEn = stats.staticThToEn or {}
		i18n.statDynamic = stats.dynamic or {}
	end

	i18n.statBySkeleton = {}
	i18n.statReverseBySkeleton = {}
	for _, rule in ipairs(i18n.statDynamic) do
		local enSkel = toStatSkeleton(rule.en)
		local enBucket = i18n.statBySkeleton[enSkel]
		if not enBucket then
			enBucket = {}
			i18n.statBySkeleton[enSkel] = enBucket
		end
		t_insert(enBucket, rule)

		local thSkel = toStatSkeleton(rule.th)
		local thBucket = i18n.statReverseBySkeleton[thSkel]
		if not thBucket then
			thBucket = {}
			i18n.statReverseBySkeleton[thSkel] = thBucket
		end
		t_insert(thBucket, rule)
	end

	i18n.ClearCache()
end

function i18n.ClearCache()
	i18n._cache = {}
	i18n._cacheCount = 0
	i18n._statCache = {}
	i18n._statCacheCount = 0
end

function i18n.IsThai()
	return i18n.lang == "th"
end

function i18n.SetLanguage(lang)
	if lang ~= "th" and lang ~= "en" then
		lang = "th"
	end
	if i18n.lang ~= lang then
		i18n.lang = lang
		i18n.ClearCache()
	end
end

function i18n.ToggleLanguage()
	i18n.SetLanguage(i18n.lang == "th" and "en" or "th")
	return i18n.lang
end

function i18n.IsPeekingEnglish()
	return i18n.altPeekEnabled and i18n.lang == "th" and IsKeyDown and IsKeyDown("ALT")
end

function i18n.GetDisplayStateKey()
	if i18n.lang ~= "th" then
		return "en"
	end
	return i18n.IsPeekingEnglish() and "th:alt" or "th"
end

-- Detect whether a UTF-8 string contains Thai script codepoints (U+0E00..U+0E7F)
function i18n.IsThaiText(str)
	if type(str) ~= "string" or str == "" then
		return false
	end
	return s_find(str, "\224[\184\185][\128-\191]") ~= nil
end

local function splitLeadingColor(str)
	local prefix = ""
	local rest = str
	while true do
		local code = s_match(rest, "^(%^%d)") or s_match(rest, "^(%^[xX]%x%x%x%x%x%x)")
		if not code then
			break
		end
		prefix = prefix .. code
		rest = rest:sub(#code + 1)
	end
	return prefix, rest
end

local function formatTemplateWithArgs(tpl, orderedArgs, argOrder)
	local byIdx = {}
	for i, slot in ipairs(argOrder) do
		byIdx[slot] = orderedArgs[i]
	end
	return (s_gsub(tpl, "{(%d+)}", function(idxStr)
		local v = byIdx[tonumber(idxStr)]
		return v ~= nil and v or ("{" .. idxStr .. "}")
	end))
end

-- Exact lookup in UI or Official GameStrings tables (always returns Thai or nil)
function i18n.LookupGameThai(enText)
	if type(enText) ~= "string" or enText == "" then
		return nil
	end
	return i18n.game[enText] or i18n.ui[enText] or i18n.statStaticEnToTh[enText]
end

-- Translate an English stat / modifier line to Thai (always returns Thai or nil if unmatched)
-- Uses O(1) skeleton hash lookup + positive/negative memoization so searching 3,000+ passive nodes is instant.
function i18n.TranslateStatLineThai(enLine)
	if type(enLine) ~= "string" or enLine == "" then
		return nil
	end

	local cached = i18n._statCache[enLine]
	if cached ~= nil then
		return cached or nil
	end

	local result = i18n.statStaticEnToTh[enLine] or i18n.game[enLine] or i18n.ui[enLine]
	if not result then
		local skel = toStatSkeleton(enLine)
		local bucket = i18n.statBySkeleton[skel]
		if bucket then
			for i = 1, #bucket do
				local rule = bucket[i]
				local captures = { s_match(enLine, rule.enPat) }
				if captures[1] ~= nil then
					result = formatTemplateWithArgs(rule.th, captures, rule.enOrder)
					break
				end
			end
		end
	end

	if i18n._statCacheCount < i18n._maxCache then
		i18n._statCache[enLine] = result or false
		i18n._statCacheCount = i18n._statCacheCount + 1
	end
	return result
end

local function stripPoBEscapes(str)
	if not str then return "" end
	return (str:gsub("%^[xX]%x%x%x%x%x%x", ""):gsub("%^%d", ""))
end

-- Dynamic UI/Tooltip phrases commonly generated at runtime with numbers or names
local function translateDynamicTooltipPhrase(core)
	-- 1. Comparison headers (hovering Passive nodes, Items, Gems)
	if core == "Equipping this item will give you:" then return "การสวมใส่ไอเทมนี้จะให้ผล:" end
	if core == "Removing this item will give you:" then return "การถอดไอเทมนี้จะให้ผล:" end
	if core == "Allocating this node will give you:" then return "การอัปโนดนี้จะให้ผล:" end
	if core == "Unallocating this node will give you:" then return "การถอดโนดนี้จะให้ผล:" end
	if core == "Selecting this gem will give you:" then return "การเลือกเจมนี้จะให้ผล:" end
	if core == "Activating this skill will give you:" then return "การเปิดใช้สกิลนี้จะให้ผล:" end
	if core == "Deactivating this skill will give you:" then return "การปิดใช้สกิลนี้จะให้ผล:" end
	if core == "Activating this flask will give you:" then return "การกดใช้ขวดยานี้จะให้ผล:" end
	if core == "Currently allocated" then return "อัปแล้ว" end
	if core == "Not allocated" then return "ยังไม่ได้อัป" end

	local slotName = s_match(core, "^Equipping this item in (.+) will give you:$")
	if slotName then
		local slotTh = i18n.ui[slotName] or i18n.game[slotName] or slotName
		return "การสวมใส่ไอเทมนี้ในช่อง " .. slotTh .. " จะให้ผล:"
	end

	local replaceTarget = s_match(core, "^Replacing (.+) with this item will give you:$")
	if replaceTarget then
		return "การเปลี่ยน " .. replaceTarget .. " เป็นไอเทมนี้จะให้ผล:"
	end

	-- 2. Passive tree point counts
	local ptsAlloc = s_match(core, "^(%d+) points? to allocate$")
	if ptsAlloc then return "ใช้ " .. ptsAlloc .. " แต้มในการอัป" end
	local ptsRefund = s_match(core, "^(%d+) points? to refund$")
	if ptsRefund then return "ได้คืน " .. ptsRefund .. " แต้มเมื่อถอด" end

	-- 3. Requirements line (e.g., "Requires Level 42, 50 Str, 30 Dex")
	local reqRest = s_match(core, "^Requires (.+)$")
	if reqRest then
		local thReq = reqRest
			:gsub("Level (%d+)", "เลเวล %1")
			:gsub("(%d+) Str", "ความแข็งแกร่ง %1")
			:gsub("(%d+) Dex", "ความคล่องแคล่ว %1")
			:gsub("(%d+) Int", "ความฉลาด %1")
		return "เงื่อนไข: " .. thReq
	end

	-- 4. Grants Skill & Allocates Notable
	local gsLvl, gsName = s_match(core, "^Grants Skill: Level (%d+) (.+)$")
	if gsLvl and gsName then
		local gsTh = i18n.LookupGameThai(gsName) or gsName
		return "มอบสกิล: เลเวล " .. gsLvl .. " " .. gsTh
	end
	local allocName = s_match(core, "^Allocates (.+)$")
	if allocName then
		local allocTh = i18n.LookupGameThai(allocName) or allocName
		return "มอบโนด " .. allocTh
	end

	-- 5. Gem Level / Cooldown / Cast Time
	local maxLvl = s_match(core, "^Level (%d+) %(Max%)$")
	if maxLvl then return "เลเวล " .. maxLvl .. " (สูงสุด)" end
	local plainLvl = s_match(core, "^Level (%d+)$")
	if plainLvl then return "เลเวล " .. plainLvl end

	local castSec = s_match(core, "^Cast Time: (.+) sec$")
	if castSec then return "เวลาร่าย: " .. castSec .. " วินาที" end
	local cdSec = s_match(core, "^Cooldown Time: (.+) sec$")
	if cdSec then return "คูลดาวน์: " .. cdSec .. " วินาที" end
	local atkSpd = s_match(core, "^Attack Speed: (.+) of base$")
	if atkSpd then return "ความเร็วโจมตี: " .. atkSpd .. " ของพื้นฐาน" end
	local atkDmg = s_match(core, "^Attack Damage: (.+) of base$")
	if atkDmg then return "ความเสียหายโจมตี: " .. atkDmg .. " ของพื้นฐาน" end

	-- 6. Comparison delta lines like "  +12.5% Total DPS (+1,234.5)" or "Total DPS: +12.5%"
	local leadSp, deltaVal, statLbl, tailRest = s_match(core, "^(%s*)([%+%-]?[%d,%.]+%%?)%s+([^%(]+)(.*)$")
	if deltaVal and statLbl then
		local cleanStat = statLbl:gsub("%s+$", "")
		local statTh = i18n.ui[cleanStat] or i18n.game[cleanStat]
		if statTh then
			return leadSp .. deltaVal .. " " .. statTh .. (tailRest ~= "" and (" " .. tailRest:gsub("^%s+", "")) or "")
		end
	end

	return nil
end

-- General UI label translator (respects current language; preserves PoB color escapes)
function i18n.T(text)
	if type(text) ~= "string" or text == "" or i18n.lang ~= "th" then
		return text
	end
	-- Direct full-string hit (including color-prefixed keys like "^x50E050Update Ready")
	local direct = i18n.ui[text] or i18n.game[text]
	if direct then
		return direct
	end

	local cached = i18n._cache[text]
	if cached ~= nil then
		return cached
	end

	local prefix, core = splitLeadingColor(text)
	local translated = i18n.ui[core] or i18n.game[core]

	-- Handle trailing colon labels like "Level:" or "Armour:"
	if not translated and core:sub(-1) == ":" then
		local base = core:sub(1, -2)
		local baseTh = i18n.ui[base] or i18n.game[base]
		if baseTh then
			translated = baseTh .. ":"
		end
	end

	-- Fallback: strip inline color codes (common in ConfigOptions like "Are you always on Full ^xE05030Life?")
	if not translated and core:find("^", 1, true) then
		local stripped = stripPoBEscapes(core)
		local strippedTh = i18n.ui[stripped] or i18n.game[stripped]
		if strippedTh then
			translated = strippedTh
		elseif stripped:sub(-1) == ":" then
			local baseTh = i18n.ui[stripped:sub(1, -2)] or i18n.game[stripped:sub(1, -2)]
			if baseTh then
				translated = baseTh .. ":"
			end
		end
	end

	local result = translated and (prefix .. translated) or text
	if i18n._cacheCount < i18n._maxCache then
		i18n._cache[text] = result
		i18n._cacheCount = i18n._cacheCount + 1
	end
	return result
end

-- Tooltip / Mod line translator (respects TH/EN toggle AND Alt-to-peek English!)
function i18n.TranslateTooltipLine(line)
	if type(line) ~= "string" or line == "" or i18n.lang ~= "th" or i18n.IsPeekingEnglish() then
		return line
	end

	local cached = i18n._cache["L:" .. line]
	if cached ~= nil then
		return cached
	end

	local prefix, core = splitLeadingColor(line)
	-- Preserve trailing PoB suffix tags like " ^8(Not supported in PoB yet)" or "{crafted}"
	local suffix = ""
	local coreClean, tailTag = s_match(core, "^(.-)( %^8%(Not supported in PoB yet%))$")
	if coreClean then
		core = coreClean
		suffix = " ^8(ยังไม่รองรับการคำนวณใน PoB)"
	end

	local translated = i18n.TranslateStatLineThai(core)
	if not translated then
		translated = translateDynamicTooltipPhrase(core)
	end
	if not translated then
		-- Handle "Key: Value" lines commonly shown in Item/Gem tooltips (e.g., "Quality: +20%")
		local k, v = s_match(core, "^([^:]+):%s*(.+)$")
		if k and v then
			local kTh = i18n.ui[k] or i18n.game[k]
			if kTh then
				local vPrefix, vCore = splitLeadingColor(v)
				local vTh = i18n.ui[vCore] or i18n.game[vCore] or vCore
				translated = kTh .. ": " .. vPrefix .. vTh
			end
		end
	end

	local result = translated and (prefix .. translated .. suffix) or (prefix .. core .. suffix)
	if i18n._cacheCount < i18n._maxCache then
		i18n._cache["L:" .. line] = result
		i18n._cacheCount = i18n._cacheCount + 1
	end
	return result
end

-- Initialize tables immediately on module load
i18n.Load()

local thaiItemParser = safeLoadTable("Modules/ThaiItemParser")
function i18n.TranslateThaiItemToEnglish(raw)
	if thaiItemParser and thaiItemParser.TranslateThaiItemToEnglish then
		return thaiItemParser.TranslateThaiItemToEnglish(raw, i18n)
	end
	return raw
end

return i18n
