// SimpleGraphic Engine - Thai / Unicode DirectWrite Renderer
// Provides Windows DirectWrite text shaping, Thai combining mark stacking,
// Thai word-boundary line wrapping, and OpenGL ES 3.0 texture-array atlas caching.

#include "r_local.h"
#include "r_font_dwrite.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#ifdef _WIN32

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <wrl/client.h>
#include <dwrite_3.h>
#include <d2d1.h>
#include <wincodec.h>

using Microsoft::WRL::ComPtr;

namespace {

constexpr int ATLAS_W = 2048;
constexpr int ATLAS_H = 2048;
constexpr int ATLAS_LAYERS = 4;
constexpr int ATLAS_PAD = 1;
constexpr size_t MAX_WIDTH_CACHE = 8192;

struct ColorSpan {
	uint32_t startUtf16 = 0;
	uint32_t lengthUtf16 = 0;
	col4_t color = { 1.0f, 1.0f, 1.0f, 1.0f };
};

struct ParsedLine {
	std::wstring plainUtf16;
	// Maps each UTF-16 code unit index in plainUtf16 -> UTF-32 codepoint index in original input.
	std::vector<size_t> utf16ToU32Index;
	std::vector<ColorSpan> spans;
	bool hasInlineColor = false;
	col4_t finalColor = { 1.0f, 1.0f, 1.0f, 1.0f };
};

static uint32_t PackColorRGBA8(const col4_t col) {
	auto toByte = [](float v) -> uint32_t {
		int iv = static_cast<int>(std::lround(std::clamp(v, 0.0f, 1.0f) * 255.0f));
		return static_cast<uint32_t>(iv & 0xFF);
	};
	return (toByte(col[0]) << 24) | (toByte(col[1]) << 16) | (toByte(col[2]) << 8) | toByte(col[3]);
}

static void AppendUtf32ToUtf16(std::wstring& out, std::vector<size_t>* indexMap, char32_t cp, size_t u32Index) {
	if (cp <= 0xFFFF) {
		out.push_back(static_cast<wchar_t>(cp));
		if (indexMap) indexMap->push_back(u32Index);
	}
	else if (cp <= 0x10FFFF) {
		char32_t v = cp - 0x10000;
		out.push_back(static_cast<wchar_t>(0xD800 + (v >> 10)));
		out.push_back(static_cast<wchar_t>(0xDC00 + (v & 0x3FF)));
		if (indexMap) {
			indexMap->push_back(u32Index);
			indexMap->push_back(u32Index);
		}
	}
	else {
		out.push_back(L'\uFFFD');
		if (indexMap) indexMap->push_back(u32Index);
	}
}

static ParsedLine ParsePoBLine(std::u32string_view str, const col4_t initialCol, bool collectSpans) {
	ParsedLine res;
	Vector4Copy(initialCol, res.finalColor);
	res.plainUtf16.reserve(str.size());
	res.utf16ToU32Index.reserve(str.size());

	col4_t curCol;
	Vector4Copy(initialCol, curCol);

	size_t spanStart = 0;
	auto flushSpan = [&]() {
		if (!collectSpans) return;
		uint32_t curLen = static_cast<uint32_t>(res.plainUtf16.size());
		if (curLen > spanStart) {
			ColorSpan sp;
			sp.startUtf16 = static_cast<uint32_t>(spanStart);
			sp.lengthUtf16 = curLen - sp.startUtf16;
			Vector4Copy(curCol, sp.color);
			res.spans.push_back(sp);
			spanStart = curLen;
		}
	};

	for (size_t idx = 0; idx < str.size();) {
		int escLen = IsColorEscape(str.substr(idx));
		if (escLen > 0) {
			flushSpan();
			ReadColorEscape(str.substr(idx), curCol);
			curCol[3] = 1.0f;
			res.hasInlineColor = true;
			idx += static_cast<size_t>(escLen);
			continue;
		}

		char32_t ch = str[idx];
		if (ch == U'\t') {
			for (int s = 0; s < 4; ++s) {
				AppendUtf32ToUtf16(res.plainUtf16, &res.utf16ToU32Index, U' ', idx);
			}
			++idx;
			continue;
		}

		AppendUtf32ToUtf16(res.plainUtf16, &res.utf16ToU32Index, ch, idx);
		++idx;
	}

	flushSpan();
	Vector4Copy(curCol, res.finalColor);
	return res;
}

struct AtlasKey {
	int font = 0;
	int height = 0;
	bool colorBaked = false;
	uint32_t baseColorRGBA = 0;
	std::u32string text;

	bool operator==(const AtlasKey& o) const {
		return font == o.font &&
			height == o.height &&
			colorBaked == o.colorBaked &&
			baseColorRGBA == o.baseColorRGBA &&
			text == o.text;
	}
};

struct AtlasKeyHash {
	size_t operator()(const AtlasKey& k) const noexcept {
		size_t h = std::hash<int>{}(k.font);
		h ^= std::hash<int>{}(k.height) + 0x9e3779b9 + (h << 6) + (h >> 2);
		h ^= std::hash<bool>{}(k.colorBaked) + 0x9e3779b9 + (h << 6) + (h >> 2);
		h ^= std::hash<uint32_t>{}(k.baseColorRGBA) + 0x9e3779b9 + (h << 6) + (h >> 2);
		for (char32_t c : k.text) {
			h ^= std::hash<uint32_t>{}(static_cast<uint32_t>(c)) + 0x9e3779b9 + (h << 6) + (h >> 2);
		}
		return h;
	}
};

struct WidthKey {
	int font = 0;
	int height = 0;
	std::wstring plainText;

	bool operator==(const WidthKey& o) const {
		return font == o.font && height == o.height && plainText == o.plainText;
	}
};

struct WidthKeyHash {
	size_t operator()(const WidthKey& k) const noexcept {
		size_t h = std::hash<int>{}(k.font);
		h ^= std::hash<int>{}(k.height) + 0x9e3779b9 + (h << 6) + (h >> 2);
		h ^= std::hash<std::wstring>{}(k.plainText) + 0x9e3779b9 + (h << 6) + (h >> 2);
		return h;
	}
};

struct AtlasEntry {
	int layer = 0;
	int atlasX = 0;
	int atlasY = 0;
	int bmpW = 0;
	int bmpH = 0;
	float drawOffsetX = 0.0f;
	float drawOffsetY = 0.0f;
	float logicalWidth = 0.0f;
	bool colorBaked = false;
	col4_t finalColor = { 1.0f, 1.0f, 1.0f, 1.0f };
};

} // namespace

struct r_dwrite_c::Impl {
	r_renderer_c* renderer = nullptr;
	bool comOwned = false;
	bool available = false;

	ComPtr<IDWriteFactory> dwriteFactory;
	ComPtr<IDWriteFontCollection> fontCollection;
	ComPtr<ID2D1Factory> d2dFactory;
	ComPtr<IWICImagingFactory> wicFactory;

	std::wstring uiFontFamily = L"Leelawadee UI";
	std::wstring monoFontFamily = L"Consolas";

	r_tex_c* atlasTex = nullptr;
	int curLayer = 0;
	int curX = ATLAS_PAD;
	int curY = ATLAS_PAD;
	int curShelfH = 0;
	bool atlasNeedsReset = false;

	std::unordered_map<AtlasKey, AtlasEntry, AtlasKeyHash> atlasCache;
	std::unordered_map<WidthKey, int, WidthKeyHash> widthCache;

	explicit Impl(r_renderer_c* r) : renderer(r) {
		Init();
	}

	~Impl() {
		delete atlasTex;
		atlasTex = nullptr;
		wicFactory.Reset();
		d2dFactory.Reset();
		fontCollection.Reset();
		dwriteFactory.Reset();
		if (comOwned) {
			CoUninitialize();
		}
	}

	void Init() {
		HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
		if (hr == S_OK || hr == S_FALSE) {
			comOwned = true;
		}
		else if (hr != RPC_E_CHANGED_MODE) {
			return;
		}

		hr = DWriteCreateFactory(
			DWRITE_FACTORY_TYPE_SHARED,
			__uuidof(IDWriteFactory),
			reinterpret_cast<IUnknown**>(dwriteFactory.GetAddressOf())
		);
		if (FAILED(hr) || !dwriteFactory) {
			return;
		}

		hr = D2D1CreateFactory(
			D2D1_FACTORY_TYPE_SINGLE_THREADED,
			d2dFactory.GetAddressOf()
		);
		if (FAILED(hr) || !d2dFactory) {
			return;
		}

		hr = CoCreateInstance(
			CLSID_WICImagingFactory,
			nullptr,
			CLSCTX_INPROC_SERVER,
			IID_PPV_ARGS(&wicFactory)
		);
		if (FAILED(hr) || !wicFactory) {
			return;
		}

		InitFonts();
		InitAtlasTexture();

		available = (atlasTex != nullptr);
		if (available && renderer && renderer->sys && renderer->sys->con) {
			char* narrowFamily = NarrowUTF8String(uiFontFamily.c_str());
			renderer->sys->con->Printf("DirectWrite Thai/Unicode renderer initialized (font: %s)\n",
				narrowFamily ? narrowFamily : "Leelawadee UI");
			FreeString(narrowFamily);
		}
	}

	void InitFonts() {
		// Try loading bundled Thai TrueType fonts from Fonts/ alongside system fonts.
		ComPtr<IDWriteFactory5> factory5;
		if (SUCCEEDED(dwriteFactory.As(&factory5)) && factory5) {
			ComPtr<IDWriteFontSetBuilder1> builder;
			if (SUCCEEDED(factory5->CreateFontSetBuilder(&builder)) && builder) {
				struct BundledFontCandidate {
					const wchar_t* familyName;
					std::vector<const wchar_t*> files;
				};
				const std::vector<BundledFontCandidate> candidates = {
					{ L"Noto Sans Thai", { L"NotoSansThai-Regular.ttf", L"NotoSansThai-Bold.ttf", L"NotoSansThai-SemiBold.ttf" } },
					{ L"Sarabun",        { L"Sarabun-Regular.ttf", L"Sarabun-Bold.ttf", L"Sarabun-Italic.ttf", L"Sarabun-BoldItalic.ttf" } },
					{ L"Kanit",          { L"Kanit-Regular.ttf", L"Kanit-Bold.ttf", L"Kanit-Italic.ttf" } },
				};

				std::vector<std::filesystem::path> searchDirs;
				searchDirs.push_back(std::filesystem::path(CFG_DATAPATH "Fonts"));
				if (renderer && renderer->sys) {
					searchDirs.push_back(renderer->sys->basePath / "SimpleGraphic" / "Fonts");
					searchDirs.push_back(renderer->sys->basePath / "Fonts");
				}

				std::wstring loadedFamily;
				bool addedAny = false;
				for (const auto& cand : candidates) {
					for (const auto& dir : searchDirs) {
						bool foundInDir = false;
						for (const wchar_t* fname : cand.files) {
							std::filesystem::path fullPath = dir / fname;
							std::error_code ec;
							if (std::filesystem::exists(fullPath, ec)) {
								ComPtr<IDWriteFontFile> fontFile;
								if (SUCCEEDED(factory5->CreateFontFileReference(fullPath.wstring().c_str(), nullptr, &fontFile)) && fontFile) {
									if (SUCCEEDED(builder->AddFontFile(fontFile.Get()))) {
										addedAny = true;
										foundInDir = true;
									}
								}
							}
						}
						if (foundInDir && loadedFamily.empty()) {
							loadedFamily = cand.familyName;
						}
					}
				}

				if (addedAny) {
					ComPtr<IDWriteFontSet> sysFontSet;
					if (SUCCEEDED(factory5->GetSystemFontSet(&sysFontSet)) && sysFontSet) {
						builder->AddFontSet(sysFontSet.Get());
					}
					ComPtr<IDWriteFontSet> mergedSet;
					if (SUCCEEDED(builder->CreateFontSet(&mergedSet)) && mergedSet) {
						ComPtr<IDWriteFontCollection1> col1;
						if (SUCCEEDED(factory5->CreateFontCollectionFromFontSet(mergedSet.Get(), &col1)) && col1) {
							fontCollection = col1;
							if (!loadedFamily.empty()) {
								uiFontFamily = loadedFamily;
							}
						}
					}
				}
			}
		}

		if (!fontCollection) {
			dwriteFactory->GetSystemFontCollection(&fontCollection, FALSE);
			// Verify preferred Windows Thai system fonts in priority order.
			const wchar_t* fallbacks[] = { L"Noto Sans Thai", L"Sarabun", L"Leelawadee UI", L"Tahoma", L"Segoe UI" };
			for (const wchar_t* fam : fallbacks) {
				UINT32 idx = 0;
				BOOL exists = FALSE;
				if (fontCollection && SUCCEEDED(fontCollection->FindFamilyName(fam, &idx, &exists)) && exists) {
					uiFontFamily = fam;
					break;
				}
			}
		}
	}

	void InitAtlasTexture() {
		auto img = std::make_unique<image_c>(renderer->sys->con);
		img->tex = gli::texture2d_array(gli::FORMAT_RGBA8_UNORM_PACK8, glm::ivec2(ATLAS_W, ATLAS_H), ATLAS_LAYERS, 1);
		std::memset(img->tex.data(), 0, img->tex.size());
		atlasTex = new r_tex_c(renderer->texMan, std::move(img), TF_CLAMP | TF_NOMIPMAP);
	}

	void ResetAtlas() {
		atlasCache.clear();
		curLayer = 0;
		curX = ATLAS_PAD;
		curY = ATLAS_PAD;
		curShelfH = 0;
		atlasNeedsReset = false;
		if (renderer) {
			renderer->lastFrameHash = 0;
		}
	}

	float ComputeFontSize(int height) const {
		// Scale DirectWrite em-size so Thai upper vowels + tone marks and lower vowels
		// stay legible and balanced within PoB's expected logical line height.
		return (std::max)(8.0f, static_cast<float>(height) * 0.78f);
	}

	ComPtr<IDWriteTextFormat> CreateTextFormat(int font, int height) {
		const wchar_t* family = uiFontFamily.c_str();
		DWRITE_FONT_WEIGHT weight = DWRITE_FONT_WEIGHT_NORMAL;
		DWRITE_FONT_STYLE style = DWRITE_FONT_STYLE_NORMAL;

		switch (font) {
		case F_FIXED:
			// Keep Thai font family for Thai lines so shaping stays consistent; DirectWrite
			// handles digits/Latin cleanly inside the Thai font.
			weight = DWRITE_FONT_WEIGHT_NORMAL;
			break;
		case F_VAR_BOLD:
			weight = DWRITE_FONT_WEIGHT_BOLD;
			break;
		case F_FONTIN_SC:
			weight = DWRITE_FONT_WEIGHT_SEMI_BOLD;
			break;
		case F_FONTIN_SC_ITALIC:
			weight = DWRITE_FONT_WEIGHT_SEMI_BOLD;
			style = DWRITE_FONT_STYLE_ITALIC;
			break;
		case F_FONTIN_ITALIC:
			style = DWRITE_FONT_STYLE_ITALIC;
			break;
		case F_VAR:
		case F_FONTIN:
		default:
			break;
		}

		ComPtr<IDWriteTextFormat> fmt;
		HRESULT hr = dwriteFactory->CreateTextFormat(
			family,
			fontCollection.Get(),
			weight,
			style,
			DWRITE_FONT_STRETCH_NORMAL,
			ComputeFontSize(height),
			L"th-TH",
			&fmt
		);
		if (FAILED(hr) || !fmt) {
			return nullptr;
		}
		fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP);
		fmt->SetTextAlignment(DWRITE_TEXT_ALIGNMENT_LEADING);
		fmt->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_NEAR);
		return fmt;
	}

	ComPtr<IDWriteTextLayout> CreateLayout(int font, int height, const std::wstring& plainText, float maxWidth = 100000.0f, bool wrap = false) {
		auto fmt = CreateTextFormat(font, height);
		if (!fmt) return nullptr;
		if (wrap) {
			fmt->SetWordWrapping(DWRITE_WORD_WRAPPING_WRAP);
		}
		ComPtr<IDWriteTextLayout> layout;
		HRESULT hr = dwriteFactory->CreateTextLayout(
			plainText.c_str(),
			static_cast<UINT32>(plainText.size()),
			fmt.Get(),
			maxWidth,
			100000.0f,
			&layout
		);
		if (FAILED(hr)) {
			return nullptr;
		}
		return layout;
	}

	bool AllocateAtlasRect(int w, int h, int& outLayer, int& outX, int& outY) {
		if (w <= 0 || h <= 0 || w > ATLAS_W - ATLAS_PAD * 2 || h > ATLAS_H - ATLAS_PAD * 2) {
			return false;
		}
		if (curX + w + ATLAS_PAD > ATLAS_W) {
			curX = ATLAS_PAD;
			curY += curShelfH + ATLAS_PAD;
			curShelfH = 0;
		}
		if (curY + h + ATLAS_PAD > ATLAS_H) {
			if (curLayer + 1 >= ATLAS_LAYERS) {
				atlasNeedsReset = true;
				if (renderer) {
					renderer->inhibitElision = true;
				}
				return false;
			}
			curLayer++;
			curX = ATLAS_PAD;
			curY = ATLAS_PAD;
			curShelfH = 0;
		}

		outLayer = curLayer;
		outX = curX;
		outY = curY;
		curX += w + ATLAS_PAD;
		if (h > curShelfH) {
			curShelfH = h;
		}
		return true;
	}

	const AtlasEntry* GetOrRasterizeLine(int font, int height, const col4_t initialCol, std::u32string_view line) {
		// Quick scan for inline color escapes so monochrome strings share a single white atlas entry.
		bool hasInlineColor = false;
		for (size_t i = 0; i < line.size(); ) {
			int esc = IsColorEscape(line.substr(i));
			if (esc > 0) {
				hasInlineColor = true;
				break;
			}
			++i;
		}

		AtlasKey key;
		key.font = font;
		key.height = height;
		key.colorBaked = hasInlineColor;
		key.baseColorRGBA = hasInlineColor ? PackColorRGBA8(initialCol) : 0xFFFFFFFFu;
		key.text.assign(line.begin(), line.end());

		if (auto it = atlasCache.find(key); it != atlasCache.end()) {
			return &it->second;
		}

		ParsedLine parsed = ParsePoBLine(line, initialCol, hasInlineColor);
		if (parsed.plainUtf16.empty()) {
			AtlasEntry emptyEntry;
			emptyEntry.colorBaked = hasInlineColor;
			Vector4Copy(parsed.finalColor, emptyEntry.finalColor);
			auto [it, _] = atlasCache.emplace(std::move(key), emptyEntry);
			return &it->second;
		}

		auto layout = CreateLayout(font, height, parsed.plainUtf16);
		if (!layout) return nullptr;

		DWRITE_TEXT_METRICS tm{};
		if (FAILED(layout->GetMetrics(&tm))) return nullptr;

		const int padX = 2;
		const int padTop = (std::max)(4, height / 4);
		const int padBottom = (std::max)(4, height / 4);

		float contentLeft = (std::min)(0.0f, tm.left);
		float contentTop = (std::min)(0.0f, tm.top);
		float logicalW = (std::max)(tm.widthIncludingTrailingWhitespace, tm.width);
		int bmpW = static_cast<int>(std::ceil(logicalW - contentLeft)) + padX * 2;
		int bmpH = static_cast<int>(std::ceil(tm.height - contentTop)) + padTop + padBottom;

		if (bmpW <= 0 || bmpH <= 0) return nullptr;
		if (bmpW > ATLAS_W - ATLAS_PAD * 2) bmpW = ATLAS_W - ATLAS_PAD * 2;
		if (bmpH > ATLAS_H - ATLAS_PAD * 2) bmpH = ATLAS_H - ATLAS_PAD * 2;

		int layer = 0, atlasX = 0, atlasY = 0;
		if (!AllocateAtlasRect(bmpW, bmpH, layer, atlasX, atlasY)) {
			return nullptr;
		}

		ComPtr<IWICBitmap> wicBmp;
		HRESULT hr = wicFactory->CreateBitmap(
			static_cast<UINT>(bmpW),
			static_cast<UINT>(bmpH),
			GUID_WICPixelFormat32bppPBGRA,
			WICBitmapCacheOnDemand,
			&wicBmp
		);
		if (FAILED(hr) || !wicBmp) return nullptr;

		D2D1_RENDER_TARGET_PROPERTIES rtProps = D2D1::RenderTargetProperties(
			D2D1_RENDER_TARGET_TYPE_SOFTWARE,
			D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED),
			96.0f,
			96.0f
		);
		ComPtr<ID2D1RenderTarget> rt;
		hr = d2dFactory->CreateWicBitmapRenderTarget(wicBmp.Get(), rtProps, &rt);
		if (FAILED(hr) || !rt) return nullptr;

		rt->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE);

		ComPtr<ID2D1SolidColorBrush> whiteBrush;
		hr = rt->CreateSolidColorBrush(D2D1::ColorF(1.0f, 1.0f, 1.0f, 1.0f), &whiteBrush);
		if (FAILED(hr) || !whiteBrush) return nullptr;

		std::vector<ComPtr<ID2D1SolidColorBrush>> spanBrushes;
		if (hasInlineColor) {
			spanBrushes.reserve(parsed.spans.size());
			for (const auto& sp : parsed.spans) {
				ComPtr<ID2D1SolidColorBrush> br;
				if (SUCCEEDED(rt->CreateSolidColorBrush(D2D1::ColorF(sp.color[0], sp.color[1], sp.color[2], 1.0f), &br)) && br) {
					DWRITE_TEXT_RANGE range{ sp.startUtf16, sp.lengthUtf16 };
					layout->SetDrawingEffect(br.Get(), range);
					spanBrushes.push_back(std::move(br));
				}
			}
		}

		rt->BeginDraw();
		rt->Clear(D2D1::ColorF(0.0f, 0.0f, 0.0f, 0.0f));
		D2D1_POINT_2F origin = D2D1::Point2F(
			static_cast<float>(padX) - contentLeft,
			static_cast<float>(padTop) - contentTop
		);
		rt->DrawTextLayout(origin, layout.Get(), whiteBrush.Get(), D2D1_DRAW_TEXT_OPTIONS_NONE);
		hr = rt->EndDraw();
		if (FAILED(hr)) return nullptr;

		WICRect lockRect{ 0, 0, bmpW, bmpH };
		ComPtr<IWICBitmapLock> lock;
		hr = wicBmp->Lock(&lockRect, WICBitmapLockRead, &lock);
		if (FAILED(hr) || !lock) return nullptr;

		UINT bufSize = 0;
		BYTE* srcData = nullptr;
		UINT stride = 0;
		lock->GetDataPointer(&bufSize, &srcData);
		lock->GetStride(&stride);

		// Convert premultiplied BGRA -> straight RGBA for SimpleGraphic's GL_SRC_ALPHA blend mode.
		std::vector<uint8_t> rgba(static_cast<size_t>(bmpW) * static_cast<size_t>(bmpH) * 4u);
		for (int row = 0; row < bmpH; ++row) {
			const BYTE* srcRow = srcData + static_cast<size_t>(row) * stride;
			uint8_t* dstRow = rgba.data() + static_cast<size_t>(row) * static_cast<size_t>(bmpW) * 4u;
			for (int colIdx = 0; colIdx < bmpW; ++colIdx) {
				uint8_t b = srcRow[colIdx * 4 + 0];
				uint8_t g = srcRow[colIdx * 4 + 1];
				uint8_t r = srcRow[colIdx * 4 + 2];
				uint8_t a = srcRow[colIdx * 4 + 3];
				if (!hasInlineColor) {
					dstRow[colIdx * 4 + 0] = 255;
					dstRow[colIdx * 4 + 1] = 255;
					dstRow[colIdx * 4 + 2] = 255;
					dstRow[colIdx * 4 + 3] = a;
				}
				else if (a > 0) {
					dstRow[colIdx * 4 + 0] = static_cast<uint8_t>((std::min)(255u, static_cast<uint32_t>(r) * 255u / a));
					dstRow[colIdx * 4 + 1] = static_cast<uint8_t>((std::min)(255u, static_cast<uint32_t>(g) * 255u / a));
					dstRow[colIdx * 4 + 2] = static_cast<uint8_t>((std::min)(255u, static_cast<uint32_t>(b) * 255u / a));
					dstRow[colIdx * 4 + 3] = a;
				}
				else {
					dstRow[colIdx * 4 + 0] = 0;
					dstRow[colIdx * 4 + 1] = 0;
					dstRow[colIdx * 4 + 2] = 0;
					dstRow[colIdx * 4 + 3] = 0;
				}
			}
		}

		GLint prevTex = 0;
		glGetIntegerv(GL_TEXTURE_BINDING_2D_ARRAY, &prevTex);
		glBindTexture(GL_TEXTURE_2D_ARRAY, atlasTex->texId);
		glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
		glTexSubImage3D(
			GL_TEXTURE_2D_ARRAY,
			0,
			atlasX,
			atlasY,
			layer,
			bmpW,
			bmpH,
			1,
			GL_RGBA,
			GL_UNSIGNED_BYTE,
			rgba.data()
		);
		glBindTexture(GL_TEXTURE_2D_ARRAY, static_cast<GLuint>(prevTex));

		// Align text visually centered within PoB's [y, y + height] band.
		float verticalCenterShift = std::floor((static_cast<float>(height) - tm.height) * 0.5f);

		AtlasEntry entry;
		entry.layer = layer;
		entry.atlasX = atlasX;
		entry.atlasY = atlasY;
		entry.bmpW = bmpW;
		entry.bmpH = bmpH;
		entry.drawOffsetX = contentLeft - static_cast<float>(padX);
		entry.drawOffsetY = contentTop - static_cast<float>(padTop) + verticalCenterShift;
		entry.logicalWidth = logicalW;
		entry.colorBaked = hasInlineColor;
		Vector4Copy(parsed.finalColor, entry.finalColor);

		auto [it, _] = atlasCache.emplace(std::move(key), entry);
		return &it->second;
	}
};

r_dwrite_c::r_dwrite_c(r_renderer_c* renderer)
	: impl(new Impl(renderer))
{
}

r_dwrite_c::~r_dwrite_c()
{
	delete impl;
	impl = nullptr;
}

bool r_dwrite_c::IsAvailable() const
{
	return impl && impl->available;
}

void r_dwrite_c::BeginFrame()
{
	if (impl && impl->atlasNeedsReset) {
		impl->ResetAtlas();
	}
}

int r_dwrite_c::MeasureLineWidth(int font, int height, std::u32string_view line)
{
	if (!IsAvailable() || line.empty()) return 0;

	col4_t dummy = { 1, 1, 1, 1 };
	ParsedLine parsed = ParsePoBLine(line, dummy, false);
	if (parsed.plainUtf16.empty()) return 0;

	WidthKey wkey{ font, height, parsed.plainUtf16 };
	if (auto it = impl->widthCache.find(wkey); it != impl->widthCache.end()) {
		return it->second;
	}

	auto layout = impl->CreateLayout(font, height, parsed.plainUtf16);
	if (!layout) return 0;

	DWRITE_TEXT_METRICS tm{};
	if (FAILED(layout->GetMetrics(&tm))) return 0;

	int width = static_cast<int>(std::ceil((std::max)(tm.widthIncludingTrailingWhitespace, tm.width)));
	if (impl->widthCache.size() >= MAX_WIDTH_CACHE) {
		impl->widthCache.clear();
	}
	impl->widthCache.emplace(std::move(wkey), width);
	return width;
}

size_t r_dwrite_c::HitTestLineCursor(int font, int height, std::u32string_view line, int curX)
{
	if (!IsAvailable() || line.empty()) return 0;

	col4_t dummy = { 1, 1, 1, 1 };
	ParsedLine parsed = ParsePoBLine(line, dummy, false);
	if (parsed.plainUtf16.empty()) return 0;

	auto layout = impl->CreateLayout(font, height, parsed.plainUtf16);
	if (!layout) return line.size();

	BOOL isTrailingHit = FALSE;
	BOOL isInside = FALSE;
	DWRITE_HIT_TEST_METRICS htm{};
	if (FAILED(layout->HitTestPoint(static_cast<float>(curX), static_cast<float>(height) * 0.5f, &isTrailingHit, &isInside, &htm))) {
		return line.size();
	}

	size_t utf16Idx = static_cast<size_t>(htm.textPosition) + (isTrailingHit ? static_cast<size_t>(htm.length) : 0u);
	if (utf16Idx >= parsed.utf16ToU32Index.size()) {
		return line.size();
	}
	return parsed.utf16ToU32Index[utf16Idx];
}

void r_dwrite_c::DrawLine(float x, float y, int align, int height, col4_t col, int font, std::u32string_view line)
{
	if (!IsAvailable()) return;

	const AtlasEntry* entry = impl->GetOrRasterizeLine(font, height, col, line);
	if (!entry) return;

	// Propagate final color escape state to caller only when inline color escapes changed it.
	if (entry->colorBaked) {
		Vector4Copy(entry->finalColor, col);
	}

	if (entry->bmpW <= 0 || entry->bmpH <= 0) {
		impl->renderer->curLayer->Color(col);
		return;
	}

	float drawX = x;
	float drawY = std::floor(y);
	if (align != F_LEFT) {
		float width = std::ceil(entry->logicalWidth);
		switch (align) {
		case F_CENTRE:
			drawX = std::floor((impl->renderer->VirtualScreenWidth() - width) / 2.0f + x);
			break;
		case F_RIGHT:
			drawX = std::floor(impl->renderer->VirtualScreenWidth() - width - x);
			break;
		case F_CENTRE_X:
			drawX = std::floor(x - width / 2.0f);
			break;
		case F_RIGHT_X:
			drawX = std::floor(x - width);
			break;
		}
	}

	drawX = std::round(drawX) + entry->drawOffsetX;
	drawY = drawY + entry->drawOffsetY;

	float u0 = static_cast<float>(entry->atlasX) / static_cast<float>(ATLAS_W);
	float v0 = static_cast<float>(entry->atlasY) / static_cast<float>(ATLAS_H);
	float u1 = static_cast<float>(entry->atlasX + entry->bmpW) / static_cast<float>(ATLAS_W);
	float v1 = static_cast<float>(entry->atlasY + entry->bmpH) / static_cast<float>(ATLAS_H);

	col4_t quadTint;
	if (entry->colorBaked) {
		quadTint[0] = 1.0f;
		quadTint[1] = 1.0f;
		quadTint[2] = 1.0f;
		quadTint[3] = col[3];
	}
	else {
		Vector4Copy(col, quadTint);
	}

	impl->renderer->curLayer->Bind(impl->atlasTex);
	impl->renderer->curLayer->Color(quadTint);
	impl->renderer->curLayer->Quad(
		u0, v0, drawX, drawY,
		u1, v0, drawX + static_cast<float>(entry->bmpW), drawY,
		u1, v1, drawX + static_cast<float>(entry->bmpW), drawY + static_cast<float>(entry->bmpH),
		u0, v1, drawX, drawY + static_cast<float>(entry->bmpH),
		entry->layer
	);

	// Restore current layer color to final escape color for any subsequent draws.
	impl->renderer->curLayer->Color(col);
}

std::vector<std::string> r_dwrite_c::WrapString(int font, int height, std::string_view utf8Str, float maxWidth)
{
	std::vector<std::string> out;
	if (utf8Str.empty() || !IsAvailable() || maxWidth <= 1.0f) {
		out.emplace_back(utf8Str);
		return out;
	}

	// Build plain UTF-16 while mapping each UTF-16 index back to UTF-8 byte offsets
	// and recording color escapes so wrapped lines preserve active colors cleanly.
	struct EscEvent {
		size_t utf16Pos;
		std::string escText;
	};

	auto idxStr = IndexUTF8ToUTF32(utf8Str);
	const auto& u32 = idxStr.text;
	const auto& byteOffs = idxStr.sourceCodeUnitOffsets;

	std::wstring plainUtf16;
	std::vector<size_t> utf16ToByteStart;
	std::vector<size_t> utf16ToByteEnd;
	std::vector<EscEvent> escapes;

	plainUtf16.reserve(u32.size());
	utf16ToByteStart.reserve(u32.size());
	utf16ToByteEnd.reserve(u32.size());

	for (size_t i = 0; i < u32.size();) {
		int escLen = IsColorEscape(std::u32string_view(u32).substr(i));
		if (escLen > 0) {
			size_t bStart = byteOffs[i];
			size_t bEnd = (i + escLen < byteOffs.size()) ? byteOffs[i + escLen] : utf8Str.size();
			escapes.push_back({ plainUtf16.size(), std::string(utf8Str.substr(bStart, bEnd - bStart)) });
			i += static_cast<size_t>(escLen);
			continue;
		}
		size_t bStart = byteOffs[i];
		size_t bEnd = (i + 1 < byteOffs.size()) ? byteOffs[i + 1] : utf8Str.size();
		char32_t cp = u32[i];
		if (cp <= 0xFFFF) {
			plainUtf16.push_back(static_cast<wchar_t>(cp));
			utf16ToByteStart.push_back(bStart);
			utf16ToByteEnd.push_back(bEnd);
		}
		else if (cp <= 0x10FFFF) {
			char32_t v = cp - 0x10000;
			plainUtf16.push_back(static_cast<wchar_t>(0xD800 + (v >> 10)));
			plainUtf16.push_back(static_cast<wchar_t>(0xDC00 + (v & 0x3FF)));
			utf16ToByteStart.push_back(bStart);
			utf16ToByteEnd.push_back(bEnd);
			utf16ToByteStart.push_back(bStart);
			utf16ToByteEnd.push_back(bEnd);
		}
		++i;
	}

	if (plainUtf16.empty()) {
		out.emplace_back(utf8Str);
		return out;
	}

	auto layout = impl->CreateLayout(font, height, plainUtf16, maxWidth, true);
	if (!layout) {
		out.emplace_back(utf8Str);
		return out;
	}

	UINT32 lineCount = 0;
	layout->GetLineMetrics(nullptr, 0, &lineCount);
	if (lineCount == 0) {
		out.emplace_back(utf8Str);
		return out;
	}

	std::vector<DWRITE_LINE_METRICS> metrics(lineCount);
	if (FAILED(layout->GetLineMetrics(metrics.data(), lineCount, &lineCount))) {
		out.emplace_back(utf8Str);
		return out;
	}

	size_t u16Cursor = 0;
	size_t escIdx = 0;
	std::string activeColor;

	for (UINT32 li = 0; li < lineCount; ++li) {
		size_t lineLen = static_cast<size_t>(metrics[li].length);
		size_t visibleLen = lineLen;
		if (metrics[li].newlineLength > 0 && visibleLen >= metrics[li].newlineLength) {
			visibleLen -= metrics[li].newlineLength;
		}
		// Trim trailing spaces on wrapped lines (keep explicit spaces if single line)
		if (li + 1 < lineCount && metrics[li].trailingWhitespaceLength > 0 && visibleLen >= metrics[li].trailingWhitespaceLength) {
			visibleLen -= metrics[li].trailingWhitespaceLength;
		}

		size_t u16Start = u16Cursor;
		size_t u16VisEnd = u16Start + visibleLen;
		size_t u16Next = u16Start + lineLen;

		std::string builtLine;
		if (!activeColor.empty()) {
			builtLine += activeColor;
		}

		size_t pos = u16Start;
		while (pos < u16VisEnd) {
			while (escIdx < escapes.size() && escapes[escIdx].utf16Pos <= pos) {
				builtLine += escapes[escIdx].escText;
				activeColor = (escapes[escIdx].escText == "^7") ? "" : escapes[escIdx].escText;
				escIdx++;
			}
			size_t bStart = utf16ToByteStart[pos];
			size_t bEnd = utf16ToByteEnd[pos];
			// Advance over both UTF-16 code units if this was a surrogate pair
			if (pos + 1 < u16VisEnd && utf16ToByteStart[pos + 1] == bStart) {
				pos += 2;
			}
			else {
				pos += 1;
			}
			builtLine.append(utf8Str.substr(bStart, bEnd - bStart));
		}

		// Consume any color escapes that sit in the trimmed whitespace/newline region
		while (escIdx < escapes.size() && escapes[escIdx].utf16Pos < u16Next) {
			activeColor = (escapes[escIdx].escText == "^7") ? "" : escapes[escIdx].escText;
			escIdx++;
		}

		out.push_back(std::move(builtLine));
		u16Cursor = u16Next;
	}

	return out;
}

#else // Non-Windows stub

struct r_dwrite_c::Impl {};
r_dwrite_c::r_dwrite_c(r_renderer_c*) : impl(nullptr) {}
r_dwrite_c::~r_dwrite_c() = default;
bool r_dwrite_c::IsAvailable() const { return false; }
void r_dwrite_c::BeginFrame() {}
int r_dwrite_c::MeasureLineWidth(int, int, std::u32string_view) { return 0; }
size_t r_dwrite_c::HitTestLineCursor(int, int, std::u32string_view, int) { return 0; }
void r_dwrite_c::DrawLine(float, float, int, int, col4_t, int, std::u32string_view) {}
std::vector<std::string> r_dwrite_c::WrapString(int, int, std::string_view utf8Str, float) {
	return { std::string(utf8Str) };
}

#endif
