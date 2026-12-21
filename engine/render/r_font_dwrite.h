// SimpleGraphic Engine - Thai / Unicode DirectWrite Renderer
// Provides Windows DirectWrite text shaping, Thai combining mark stacking,
// Thai word-boundary line wrapping, and OpenGL ES 3.0 texture-array atlas caching.

#pragma once

#include <string>
#include <string_view>
#include <vector>
#include <cstdint>

class r_renderer_c;

class r_dwrite_c {
public:
	explicit r_dwrite_c(r_renderer_c* renderer);
	~r_dwrite_c();

	bool	IsAvailable() const;
	void	BeginFrame();

	int		MeasureLineWidth(int font, int height, std::u32string_view line);
	size_t	HitTestLineCursor(int font, int height, std::u32string_view line, int curX);
	void	DrawLine(float x, float y, int align, int height, col4_t col, int font, std::u32string_view line);

	// Word-wraps a single UTF-8 string (preserving PoB ^7 / ^xRRGGBB color escapes)
	// using DirectWrite's native Thai (th-TH) word breaker.
	std::vector<std::string> WrapString(int font, int height, std::string_view utf8Str, float maxWidth);

private:
	struct Impl;
	Impl* impl = nullptr;
};
