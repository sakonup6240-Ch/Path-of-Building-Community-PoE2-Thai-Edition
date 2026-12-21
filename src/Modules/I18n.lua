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
	statStaticEnToTh = {},
	statStaticThToEn = {},
	statDynamic = {},
	-- Fast bucketed index for dynamic stat templates (keyed by normalised anchor word)
	statDynamicByFirstWord = {},
	statDynamicFallback = {},
	_cache = {},
	_cacheCount = 0,
	_maxCache = 12000,
}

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
	end

	local stats = safeLoadTable("Data/Thai/StatTemplates")
	if stats then
		i18n.statStaticEnToTh = stats.staticEnToTh or {}
		i18n.statStaticThToEn = stats.staticThToEn or {}
		i18n.statDynamic = stats.dynamic or {}
	end

	i18n.statDynamicByFirstWord = {}
	i18n.statDynamicFallback = {}
	for _, rule in ipairs(i18n.statDynamic) do
		local anchor = extractAnchorWord(rule.en)
		if anchor then
			local bucket = i18n.statDynamicByFirstWord[anchor]
			if not bucket then
				bucket = {}
				i18n.statDynamicByFirstWord[anchor] = bucket
			end
			t_insert(bucket, rule)
		else
			t_insert(i18n.statDynamicFallback, rule)
		end
	end

	i18n.ClearCache()
end

function i18n.ClearCache()
	i18n._cache = {}
	i18n._cacheCount = 0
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
function i18n.TranslateStatLineThai(enLine)
	if type(enLine) ~= "string" or enLine == "" then
		return nil
	end
	local exact = i18n.statStaticEnToTh[enLine] or i18n.game[enLine] or i18n.ui[enLine]
	if exact then
		return exact
	end

	-- Match against bucketed dynamic stat templates using words present in enLine
	local triedBuckets = {}
	for word in enLine:gmatch("[A-Za-z][A-Za-z]+") do
		if #word >= 3 then
			local lw = word:lower()
			if not triedBuckets[lw] then
				triedBuckets[lw] = true
				local bucket = i18n.statDynamicByFirstWord[lw]
				if bucket then
					for _, rule in ipairs(bucket) do
						local captures = { s_match(enLine, rule.enPat) }
						if captures[1] ~= nil then
							return formatTemplateWithArgs(rule.th, captures, rule.enOrder)
						end
					end
				end
			end
		end
	end

	for _, rule in ipairs(i18n.statDynamicFallback) do
		local captures = { s_match(enLine, rule.enPat) }
		if captures[1] ~= nil then
			return formatTemplateWithArgs(rule.th, captures, rule.enOrder)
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
