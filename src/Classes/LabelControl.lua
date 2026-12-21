-- Path of Building
--
-- Class: Label Control
-- Simple text label.
--
---@class LabelControl: Control
local LabelClass = newClass("LabelControl", "Control")

---@param anchor? Anchor
---@param rect? Rect
---@param label? Prop<string>
function LabelClass:LabelControl(anchor, rect, label)
	self:Control(anchor, rect)
	self.label = label
	self.width = function()
		local text = self:GetProperty("label")
		if i18n then
			text = i18n.T(text)
		end
		return DrawStringWidth(self:GetProperty("height"), "VAR", text)
	end
	return self
end

function LabelClass:Draw()
	local x, y = self:GetPos()
	local text = self:GetProperty("label")
	if i18n then
		text = i18n.T(text)
	end
	DrawString(x, y, "LEFT", self:GetProperty("height"), "VAR", text)
end
